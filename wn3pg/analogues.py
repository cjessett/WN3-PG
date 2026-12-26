"""Matched historical comparisons using only pre-test forecasts as neighbours."""

import json
import sys
from contextlib import ExitStack
from zipfile import ZipFile

import lightgbm as lgb
import numpy as np
from scipy.spatial.distance import cdist
from sklearn.metrics import average_precision_score, roc_auc_score

from .backfill import OFFSETS, targets
from .corridor_validation import matched
from .evaluate import _fit
from .labels import iter_days
from .synoptic import LAT, LON
from .wn3_validation import block


def select_columns(z, y, count=12):
    # Standardized training class differences, then prune absolute correlation.
    order = np.argsort(-abs(z[y == 1].mean(0) - z[y == 0].mean(0)), kind="stable")
    keep = []
    for j in order:
        if z[:, j].std() < 0.01:
            continue
        if all(abs(z[:, j] @ z[:, k]) / len(z) < 0.85 for k in keep):
            keep.append(j)
        if len(keep) == count:
            break
    return keep


def standardize(x, fit):
    median = np.nanmedian(x[fit], axis=0)
    clean = np.where(np.isfinite(x), x, median)
    sd = clean[fit].std(0)
    return (clean - clean[fit].mean(0)) / np.where(sd > 1e-9, sd, 1)


def neighbours(z, fit, query, y, k=15):
    dist = cdist(z[query], z[fit])
    idx = np.argsort(dist, axis=1, kind="stable")[:, :k]
    w = 1 / np.maximum(np.take_along_axis(dist, idx, axis=1), 1e-6)
    return (w * y[fit][idx]).sum(1) / w.sum(1), np.flatnonzero(fit)[idx]


def describe(scores, labels):
    result = {}
    for key in ("xc60", "triangle100", "free100"):
        y = np.array([r[key] for r in labels])
        result[key] = dict(
            auc=float(roc_auc_score(y, scores)),
            ap=float(average_precision_score(y, scores)),
            events=int(y.sum()),
            top24=int(y[np.argsort(-scores, kind="stable")[:24]].sum()),
        )
    return result


def window(east, west):
    """Conservative summaries over sampled sites and times on both routes."""
    sides = (east, west)
    out = {
        "light_floor": min(r["joint_light_fraction"] for r in sides),
        "warming_floor": min(r["min_warming"] for r in sides),
        "solar_floor": min(r["min_solar_sum"] for r in sides),
        "surface_growth": max(r["max_surface_growth"] for r in sides),
    }
    for key, extreme in (("min_lapse", min), ("worst_speed_850", max),
                         ("worst_speed_700", max)):
        values = [extreme(r[f"{key}_{h}"] for r in sides) for h in (11, 12, 15)]
        out[key] = extreme(values)
        out[key + "_change"] = values[-1] - values[0]
    return {"window:" + k: v for k, v in out.items()}


