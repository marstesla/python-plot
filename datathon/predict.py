"""
Generate August predictions for submission.

Usage:
    python predict.py --data data/call_center.csv --output submission.csv
"""

import argparse
import pathlib
import pandas as pd
import numpy as np

from src.preprocess import load, split
from src.features   import build_features
from src.forecast   import predict, load_model
from src.staffing   import compute_staffing
from src.evaluate   import evaluate, print_metrics


MODELS_DIR = pathlib.Path("models")


def main(data_path:      str,
         output_path:    str  = "submission.csv",
         forecast_month: int  = 8,
         forecast_year:  int  = 2026,
         service_level:  float = 0.70,
         over_penalty:   float = 2.0,
         under_penalty:  float = 1.0):

    print("1. Loading data...")
    df = load(data_path)

    print("2. Splitting...")
    train, test = split(df, forecast_month=forecast_month, forecast_year=forecast_year)

    print("3. Building features...")
    train_feat, test_feat = build_features(train, test)

    print("4. Loading models & predicting...")
    vol_model, vol_cols = load_model(MODELS_DIR / "lgb_call_volume.pkl")
    dur_model, dur_cols = load_model(MODELS_DIR / "lgb_avg_duration_s.pkl")

    test_feat["pred_volume"]     = predict(vol_model, test_feat, "call_volume",     vol_cols)
    test_feat["pred_duration_s"] = predict(dur_model, test_feat, "avg_duration_s",  dur_cols)

    print("5. Computing staffing & abandonment rates...")
    result = compute_staffing(
        test_feat[["datetime", "pred_volume", "pred_duration_s"]],
        service_level=service_level,
        over_penalty=over_penalty,
        under_penalty=under_penalty,
    )

    # --- submission columns ---
    submission = result[[
        "datetime",
        "pred_volume",
        "pred_duration_s",
        "recommended_agents",
        "est_abandon_rate",
        "est_abandoned_calls",
    ]].rename(columns={
        "pred_volume":        "predicted_call_volume",
        "pred_duration_s":    "predicted_avg_duration_s",
    })

    submission.to_csv(output_path, index=False)
    print(f"\nSaved {len(submission):,} rows → {output_path}")
    print(submission.head(10).to_string(index=False))

    # --- if ground-truth is available (validation mode) ---
    last_month = df[df["datetime"].dt.month == forecast_month - 1].reset_index(drop=True)
    if not last_month.empty:
        n = min(len(last_month), len(test_feat))
        print(f"\n[Validation mode: using {n} slots from last month as proxy for Aug]")
        metrics = evaluate(pd.DataFrame({
            "pred_volume":      test_feat["pred_volume"].values[:n],
            "true_volume":      last_month["call_volume"].values[:n],
            "pred_duration_s":  test_feat["pred_duration_s"].values[:n],
            "true_duration_s":  last_month["avg_duration_s"].values[:n],
        }), over_penalty=over_penalty, under_penalty=under_penalty)
        print_metrics(metrics)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--data",            default="data/call_center.csv")
    ap.add_argument("--output",          default="submission.csv")
    ap.add_argument("--forecast_month",  type=int,   default=8)
    ap.add_argument("--forecast_year",   type=int,   default=2026)
    ap.add_argument("--service_level",   type=float, default=0.70)
    ap.add_argument("--over_penalty",    type=float, default=2.0)
    ap.add_argument("--under_penalty",   type=float, default=1.0)
    args = ap.parse_args()
    main(args.data, args.output,
         args.forecast_month, args.forecast_year,
         args.service_level, args.over_penalty, args.under_penalty)
