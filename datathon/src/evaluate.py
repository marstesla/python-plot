"""
Asymmetric evaluation metrics.

Grading rule
------------
  over-staffing penalty  β > α  under-staffing penalty

For staffing errors we use an asymmetric MAE:
    loss(y_pred, y_true) =
        β * max(y_pred - y_true, 0)   (over-staff)
      + α * max(y_true - y_pred, 0)   (under-staff)

For volume / duration forecasts we report standard RMSE + MAPE as well.
"""

import numpy as np
import pandas as pd


def asymmetric_staffing_loss(y_pred: np.ndarray,
                              y_true: np.ndarray,
                              over_penalty:  float = 2.0,
                              under_penalty: float = 1.0) -> float:
    diff       = y_pred - y_true
    over_err   = np.maximum(diff,  0)
    under_err  = np.maximum(-diff, 0)
    total_loss = over_penalty * over_err + under_penalty * under_err
    return float(total_loss.mean())


def rmse(y_pred: np.ndarray, y_true: np.ndarray) -> float:
    return float(np.sqrt(np.mean((y_pred - y_true) ** 2)))


def mape(y_pred: np.ndarray, y_true: np.ndarray, eps: float = 1.0) -> float:
    return float(np.mean(np.abs(y_pred - y_true) / (np.abs(y_true) + eps)) * 100)


def evaluate(results: pd.DataFrame,
             over_penalty:  float = 2.0,
             under_penalty: float = 1.0) -> dict:
    """
    Compute all metrics given a results DataFrame with columns:
        pred_volume, true_volume (if available)
        pred_duration_s, true_duration_s (if available)
        recommended_agents, true_agents (if available)
    Returns a dict of metric_name → value.
    """
    metrics = {}

    if "true_volume" in results and "pred_volume" in results:
        v_pred = results["pred_volume"].values.astype(float)
        v_true = results["true_volume"].values.astype(float)
        metrics["volume_rmse"] = rmse(v_pred, v_true)
        metrics["volume_mape"] = mape(v_pred, v_true)

    if "true_duration_s" in results and "pred_duration_s" in results:
        d_pred = results["pred_duration_s"].values.astype(float)
        d_true = results["true_duration_s"].values.astype(float)
        metrics["duration_rmse"] = rmse(d_pred, d_true)
        metrics["duration_mape"] = mape(d_pred, d_true)

    if "true_agents" in results and "recommended_agents" in results:
        a_pred = results["recommended_agents"].values.astype(float)
        a_true = results["true_agents"].values.astype(float)
        metrics["staffing_asym_loss"] = asymmetric_staffing_loss(
            a_pred, a_true, over_penalty, under_penalty
        )
        metrics["staffing_rmse"] = rmse(a_pred, a_true)

    return metrics


def print_metrics(metrics: dict):
    print("\n=== Evaluation Metrics ===")
    for k, v in metrics.items():
        print(f"  {k:<30s} {v:.4f}")
