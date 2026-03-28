"""
Feature engineering for 30-minute call-center time series.
"""

import numpy as np
import pandas as pd

try:
    import holidays as _holidays
    _HAS_HOLIDAYS = True
except ImportError:
    _HAS_HOLIDAYS = False


# --------------------------------------------------------------------------- #
# Calendar features                                                             #
# --------------------------------------------------------------------------- #

def _cyclic(val: pd.Series, period: float):
    """Encode a cyclic variable as (sin, cos) pair."""
    angle = 2 * np.pi * val / period
    return np.sin(angle), np.cos(angle)


def add_calendar(df: pd.DataFrame, country: str = "CN") -> pd.DataFrame:
    df = df.copy()
    dt = df["datetime"]

    df["hour"]         = dt.dt.hour
    df["minute"]       = dt.dt.minute
    df["slot_of_day"]  = dt.dt.hour * 2 + dt.dt.minute // 30   # 0–47
    df["dow"]          = dt.dt.dayofweek                        # 0=Mon
    df["dom"]          = dt.dt.day
    df["month"]        = dt.dt.month
    df["week"]         = dt.dt.isocalendar().week.astype(int)
    df["year"]         = dt.dt.year
    df["is_weekend"]   = (df["dow"] >= 5).astype(int)

    # cyclic encodings
    df["sin_slot"], df["cos_slot"] = _cyclic(df["slot_of_day"], 48)
    df["sin_dow"],  df["cos_dow"]  = _cyclic(df["dow"],  7)
    df["sin_month"], df["cos_month"] = _cyclic(df["month"] - 1, 12)

    # public holidays
    if _HAS_HOLIDAYS and country:
        years   = dt.dt.year.unique().tolist()
        hol_obj = getattr(_holidays, country, None)
        if hol_obj:
            hol_set = set()
            for y in years:
                hol_set.update(hol_obj(years=y).keys())
            df["is_holiday"] = dt.dt.date.astype("datetime64[ns]").dt.normalize().isin(
                pd.to_datetime(list(hol_set))
            ).astype(int)
        else:
            df["is_holiday"] = 0
    else:
        df["is_holiday"] = 0

    return df


# --------------------------------------------------------------------------- #
# Lag / rolling features (only computed on training portion)                    #
# --------------------------------------------------------------------------- #

def add_lags(df: pd.DataFrame,
             target_col: str,
             lags_slots: list[int] | None = None) -> pd.DataFrame:
    """
    Add lag features.  lags_slots are in units of 30-min slots.
      48  = 1 day
      336 = 1 week
      672 = 2 weeks
      4368 = ~91 days (≈1 quarter)
    """
    if lags_slots is None:
        lags_slots = [48, 96, 336, 672, 2016, 4368]

    df = df.copy()
    for lag in lags_slots:
        df[f"{target_col}_lag{lag}"] = df[target_col].shift(lag)

    # rolling mean / std over same weekday & same slot (past 4 weeks)
    df[f"{target_col}_roll4w_mean"] = (
        df[target_col].shift(336).rolling(4 * 336, min_periods=1).mean()
    )
    df[f"{target_col}_roll4w_std"] = (
        df[target_col].shift(336).rolling(4 * 336, min_periods=1).std().fillna(0)
    )
    return df


def build_features(train: pd.DataFrame,
                   test:  pd.DataFrame,
                   targets: list[str] = ("call_volume", "avg_duration_s"),
                   country: str = "CN") -> tuple[pd.DataFrame, pd.DataFrame]:
    """
    Full feature pipeline.  Returns (train_feat, test_feat) DataFrames.
    Lags are computed on the combined series so test slots get proper lags
    from the end of the training period.
    """
    combined = pd.concat([train, test], ignore_index=True)
    combined = add_calendar(combined, country=country)

    for t in targets:
        if t in combined.columns:
            combined = add_lags(combined, t)

    n_train = len(train)
    return combined.iloc[:n_train].copy(), combined.iloc[n_train:].copy()
