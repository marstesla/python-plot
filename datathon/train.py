"""
Training pipeline.

Usage:
    python train.py --data data/call_center.csv
"""

import argparse
import pathlib
import pandas as pd

from src.preprocess import load, split
from src.features   import build_features
from src.forecast   import train_model, save_model


MODELS_DIR = pathlib.Path("models")


def main(data_path: str,
         forecast_month: int = 8,
         forecast_year:  int = 2026,
         quantile_alpha: float = 0.40):

    MODELS_DIR.mkdir(exist_ok=True)

    print("1. Loading data...")
    df = load(data_path)
    print(f"   {len(df):,} rows  |  {df['datetime'].min()} → {df['datetime'].max()}")

    print("2. Splitting...")
    train, test = split(df, forecast_month=forecast_month, forecast_year=forecast_year)
    print(f"   train: {len(train):,}  |  test skeleton: {len(test):,}")

    print("3. Building features...")
    train_feat, _ = build_features(train, test)

    for target in ("call_volume", "avg_duration_s"):
        print(f"\n4. Training [{target}] model  (quantile α={quantile_alpha}) ...")
        model, feat_cols = train_model(train_feat, target, quantile_alpha=quantile_alpha)
        out   = MODELS_DIR / f"lgb_{target}.pkl"
        save_model(model, feat_cols, out)
        print(f"   → saved to {out}")

    print("\nDone.")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--data",            default="data/call_center.csv")
    ap.add_argument("--forecast_month",  type=int,   default=8)
    ap.add_argument("--forecast_year",   type=int,   default=2026)
    ap.add_argument("--quantile_alpha",  type=float, default=0.40)
    args = ap.parse_args()
    main(args.data, args.forecast_month, args.forecast_year, args.quantile_alpha)
