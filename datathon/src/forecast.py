"""
LightGBM-based forecasting for call volume and average call duration.

Asymmetric loss note
--------------------
The datathon grading penalises over-staffing MORE than under-staffing.
Staffing is derived from (volume, duration), so we want our volume/duration
predictions to be slightly conservative (lean *lower*).  We achieve this by:
  • training with quantile loss at τ = 0.40  (40th-percentile forecast)
  • this biases predictions ~10 % below the conditional mean
Adjust QUANTILE_ALPHA to tune the bias.
"""

import numpy as np
import pandas as pd
import lightgbm as lgb
from sklearn.model_selection import TimeSeriesSplit
import joblib
from pathlib import Path

QUANTILE_ALPHA = 0.40   # < 0.5 → lean lower → fewer staff recommended

# Features shared by both models
EXCLUDE_COLS = {"datetime", "call_volume", "avg_duration_s",
                "abandoned_calls", "abandon_rate"}


def _feature_cols(df: pd.DataFrame) -> list[str]:
    return [c for c in df.columns if c not in EXCLUDE_COLS]


# --------------------------------------------------------------------------- #
# Training                                                                      #
# --------------------------------------------------------------------------- #

def train_model(train: pd.DataFrame,
                target: str,
                quantile_alpha: float = QUANTILE_ALPHA,
                n_splits: int = 3) -> lgb.Booster:
    """
    Train a LightGBM quantile-regression model with time-series CV.
    Returns the final booster trained on the full training set.
    """
    feat_cols = _feature_cols(train)
    X = train[feat_cols].fillna(-1)
    y = train[target].values

    params = {
        "objective":   "quantile",
        "alpha":       quantile_alpha,
        "metric":      "quantile",
        "n_estimators": 1500,
        "learning_rate": 0.03,
        "num_leaves":   63,
        "min_child_samples": 30,
        "subsample":    0.8,
        "colsample_bytree": 0.8,
        "reg_alpha":    0.1,
        "reg_lambda":   0.1,
        "random_state": 42,
        "n_jobs":       -1,
        "verbose":      -1,
    }

    # --- time-series CV to find best n_estimators ---
    tscv        = TimeSeriesSplit(n_splits=n_splits, gap=48)
    best_iters  = []
    for fold, (tr_idx, val_idx) in enumerate(tscv.split(X)):
        X_tr, y_tr = X.iloc[tr_idx], y[tr_idx]
        X_val, y_val = X.iloc[val_idx], y[val_idx]

        ds_tr  = lgb.Dataset(X_tr, label=y_tr)
        ds_val = lgb.Dataset(X_val, label=y_val, reference=ds_tr)

        callbacks = [lgb.early_stopping(100, verbose=False),
                     lgb.log_evaluation(-1)]
        booster = lgb.train(
            params, ds_tr,
            valid_sets=[ds_val],
            callbacks=callbacks,
        )
        best_iters.append(booster.best_iteration)
        print(f"  fold {fold+1}: best_iter={booster.best_iteration}")

    best_n = max(1, int(np.mean(best_iters)))
    print(f"  → final model: n_estimators={best_n}")

    # --- final model on full training data ---
    ds_full = lgb.Dataset(X, label=y)
    final_params = dict(params)
    final_params["n_estimators"] = best_n
    final_model = lgb.train(final_params, ds_full, callbacks=[lgb.log_evaluation(-1)])
    return final_model, list(feat_cols)


# --------------------------------------------------------------------------- #
# Prediction                                                                    #
# --------------------------------------------------------------------------- #

def predict(model: lgb.Booster,
            test:  pd.DataFrame,
            target: str,
            feature_cols: list[str] | None = None) -> np.ndarray:
    feat_cols = feature_cols if feature_cols is not None else _feature_cols(test)
    X = test[feat_cols].fillna(-1)
    preds = model.predict(X)
    if target == "call_volume":
        preds = np.maximum(preds, 0).round().astype(int)
    else:
        preds = np.maximum(preds, 30)   # min 30 s duration
    return preds


# --------------------------------------------------------------------------- #
# Save / load                                                                   #
# --------------------------------------------------------------------------- #

def save_model(model: lgb.Booster, feature_cols: list[str], path: str | Path):
    joblib.dump({"booster": model, "feature_cols": feature_cols}, path)


def load_model(path: str | Path) -> tuple[lgb.Booster, list[str]]:
    obj = joblib.load(path)
    return obj["booster"], obj["feature_cols"]