def evaluate(rows, names):
    labels, values = zip(*rows)
    x = np.asarray(values, float)
    y = np.asarray([r["xc60"] for r in labels])
    f = np.array([block(r["date"]) for r in labels])
    fit, stop, cal, test = [f == i for i in range(4)]
    # Seasonal departures use the fit year only, not a climate normal.
    seasonal = np.column_stack((np.ones(len(x)), x[:, -3:-1]))
    for j, key in enumerate(names):
        if key.startswith("syn:z500_"):
            beta = np.linalg.lstsq(seasonal[fit], x[fit, j], rcond=None)[0]
            x[:, j] -= seasonal @ beta
    z = standardize(x, fit)
    original = [i for i, n in enumerate(names[:-3]) if not n.startswith("window:")]
    keep = [original[i] for i in select_columns(z[fit][:, original], y[fit])]
    local = list(range(31))
    extra = [i for i, n in enumerate(names) if n.startswith("layer:")]
    syn = [i for i, n in enumerate(names) if n.startswith("syn:")]
    win = [i for i, n in enumerate(names) if n.startswith("window:")]
    calendar = list(range(len(names) - 3, len(names)))
    report = {"selected": [names[j] for j in keep]}
    candidates = {}
    for mode, cols in [
        ("local", local),
        ("window", local + win),
        *([("combined", local + syn + win)] if syn else []),
        ("layers", local + extra),
        *([("synoptic", local + syn)] if syn else []),
        ("all", original),
        ("compact", keep),
    ]:

        def data(mask):
            return (x[mask][:, cols + calendar], y[mask], np.ones(mask.sum()))

        model = _fit(data(fit), data(stop))
        pred = model.predict(x[:, cols + calendar], num_threads=1)
        candidates[mode] = pred
        if mode in ("local", "synoptic", "window", "combined"):
            refit = np.zeros(len(x))
            for query, library in ((cal, fit | stop), (test, fit | stop | cal)):
                a, b, w = data(library)
                params = {
                    key: value
                    for key, value in model.params.items()
                    if key != "num_iterations"
                }
                full = lgb.train(
                    params,
                    lgb.Dataset(a, label=b, weight=w),
                    num_boost_round=model.best_iteration,
                )
                refit[query] = full.predict(data(query)[0], num_threads=1)
            candidates["tree_expanding" if mode == "local" else "tree_" + mode] = refit
        if mode in ("compact", "local"):
            scores, idx = neighbours(z[:, cols], fit, cal | test, y)
            arr = np.zeros(len(x))
            arr[cal | test] = scores
            candidates["knn_" + mode] = arr
            if mode == "local":
                report["neighbours"] = {
                    labels[j]["date"]: [labels[i]["date"] for i in near[:5]]
                    for j, near in zip(np.flatnonzero(cal | test), idx)
                    if test[j] and labels[j]["triangle100"]
                }
    # Expand the archive only after the preceding labels are historical.
    for query, library in ((cal, fit | stop), (test, fit | stop | cal)):
        z_full = standardize(x[:, local], library)
        score, near = neighbours(z_full, library, query, y)
        candidates.setdefault("knn_expanding", np.zeros(len(x)))[query] = score
        for mode, cols in [("window", local + win), ("combined", local + syn + win)]:
            if mode == "combined" and not syn:
                continue
            zw = standardize(x[:, cols], library)
            candidates.setdefault("knn_" + mode, np.zeros(len(x)))[query] = neighbours(
                zw, library, query, y
            )[0]
        if syn:
            zs = standardize(x[:, local + syn], library)
            candidates.setdefault("knn_synoptic", np.zeros(len(x)))[query] = neighbours(
                zs, library, query, y
            )[0]
        if query is test:
            report["expanded_neighbours"] = {
                labels[j]["date"]: [labels[i]["date"] for i in ix[:5]]
                for j, ix in zip(np.flatnonzero(test), near)
                if labels[j]["triangle100"]
            }
    metrics = {}
    for mode, scores in candidates.items():
        metrics[mode] = {"validation_auc": float(roc_auc_score(y[cal], scores[cal]))}
    report["choice"] = max(metrics, key=lambda m: metrics[m]["validation_auc"])
    dates = [r for r, t in zip(labels, test) if t]
    for mode, scores in candidates.items():
        s = scores[test]
        metrics[mode].update(describe(s, dates))
        for target in ("triangle100", "free100", "xc60"):
            cutoff = np.quantile(scores[cal], 0.9)
            metrics[mode][target]["flags"] = int((s >= cutoff).sum())
            metrics[mode][target]["hits"] = sum(
                l[target] for l, v in zip(dates, s) if v >= cutoff
            )
        metrics[mode]["ranks"] = {
            r["date"]: [int((s > p).sum() + 1), int((s >= p).sum())]
            for r, p in zip(dates, s)
            if r["triangle100"]
        }
    report["models"] = metrics
    return report


def run(sb, east, west, archive, syn=None):
    labels = {r["date"]: r for r in iter_days(archive)}
    rows = {o: [] for o in OFFSETS}
    schema = {}
    local = [
        f"{key}_{h}"
        for h in (8, 11, 15)
        for key in ("temp", "dew_gap", "solar", "wind_sin", "wind_cos")
    ]
    local += [
        f"{key}_{h}"
        for h in (11, 15)
        for key in (
            "speed850",
            "along850",
            "cross850",
            "speed700",
            "along700",
            "cross700",
            "lapse",
            "shear",
        )
    ]
    names = None
    with ExitStack() as stack:
        files = [
            stack.enter_context(ZipFile(path))
            for path in [sb, east, west] + ([syn] if syn else [])
        ]
        for z in files:
            if len(z.namelist()) != len(set(z.namelist())):
                raise ValueError("Duplicate pair")
        for name, d, o in sorted(targets()):
            if block(str(d)) is None or any(name not in z.NameToInfo for z in files):
                continue
            base, e, w, *upper = [json.loads(z.read(name)) for z in files]
            x = matched(base, {"corridor": e, "west": w}, d, o, schema)
            fields = {
                side + ":" + key: r["features"][key]
                for side, r in [("east", e), ("west", w)]
                for key in sorted(r["features"])
            }
            for i, p in enumerate((850, 700)):
                for k in ("height_m", "temp_k"):
                    a, b = [base["rows"][j]["profile"][i][k] for j in (3, 7)]
                    fields[f"layer:{p}_{k}"] = a
                    fields[f"layer:{p}_{k}_change"] = b - a
            if upper:
                r = upper[0]
                if (
                    r["lat"] != LAT
                    or r["lon"] != LON
                    or r["leads"] != base["native_pressure"]["leads"]
                    or len(r["features"]) != 18
                    or r["format"] != "wn3pg-synoptic-v1"
                    or any(r[k] != base[k] for k in ("date", "offset_days", "init_utc"))
                ):
                    raise ValueError(name)
                fields.update(
                    {"syn:" + k: r["features"][k] for k in sorted(r["features"])}
                )
            fields.update(window(e["features"], w["features"]))
            columns = local + list(fields) + ["sin", "cos", "weekend"]
            if names is not None and names != columns:
                raise ValueError("Inconsistent features")
            names = columns
            if not np.isfinite(list(fields.values())).all():
                raise ValueError(name)
            rows[o].append(
                (
                    labels[str(d)],
                    x["vector"][:-3] + list(fields.values()) + x["calendar"],
                )
            )
    return {str(o): evaluate(rs, names) for o, rs in rows.items()}


if __name__ == "__main__":
    print(json.dumps(run(*sys.argv[1:]), allow_nan=False, indent=2))
