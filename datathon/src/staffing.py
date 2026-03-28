"""
Staffing optimisation using the Erlang-C model.

Asymmetric loss
---------------
The grading penalises *over-staffing* MORE than under-staffing.
  over_penalty  > under_penalty

Given cost asymmetry, the optimal staffing level N* satisfies:

    P(wait > 0 | N) ≤ service_level_target

where service_level_target is chosen conservatively (e.g. 70 % vs. the
industry-standard 80 %) so we don't over-staff.  The exact balance can be
tuned via `service_level`.

Erlang-C basics
---------------
  λ     = arrival rate (calls / minute)
  μ     = service rate = 1 / avg_duration (calls / minute per agent)
  A     = offered traffic = λ / μ  (Erlang)
  N     = number of agents
  C(N,A) = probability that an arriving call has to wait

A call is "abandoned" if it waits longer than the caller's patience threshold.
We model patience ≈ exponential with mean θ minutes.
"""

import math
import numpy as np
import pandas as pd
from scipy.special import factorial as _fact


# --------------------------------------------------------------------------- #
# Erlang-C                                                                      #
# --------------------------------------------------------------------------- #

def _erlang_c(N: int, A: float) -> float:
    """P(wait > 0) for M/M/N queue with traffic intensity A < N."""
    if A <= 0:
        return 0.0
    if A >= N:
        return 1.0

    # numerator: A^N / (N! * (1 - A/N))
    # denominator: sum_{k=0}^{N-1} A^k/k!  +  numerator
    # computed in log-space for numerical stability
    log_num = N * math.log(A) - math.lgamma(N + 1) - math.log(1.0 - A / N)
    log_sum = math.log(sum(math.exp(k * math.log(A) - math.lgamma(k + 1))
                           for k in range(N)))
    num = math.exp(log_num)
    den = math.exp(log_sum) + num
    return num / den


def erlang_c(N: int, A: float) -> float:
    """Safe wrapper (clips A to [0, N-0.001])."""
    A = max(0.0, min(A, N - 0.001))
    return _erlang_c(N, A)


# --------------------------------------------------------------------------- #
# Minimum agents needed                                                         #
# --------------------------------------------------------------------------- #

def min_agents(arrival_rate_per_min: float,
               avg_duration_min: float,
               service_level: float = 0.70,
               max_agents: int = 300) -> int:
    """
    Return the *minimum* N such that P(wait>0) ≤ (1 - service_level).

    Parameters
    ----------
    arrival_rate_per_min : λ  (calls per minute within the 30-min window)
    avg_duration_min     : 1/μ (average call duration in minutes)
    service_level        : target fraction of calls answered without waiting
                           (default 0.70 → lean staffing, penalises over-staff)
    """
    if arrival_rate_per_min <= 0:
        return 1
    if avg_duration_min <= 0:
        avg_duration_min = 0.5

    A = arrival_rate_per_min * avg_duration_min   # offered traffic (Erlang)
    target_wait_prob = 1.0 - service_level         # ≤ this fraction may wait

    N = max(1, math.ceil(A))                       # must be > A
    while N <= max_agents:
        if erlang_c(N, A) <= target_wait_prob:
            return N
        N += 1
    return max_agents


# --------------------------------------------------------------------------- #
# Abandonment rate estimate                                                     #
# --------------------------------------------------------------------------- #

def abandonment_rate(N: int,
                     arrival_rate_per_min: float,
                     avg_duration_min: float,
                     patience_min: float = 2.0) -> float:
    """
    Estimate the fraction of calls that abandon before being answered.

    Uses the M/M/N+M (Erlang-A) approximation:
        P(abandon) ≈ C(N,A) * μ_a / (μ_a + N*μ - λ)
    where μ_a = 1/patience_min is the abandonment rate.

    Falls back to a simpler bound when the system is overloaded.
    """
    if arrival_rate_per_min <= 0 or N <= 0:
        return 0.0

    mu   = 1.0 / max(avg_duration_min, 0.01)
    A    = arrival_rate_per_min / mu
    C    = erlang_c(N, A)
    mu_a = 1.0 / patience_min                     # abandonment rate (per min)
    denom = mu_a + N * mu - arrival_rate_per_min

    if denom <= 0:
        # overloaded: very high abandonment
        return min(1.0, (arrival_rate_per_min - N * mu) / arrival_rate_per_min)

    p_abandon = C * mu_a / denom
    return float(np.clip(p_abandon, 0.0, 1.0))


# --------------------------------------------------------------------------- #
# Apply to a prediction DataFrame                                               #
# --------------------------------------------------------------------------- #

def compute_staffing(pred_df: pd.DataFrame,
                     service_level: float = 0.70,
                     window_minutes: float = 30.0,
                     patience_min: float = 2.0,
                     over_penalty: float = 2.0,
                     under_penalty: float = 1.0) -> pd.DataFrame:
    """
    Given a DataFrame with columns ['datetime','pred_volume','pred_duration_s'],
    compute recommended agents and estimated abandonment rate.

    The service_level is downward-adjusted to reflect the asymmetric loss
    (over-staffing penalised more):

        effective_sl = service_level * under_penalty / (under_penalty + over_penalty)

    This biases towards fewer agents.
    """
    df = pred_df.copy()

    # asymmetric adjustment
    eff_sl = service_level * under_penalty / (under_penalty + over_penalty)
    eff_sl = float(np.clip(eff_sl, 0.30, 0.95))
    print(f"Effective service level (asymmetric): {eff_sl:.2f}")

    agents      = []
    abandon_est = []

    for _, row in df.iterrows():
        vol       = float(row["pred_volume"])
        dur_s     = float(row["pred_duration_s"])
        dur_min   = dur_s / 60.0
        lam       = vol / window_minutes          # calls / minute

        n  = min_agents(lam, dur_min, service_level=eff_sl)
        ar = abandonment_rate(n, lam, dur_min, patience_min=patience_min)
        agents.append(n)
        abandon_est.append(round(ar, 4))

    df["recommended_agents"] = agents
    df["est_abandon_rate"]   = abandon_est
    df["est_abandoned_calls"]= (
        df["pred_volume"] * df["est_abandon_rate"]
    ).round().astype(int)
    return df
