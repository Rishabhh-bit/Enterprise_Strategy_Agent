"""Vetted Python analytics helpers for the Analyst agent (no arbitrary exec/eval)."""
from typing import Any

import numpy as np
import statsmodels.api as sm


def describe(values: list[float]) -> dict[str, float]:
    arr = np.asarray(values, dtype=float)
    if arr.size == 0:
        return {"count": 0.0, "mean": 0.0, "std": 0.0, "min": 0.0, "median": 0.0, "max": 0.0}
    return {
        "count": float(arr.size),
        "mean": float(np.mean(arr)),
        "std": float(np.std(arr, ddof=1)) if arr.size > 1 else 0.0,
        "min": float(np.min(arr)),
        "median": float(np.median(arr)),
        "max": float(np.max(arr)),
    }


def linear_regression(x: list[float], y: list[float]) -> dict[str, float]:
    if len(x) != len(y) or len(x) < 2:
        return {"slope": 0.0, "intercept": 0.0, "r_squared": 0.0}
    x_arr = sm.add_constant(np.asarray(x, dtype=float))
    y_arr = np.asarray(y, dtype=float)
    model = sm.OLS(y_arr, x_arr).fit()
    return {
        "intercept": float(model.params[0]),
        "slope": float(model.params[1]),
        "r_squared": float(model.rsquared),
    }


def time_series_trend(values: list[float]) -> dict[str, float]:
    if len(values) < 2:
        return {"slope": 0.0, "pct_change": 0.0}
    reg = linear_regression(list(range(len(values))), values)
    first = values[0]
    pct = ((values[-1] - first) / first * 100.0) if first != 0 else 0.0
    return {"slope": reg["slope"], "pct_change": float(pct)}


def cohort_retention(cohort_sizes: list[int], retained_counts: list[int]) -> list[float]:
    return [
        round(100.0 * r / s, 2) if s > 0 else 0.0
        for s, r in zip(cohort_sizes, retained_counts, strict=False)
    ]


def anomalies(values: list[float], z_thresh: float = 3.0) -> list[dict[str, Any]]:
    arr = np.asarray(values, dtype=float)
    if arr.size < 3:
        return []
    med = float(np.median(arr))
    mad = float(np.median(np.abs(arr - med)))
    if mad == 0.0:
        return []
    out: list[dict[str, Any]] = []
    for idx, val in enumerate(arr):
        z = 0.6745 * (float(val) - med) / mad
        if abs(z) >= z_thresh:
            out.append({"index": idx, "value": float(val), "robust_z": round(z, 3)})
    return out
