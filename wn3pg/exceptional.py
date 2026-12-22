"""Offline feature comparisons. HRRR analyses never enter the WN3 models."""

from datetime import date
import gzip
import json
import sys
from pathlib import Path
from zipfile import ZipFile
import numpy as np
from sklearn.metrics import roc_auc_score, average_precision_score
from .backfill import targets, OFFSETS
from .ensemble import components
from .evaluate import _fit
from .hrrr import _samples, _profile, _surface, FEATURES
from .labels import iter_days
from .wn3_validation import block, features, samples
from .harmonize import pressure_features


def variants(data, d, o):
    x = features(data, d, o)
    rows = {r["hour"]: r for r in data["rows"]}
    spread = []
    light = []
    for h in (11, 15):
        r = rows[h]
        for p in (850, 700):
            u, v = components(data["native_pressure"], r["lead_hours"], p)
            speed = np.hypot(u, v)
            mean = speed.mean()
            agreement = np.hypot(u.mean(), v.mean()) / mean if mean else 0.0
            spread.extend([agreement, *np.quantile(speed, [0.1, 0.5, 0.9])])
            light.append(speed <= (5 if p == 850 else 8))
    spread.append(np.logical_and.reduce(light).mean())

    def change(a, b):
        return b - a if a is not None and b is not None else None

    def surface(h, k):
        return rows[h]["surface"][k]

    evolution = [
        surface(11, "temperature_2m_mean") - surface(8, "temperature_2m_mean"),
        surface(15, "wind_speed_10m_mean") - surface(11, "wind_speed_10m_mean"),
    ]
    f = {h: pressure_features(rows[h]["profile"]) for h in (11, 12, 15)}
    for k in (
        "lapse_850_700_c_km",
        "wind_850_mps",
        "wind_700_mps",
        "shear_850_700_mps_km",
    ):
        evolution.extend(change(f[a][k], f[b][k]) for a, b in ((11, 12), (11, 15)))
    for mode, extra in [
        ("spread", spread),
        ("change", evolution),
        ("both", spread + evolution),
    ]:
        x[mode] = x["vector"][:-3] + extra + x["calendar"]
    return x


def corridor(day, sites):
    points = []
    sustained = []
    for point in (
        "santa_barbara",
        "montecito",
        "carpinteria",
        "rincon",
        "casitas",
        "ojai",
    ):
        site = sites.get(point, {})
        s = _samples(day, site.get("surface", []), "hrrr_sfc_anl", point)
        p = _samples(day, site.get("profile", []), "hrrr_prs_anl", point)
        r = dict.fromkeys(FEATURES)
        _surface(s, r)
        _profile(p, s.get((11, "terrain")), r)
        depths = [s.get((h, "boundary_layer_depth")) for h in range(11, 16)]
        if None in r.values() or None in depths:
            return None
        points.append(list(r.values()))
        sustained.append(min(depths))
    a = np.asarray(points)
    return dict(
        local=a[0].tolist(),
        corridor=[
            *a[0],
            *a.min(axis=0),
            *a.max(axis=0),
            *(a[-1] - a[0]),
            min(sustained),
        ],
    )


def screen(parts, mode, target="xc60", outcome="triangle100"):
    train, stop, cal, test = [samples(p, mode, target) for p in parts]
    model = _fit(train, stop)
    threshold = np.quantile(model.predict(cal[0], num_threads=1), 0.9)
    scores = model.predict(test[0], num_threads=1)
    y = np.asarray([r[outcome] for r, _ in parts[3]])
    flagged = scores >= threshold
    return dict(
        iterations=model.best_iteration,
        event_ranks={
            label["date"]: [
                int((scores > score).sum() + 1),
                int((scores >= score).sum()),
            ]
            for (label, _), score in zip(parts[3], scores)
            if label[outcome]
        },
        n=len(y),
        events=int(y.sum()),
        flags=int(flagged.sum()),
        hits=int(y[flagged].sum()),
        **{
            ("triangle_auc" if outcome == "triangle100" else "free_auc"): float(
                roc_auc_score(y, scores)
            )
            if len(np.unique(y)) == 2
            else None
        },
        ap=float(average_precision_score(y, scores)) if y.any() else None,
        target_auc=float(roc_auc_score(test[1], scores))
        if len(np.unique(test[1])) == 2
        else None,
        unique=int(len(np.unique(scores))),
    )


def run(path, archive, hrrr):
    labels = {r["date"]: r for r in iter_days(archive)}
    parts = {o: [[] for _ in range(4)] for o in OFFSETS}
    analysis = [[] for _ in range(4)]
    with ZipFile(path) as z:
        for name, d, o in sorted(targets()):
            b = block(str(d))
            if b is None or name not in z.NameToInfo:
                continue
            parts[o][b].append(
                (labels[str(d)], variants(json.loads(z.read(name)), d, o))
            )
    result = {}
    for o, folds in parts.items():
        result[str(o)] = {
            m: screen(folds, m)
            for m in ("vector", "member", "spread", "change", "both")
        }
        result[str(o)]["direct"] = screen(folds, "vector", "triangle100")
    days = {d for _, d, o in targets() if o == 0 and block(str(d)) is not None}
    for filename in sorted({Path(hrrr) / f"{d:%Y}/{d:%m}.json.gz" for d in days}):
        with gzip.open(filename) as stream:
            for key, sites in sorted(json.load(stream).items()):
                d = date.fromisoformat(key)
                if d not in days:
                    continue
                x = corridor(d, sites)
                if x:
                    analysis[block(key)].append((labels[key], x))
    result["analysis"] = {m: screen(analysis, m) for m in ("local", "corridor")}
    result["analysis"]["days"] = list(map(len, analysis))
    return result


if __name__ == "__main__":
    print(json.dumps(run(*sys.argv[1:]), indent=2, allow_nan=False))
