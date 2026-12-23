"""Offline only. Reject supplementary WN2 history unless all WN3 gates pass."""

import json, sys
from datetime import timedelta
from . import wn2
from .history import AIR
from zipfile import ZipFile

import lightgbm as lgb
import numpy as np
from scipy.spatial.distance import cdist
from sklearn.metrics import average_precision_score, roc_auc_score

from .analogues import neighbours, standardize
from .backfill import targets, OFFSETS
from .evaluate import _fit

from .labels import iter_days
from .wn3_validation import block, features


def vector(fields):
    z, u, v, t = (np.asarray(fields[k], float) for k in AIR)
    if (
        any(a.shape != (2,) or not np.isfinite(a).all() for a in (z, u, v, t))
        or z[1] <= z[0]
    ):
        raise ValueError("Bad profile")
    dz = (z[1] - z[0]) / 9806.65
    return [
        *u,
        *v,
        *np.hypot(u, v),
        *t,
        (t[0] - t[1]) / dz,
        np.hypot(u[1] - u[0], v[1] - v[0]) / dz,
    ]


def archive(path, labels):
    rows = {o: [] for o in OFFSETS}
    with ZipFile(path) as z:
        if len(z.namelist()) != 2414:
            raise ValueError("Incomplete WN2")
        for name, d, o in wn2.targets():
            r = json.loads(z.read(name))
            if (
                r["format"] != "wn3pg-wn2-v1"
                or r["date"] != str(d)
                or r["offset_days"] != o
                or r["levels"] != [850, 700]
                or r["member"] != 0
                or r["lead_hours"] != 6 + 24 * o
                or r["init_date"] != str(d - timedelta(days=o))
            ):
                raise ValueError(name)
            rows[o].append((vector(r["fields"]), labels[str(d)]))
    return rows


def profile(data, o):
    p = data["native_pressure"]
    i = p["leads"].index(6 + 24 * o)
    if p["levels_hpa"] != [850, 700]:
        raise ValueError("Unexpected levels")
    return vector({k: np.asarray(p["fields"][k])[i, :, 0] for k in AIR})


def metrics(y, p):
    return dict(
        auc=float(roc_auc_score(y, p)),
        ap=float(average_precision_score(y, p)),
        hits=int(y[np.argsort(-p, kind="stable")[:24]].sum()),
    )


def passes(rows):
    def delta(key):
        return sum(r["transfer"][key] - r["base"][key] for r in rows)

    return (
        len(rows) == 5 and delta("auc") > 0 and delta("ap") > 0 and delta("hits") >= 0
    )


def compare(rows, history):
    old, events = zip(*history)
    old = standardize(np.asarray(old), np.ones(len(old), bool))
    labels, x, profiles = zip(*rows)
    x = np.asarray(x, float)
    y = np.array([r["xc60"] for r in labels])
    split = np.array([block(r["date"]) for r in labels])
    fit, stop, train, test = split == 0, split == 1, split < 3, split == 3

    def data(m):
        return x[m], y[m], np.ones(m.sum())

    pilot = _fit(data(fit), data(stop))
    params = {k: v for k, v in pilot.params.items() if k != "num_iterations"}
    tree = lgb.train(
        params,
        lgb.Dataset(x[train], label=y[train]),
        num_boost_round=pilot.best_iteration,
    )
    p_tree = tree.predict(x[test], num_threads=1)
    z = standardize(x[:, :31], train)
    p_knn = neighbours(z, train, test, y)[0]

    distances = cdist(standardize(np.asarray(profiles), train)[test], old)
    ix = np.argsort(distances, axis=1)[:, :30]
    w = 1 / np.maximum(np.take_along_axis(distances, ix, axis=1), 1e-6)
    result = {}
    for outcome, base in (("triangle100", p_knn), ("free100", p_tree)):
        truth = np.array([r[outcome] for r in labels])[test]
        rare = np.array([r[outcome] for r in events])
        signal = (w * rare[ix]).sum(1) / w.sum(1)
        # Weight the older analogue frequency by one fifth, with no holdout tuning.
        candidate = 0.8 * base + 0.2 * signal
        result[outcome] = dict(
            n=len(truth),
            events=int(truth.sum()),
            base=metrics(truth, base),
            transfer=metrics(truth, candidate),
        )
    return result


def run(path, archive_dir, wn2_path):
    labels = {r["date"]: r for r in iter_days(archive_dir)}
    history = archive(wn2_path, labels)
    rows = {o: [] for o in OFFSETS}
    with ZipFile(path) as z:
        if len(z.namelist()) != len(set(z.namelist())) or len(z.namelist()) != 3573:
            raise ValueError("Expected verified WN3 archive")
        for name, d, o in sorted(targets()):
            if name in z.NameToInfo and block(str(d)) is not None:
                data = json.loads(z.read(name))
                x = features(data, d, o)
                rows[o].append((labels[str(d)], x["vector"], profile(data, o)))
    report = {str(o): compare(rs, history[o]) for o, rs in rows.items()}
    for key in ("triangle100", "free100"):
        report[key] = passes([report[str(o)][key] for o in OFFSETS])
    return report


if __name__ == "__main__":
    print(json.dumps(run(*sys.argv[1:]), indent=2, allow_nan=False))
