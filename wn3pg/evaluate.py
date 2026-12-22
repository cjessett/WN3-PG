"""Retrospective M1–M4 comparisons. No feature here is an as-issued forecast."""

from datetime import date

import lightgbm as lgb
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (average_precision_score, brier_score_loss,
                             confusion_matrix, f1_score, mean_pinball_loss, roc_auc_score)

from .dataset import predictors

BINARY = ("has_flight", "xc60", "triangle100", "top_triangle")
QUANTILES = {"top_km": (0.50, 0.85), "launch_minutes": (0.10, 0.50)}


def blocks(rows, year):
    """Fit through Y−3, early-stop Y−2, calibrate Y−1, test Y."""
    groups = [[], [], [], []]
    for row in rows:
        y = date.fromisoformat(row["date"]).year
        if y <= year:
            groups[max(0, 3 + y - year)].append(row)
    if any(not block for block in groups):
        raise ValueError(f"Missing chronological block for test year {year}")
    return groups


def samples(rows, target):
    """Conditional targets skip empty days. Each day has unit total weight."""
    x, y, weights = [], [], []
    for row in rows:
        if target in (*QUANTILES, "top_triangle") and not row["has_flight"]:
            continue
        values = row[target] if target == "launch_minutes" else [row[target]]
        if not values or None in values:
            raise ValueError(f"Missing {target} for {row['date']}")
        features = predictors(row)
        x.extend([features] * len(values))
        y.extend(values)
        weights.extend([1 / len(values)] * len(values))
    if not y:
        raise ValueError(f"No eligible observations for {target}")
    return np.asarray(x), np.asarray(y), np.asarray(weights)


def _fit(train, stop, alpha=None):
    params = dict(objective="binary" if alpha is None else "quantile",
                  num_leaves=7, learning_rate=0.05, min_data_in_leaf=20,
                  lambda_l2=1.0, num_threads=1, verbosity=-1, seed=12,
                  deterministic=True, force_col_wise=True)
    if alpha is not None:
        params["alpha"] = alpha
    fit = lgb.Dataset(train[0], label=train[1], weight=train[2])
    valid = lgb.Dataset(stop[0], label=stop[1], weight=stop[2], reference=fit)
    return lgb.train(params, fit, num_boost_round=300, valid_sets=[valid],
                     callbacks=[lgb.early_stopping(25, verbose=False)])


def classification(y, p):
    y, p = np.asarray(y), np.asarray(p)
    both = len(np.unique(y)) == 2
    return dict(events=int(y.sum()), n=len(y), brier=float(brier_score_loss(y, p)),
                auc=float(roc_auc_score(y, p)) if both else None,
                average_precision=float(average_precision_score(y, p)) if both else None,
                macro_f1=float(f1_score(y, p >= 0.5, labels=[0, 1], average="macro", zero_division=0)),
                confusion=confusion_matrix(y, p >= 0.5, labels=[0, 1]).tolist())


def _binary(data, target):
    fit, stop, cal, test = data
    if len(np.unique(fit[1])) != 2:
        raise ValueError(f"Insufficient training classes for {target}")
    model = _fit(fit, stop)
    x, y, _ = test
    raw = model.predict(x, num_threads=1)
    base = np.full(len(y), fit[1].mean())
    result = dict(iterations=model.best_iteration, reference=classification(y, base),
                  raw=classification(y, raw))
    if target != "top_triangle" and len(np.unique(cal[1])) == 2:
        # A regularized sigmoid on prior-year logits. Very few events can make
        # rare-target calibration unstable, so retain raw scores for comparison.
        def logits(matrix):
            return model.predict(matrix, raw_score=True, num_threads=1).reshape(-1, 1)
        sigmoid = LogisticRegression().fit(logits(cal[0]), cal[1])
        result["platt"] = classification(y, sigmoid.predict_proba(logits(x))[:, 1])
        result["calibration_events"] = int(cal[1].sum())
    return result


def _quantiles(data, target):
    fit, stop, _, test = data
    x, y, weights = test
    x = x.copy()
    if target == "launch_minutes":
        x[:, -1] = 1  # standardize to weekend availability, per the model plan
    levels = QUANTILES[target]
    models = [_fit(fit, stop, alpha) for alpha in levels]
    preds = np.column_stack([m.predict(x, num_threads=1) for m in models])
    crossed = int(np.sum(preds[:, 0] > preds[:, 1]))
    preds.sort(axis=1)
    order = np.argsort(fit[1])
    cdf = np.cumsum(fit[2][order]) / fit[2].sum()

    def score(q, prediction):
        return dict(loss=float(mean_pinball_loss(y, prediction, sample_weight=weights, alpha=q)),
                    coverage=float(np.average(y <= prediction, weights=weights)))

    result = dict(n=len(y), days=round(float(weights.sum())), crossings=crossed)
    for j, q in enumerate(levels):
        ref = fit[1][order[np.searchsorted(cdf, q)]]
        result[f"p{round(q * 100)}"] = dict(iterations=models[j].best_iteration,
                                           reference=score(q, np.full(len(y), ref)),
                                           model=score(q, preds[:, j]))
    return result


def evaluate(rows, years=(2024, 2025, 2026)):
    report = {}
    for year in years:
        split = blocks(rows, year)
        result = {"days_by_block": list(map(len, split))}
        for target in (*BINARY, *QUANTILES):
            data = [samples(block, target) for block in split]
            evaluate_target = _binary if target in BINARY else _quantiles
            result[target] = evaluate_target(data, target)
        report[str(year)] = result
    return report
