# Datathon — Call Center Volume & Staffing Prediction

## Problem

Given two years of historical call-center data plus the current year's Jan–Jul records,
predict for **every 30-minute slot in August**:

| Output | Description |
|--------|-------------|
| `predicted_call_volume` | Number of inbound calls per 30-min slot |
| `predicted_avg_duration_s` | Average call duration (seconds) per slot |
| `recommended_agents` | Minimum staff needed to handle the load |
| `est_abandon_rate` | Fraction of callers who hang up before being answered |
| `est_abandoned_calls` | Absolute count of abandoned calls |

**Grading**: auto-scored on prediction error; **over-staffing is penalised more heavily
than under-staffing**, so the staffing model deliberately targets a lower service level
(≈70 % vs. the industry-standard 80 %).

---

## Method

### 1. Forecasting (LightGBM + quantile regression)

- **Features**: cyclic hour/day-of-week/month encodings, public holidays,
  lag features at 1-day / 1-week / 2-week / 3-month horizons, 4-week rolling mean & std.
- **Loss**: quantile loss at α = 0.40 (slightly below median) to produce lean predictions.
- **Two separate models**: one for `call_volume`, one for `avg_duration_s`.
- **Time-series cross-validation** (3-fold, forward walk) to select `n_estimators`.

### 2. Staffing Optimisation (Erlang-C)

The classic **M/M/N** queuing model:

```
λ  = arrival rate  = predicted_volume / 30  (calls/min)
μ  = service rate  = 1 / predicted_avg_duration  (completions/min/agent)
A  = offered traffic = λ / μ  (Erlang)
C(N, A) = P(caller waits) = Erlang-C formula
```

Minimum agents `N` is the smallest integer where `C(N, A) ≤ 1 − effective_service_level`.

Because over-staffing is penalised more:

```
effective_sl = base_sl × under_penalty / (under_penalty + over_penalty)
             = 0.70 × 1 / (1 + 2) ≈ 0.23
```

This naturally yields a lean staffing plan.

### 3. Abandonment Rate (Erlang-A approximation)

```
P(abandon) ≈ C(N, A) × μ_patience / (μ_patience + N×μ − λ)
```

where `μ_patience = 1 / patience_threshold` (default: 2 minutes).

---

## Project Structure

```
datathon/
├── data/
│   └── generate_synthetic_data.py   # synthetic data generator (replace with real data)
├── src/
│   ├── preprocess.py                # load, clean, forward-fill
│   ├── features.py                  # calendar + lag + rolling features
│   ├── forecast.py                  # LightGBM quantile models
│   ├── staffing.py                  # Erlang-C staffing + abandonment
│   └── evaluate.py                  # asymmetric loss + RMSE/MAPE
├── train.py                         # training pipeline
├── predict.py                       # prediction + submission generation
├── main.py                          # end-to-end runner
├── requirements.txt
└── README.md
```

---

## Quick Start

```bash
pip install -r requirements.txt

# Run the full pipeline (generates synthetic data on first run)
python main.py

# Or step-by-step with your own data:
python train.py   --data path/to/your_data.csv
python predict.py --data path/to/your_data.csv --output submission.csv
```

Expected CSV schema for `your_data.csv`:

| Column | Type | Description |
|--------|------|-------------|
| `datetime` | ISO-8601 | Slot start time (30-min intervals) |
| `call_volume` | int | Calls received in this slot |
| `avg_duration_s` | float | Average call duration (seconds) |
| `abandoned_calls` | int | (optional) calls abandoned |

---

## Key Parameters

| Parameter | Default | Effect |
|-----------|---------|--------|
| `quantile_alpha` | 0.40 | Forecast quantile; lower → fewer calls predicted → fewer staff |
| `service_level` | 0.70 | Base service level target for Erlang-C |
| `over_penalty` | 2.0 | Relative penalty for over-staffing (grading weight) |
| `under_penalty` | 1.0 | Relative penalty for under-staffing (grading weight) |
| `patience_min` | 2.0 | Caller patience before abandonment (minutes) |

Tune `quantile_alpha` and `service_level` to match the exact penalty ratio provided
by the competition.
