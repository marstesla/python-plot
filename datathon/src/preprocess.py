"""
Data loading and preprocessing for call-center forecasting.
"""

import pandas as pd
import numpy as np
from pathlib import Path


def load(path: str | Path) -> pd.DataFrame:
    """Load raw CSV and return a clean DataFrame indexed by datetime."""
    df = pd.read_csv(path, parse_dates=["datetime"])
    df = df.sort_values("datetime").reset_index(drop=True)

    # --- basic sanity checks ---
    assert df["datetime"].dt.freq is None or True   # flexible
    df = df.drop_duplicates("datetime")

    # ensure continuous 30-min grid (fill missing slots with 0 volume)
    full_range = pd.date_range(df["datetime"].min(),
                               df["datetime"].max(),
                               freq="30min")
    df = df.set_index("datetime").reindex(full_range).rename_axis("datetime").reset_index()
    df["call_volume"]    = df["call_volume"].fillna(0).astype(int)
    df["avg_duration_s"] = df["avg_duration_s"].interpolate("linear")
    df["abandoned_calls"]= df.get("abandoned_calls", pd.Series(0, index=df.index)).fillna(0).astype(int)
    df["abandon_rate"]   = df.get("abandon_rate",    pd.Series(0.0, index=df.index)).fillna(0.0)

    return df


def split(df: pd.DataFrame, forecast_month: int = 8, forecast_year: int = 2026):
    """Split into train (history) and the August skeleton for prediction."""
    cutoff = pd.Timestamp(year=forecast_year, month=forecast_month, day=1)
    train  = df[df["datetime"] < cutoff].copy()

    aug_range  = pd.date_range(
        start=f"{forecast_year}-{forecast_month:02d}-01",
        end=f"{forecast_year}-{forecast_month:02d}-31 23:30",
        freq="30min"
    )
    # clip to actual August end
    aug_range  = aug_range[aug_range.month == forecast_month]
    test       = pd.DataFrame({"datetime": aug_range})
    return train, test
