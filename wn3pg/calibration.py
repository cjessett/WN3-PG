"""Leave-one-day-out checks for one launch cluster's M5 and M6 proxies.

Each target has its own matched days. Compare all three approaches on exactly
those days, reserving at least ten training days per fold. Weather comes from
retrospective analyses. These scores describe personal track calibration and
cannot establish performance on future forecasts or authorize deployment.
"""

from math import isfinite

import numpy as np
from sklearn.impute import SimpleImputer
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import Ridge
from sklearn.model_selection import LeaveOneOut
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from .hrrr import FEATURES

_MIN_TRAIN_DAYS = 10
_TARGETS = {
    "max_alt_msl_m": ("ceiling_m", "ridge_residual"),
    "climb_p50_mps": ("wstar_mps", "isotonic"),
    "climb_p85_mps": ("wstar_mps", "isotonic"),
}


def _observed(value):
    return value is not None and isfinite(value)


def _evaluate(rows, target, proxy, method):
    matched = [
        row for row in rows
        if _observed(row.get(target)) and _observed(row.get(proxy))
    ]
    result = {
        "days": len(matched),
        "skipped_days": len(rows) - len(matched),
        "method": method,
        "proxy": proxy,
        "raw_mae": None,
        "median_mae": None,
        "calibrated_mae": None,
        "beats_both": None,
    }
    if len(matched) <= _MIN_TRAIN_DAYS:
        return result

    y = np.array([row[target] for row in matched], dtype=float)
    raw = np.array([row[proxy] for row in matched], dtype=float)
    median = np.empty_like(y)
    calibrated = np.empty_like(y)
    if method == "ridge_residual":
        x = np.array([
            [row[k] if _observed(row.get(k)) else np.nan for k in FEATURES]
            for row in matched
        ], dtype=float)

    for train, test in LeaveOneOut().split(y):
        median[test] = np.median(y[train])
        if method == "ridge_residual":
            # Fix the penalty before scoring. Fit preprocessing inside each
            # fold and allow optional columns to be absent throughout it.
            model = make_pipeline(
                SimpleImputer(strategy="median", keep_empty_features=True),
                StandardScaler(),
                Ridge(alpha=25.0),
            )
            model.fit(x[train], y[train] - raw[train])
            calibrated[test] = raw[test] + model.predict(x[test])
        else:
            model = IsotonicRegression(increasing=True, out_of_bounds="clip")
            model.fit(raw[train], y[train])
            calibrated[test] = model.predict(raw[test])

    for name, predictions in (
        ("raw_mae", raw), ("median_mae", median), ("calibrated_mae", calibrated)
    ):
        result[name] = float(np.mean(np.abs(y - predictions)))
    result["beats_both"] = result["calibrated_mae"] < min(
        result["raw_mae"], result["median_mae"]
    )
    return result


def evaluate_calibration(rows):
    """Return MAE in target units. Null scores mean fewer than 11 usable days."""
    rows = list(rows)
    if len({row["date"] for row in rows}) != len(rows):
        raise ValueError("Aggregate tracks to one row per local date before scoring")
    return {
        target: _evaluate(rows, target, proxy, method)
        for target, (proxy, method) in _TARGETS.items()
    }
