"""
Synthetic call center data generator.
Produces realistic 30-minute slot data spanning 2 years + Jan–Jul of the current year.
Replace this with your actual data loading logic.
"""

import numpy as np
import pandas as pd

# --------------------------------------------------------------------------- #
# Parameters                                                                    #
# --------------------------------------------------------------------------- #
SEED = 42
rng  = np.random.default_rng(SEED)

# Half-hour volume pattern by hour-of-day (index 0 = 00:00)
HOURLY_PATTERN = np.array([
    0.05, 0.03, 0.02, 0.02, 0.03, 0.08,   # 00–05
    0.20, 0.50, 0.80, 1.00, 0.95, 0.90,   # 06–11
    0.85, 0.88, 0.90, 0.85, 0.75, 0.60,   # 12–17
    0.40, 0.25, 0.15, 0.10, 0.08, 0.06,   # 18–23
])
# Each hour → two 30-min slots (same pattern value)
SLOT_PATTERN = np.repeat(HOURLY_PATTERN, 2)          # length 48

DOW_FACTOR    = np.array([1.0, 1.05, 1.08, 1.05, 1.02, 0.55, 0.30])  # Mon–Sun
MONTH_FACTOR  = np.array([0.85, 0.82, 0.90, 0.88, 0.92, 0.88,       # Jan–Jun
                           0.90, 1.10, 1.05, 1.00, 0.95, 0.88])      # Jul–Dec
BASE_VOLUME   = 40   # calls per 30-min slot at peak
BASE_DURATION = 300  # seconds (5 min)


def generate(start: str = "2024-01-01", end: str = "2026-07-31") -> pd.DataFrame:
    slots = pd.date_range(start=start, end=end, freq="30min", inclusive="left")
    n     = len(slots)

    dow   = slots.dayofweek.values                    # 0=Mon … 6=Sun
    month = slots.month.values - 1                    # 0-indexed
    slot  = (slots.hour * 2 + slots.minute // 30)     # 0–47

    # --- call volume ---
    mu_vol = (BASE_VOLUME
              * SLOT_PATTERN[slot]
              * DOW_FACTOR[dow]
              * MONTH_FACTOR[month])

    # add slight upward trend (~10 % over 2 years)
    trend       = 1 + 0.10 * np.arange(n) / n
    mu_vol      = mu_vol * trend
    call_volume = rng.poisson(np.maximum(mu_vol, 0.1))

    # --- avg call duration (seconds) ---
    # slightly longer on Mondays / mornings
    morning = np.where((slots.hour >= 8) & (slots.hour <= 10), 1.1, 1.0)
    mu_dur  = BASE_DURATION * morning * (0.95 + 0.10 * rng.random(n))
    avg_dur = np.maximum(rng.normal(mu_dur, 30), 60)  # ≥ 60 s

    # --- abandonment (calls hung-up before answered) ---
    # higher when volume spike vs "normal"
    congestion        = np.clip((mu_vol - 5) / 50, 0, 1)
    abandon_rate      = 0.03 + 0.12 * congestion + 0.02 * rng.random(n)
    abandoned_calls   = rng.binomial(call_volume, np.clip(abandon_rate, 0, 1))

    df = pd.DataFrame({
        "datetime":        slots,
        "call_volume":     call_volume,
        "avg_duration_s":  avg_dur.round(1),
        "abandoned_calls": abandoned_calls,
    })
    df["abandon_rate"] = (df["abandoned_calls"] / df["call_volume"].clip(lower=1)).round(4)
    return df


if __name__ == "__main__":
    import pathlib
    out = pathlib.Path(__file__).parent / "call_center.csv"
    df  = generate()
    df.to_csv(out, index=False)
    print(f"Saved {len(df):,} rows → {out}")
    print(df.tail())
