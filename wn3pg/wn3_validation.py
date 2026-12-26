"""Historical WN3 validation. Run with the private ZIP and Ridgecast data checkout."""

import json
import sys
from datetime import datetime, UTC
from math import sin, cos, tau, radians
from zipfile import ZipFile
import numpy as np
from sklearn.metrics import roc_auc_score
from .backfill import targets, OFFSETS
from .history import plan, POINT, SOLAR, AIR
from .labels import iter_days
from .ensemble import speeds
from .harmonize import pressure_features
from .evaluate import BINARY, QUANTILES, _binary, _quantiles, _fit


def features(data, d, o):
    init, valid, leads, steps = plan(d, o, datetime(2027, 1, 1, tzinfo=UTC))
    native = data["native_pressure"]
    rows = data["rows"]
    if (
        data["date"] != str(d)
        or data["offset_days"] != o
        or tuple(data["site"]) != POINT
        or datetime.fromisoformat(data["init_utc"]) != init
        or native["leads"] != steps
        or [r["hour"] for r in rows] != list(valid)
    ):
        raise ValueError(f"Invalid key or timeline {d} {o}")
    for k in AIR:
        field = np.asarray(native["fields"][k])
        if field.shape != (len(steps), 2, 64) or not np.isfinite(field).all():
            raise ValueError(k)
    phase = tau * (d.timetuple().tm_yday - 1) / 365.2425
    calendar = [sin(phase), cos(phase), int(d.weekday() >= 5)]
    surface = []
    wind = [[], []]
    for r in rows:
        h = r["hour"]
        if (
            datetime.fromisoformat(r["valid_utc"]) != valid[h]
            or r["lead_hours"] != leads[h]
        ):
            raise ValueError("Mismatched lead")
        s = r["surface"]
        if not np.isfinite(list(s.values())).all():
            raise ValueError("Invalid surface")
        if h not in (8, 11, 15):
            continue
        t = s["temperature_2m_mean"]
        a = radians(s["wind_direction_10m_mean"])
        v = s["wind_speed_10m_mean"]
        surface.extend(
            [t, t - s["dewpoint_temperature_2m_mean"], s[SOLAR], v * sin(a), v * cos(a)]
        )
        if h == 8:
            continue
        f = pressure_features(r["profile"])
        for level in (850, 700):
            pair = speeds(native, leads[h], level)
            ref = f[f"wind_{level}_mps"]
            if ref is not None and not np.isclose(pair[0], ref, atol=1e-4):
                raise ValueError("Wind reconstruction failed")
            for i, w in enumerate(wind):
                w.extend(
                    [
                        pair[i] if ref is not None else None,
                        f[f"along_{level}_mps"],
                        f[f"cross_{level}_mps"],
                    ]
                )
        for w in wind:
            w.extend([f["lapse_850_700_c_km"], f["shear_850_700_mps_km"]])
    return dict(
        calendar=calendar,
        vector=surface + wind[0] + calendar,
        member=surface + wind[1] + calendar,
    )


def samples(rows, mode, target):
    x, y, w = [], [], []
    for label, weather in rows:
        if target in (*QUANTILES, "top_triangle") and not label["has_flight"]:
            continue
        values = label[target] if target == "launch_minutes" else [label[target]]
        x.extend([weather[mode]] * len(values))
        y.extend(values)
        w.extend([1 / len(values)] * len(values))
    return np.asarray(x, float), np.asarray(y), np.asarray(w)


def block(day):
    # Seven-day buffers before the next period prevent overlapping issue dates.
    if day < "2024-12-25":
        return 0
    if "2025-01-01" <= day < "2025-02-22":
        return 1
    if "2025-03-01" <= day < "2025-12-25":
        return 2
    if day >= "2026-01-01":
        return 3
    return None


def proxy_ranking(parts, mode):
    """Exploratory ranking only. XC scores are not triangle probabilities."""
    train, stop, _, test = [samples(p, mode, "xc60") for p in parts]
    scores = _fit(train, stop).predict(test[0], num_threads=1)
    truth = np.array([label["triangle100"] for label, _ in parts[-1]])
    cutoff = np.sort(scores)[-int(np.ceil(len(scores) / 10))]
    return dict(
        auc=float(roc_auc_score(truth, scores)),
        selected=int(sum(scores >= cutoff)),
        hits=int(truth[scores >= cutoff].sum()),
        events=int(truth.sum()),
    )


def validate(path, archive):
    labels = {r["date"]: r for r in iter_days(archive)}
    report = {}
    with ZipFile(path) as z:
        names = set(z.namelist())
        expected = {n for n, _, _ in targets()}
        if len(names) != len(z.namelist()) or names - expected:
            raise ValueError("Unexpected ZIP entries")
        report["missing"] = sorted(expected - names)
        for lead in OFFSETS:
            parts = [[] for _ in range(4)]
            for name, d, o in sorted(targets()):
                if o != lead or name not in names:
                    continue
                x = features(json.loads(z.read(name)), d, o)
                b = block(str(d))
                if b is not None:
                    parts[b].append((labels[str(d)], x))
            result = {"days": list(map(len, parts))}
            for mode in ("calendar", "vector", "member"):
                scores = {}
                for target in (*BINARY, *QUANTILES):
                    data = [samples(p, mode, target) for p in parts]
                    scores[target] = (_binary if target in BINARY else _quantiles)(
                        data, target
                    )
                scores["xc_ranking_for_triangles"] = proxy_ranking(parts, mode)
                result[mode] = scores
            report[str(lead)] = result
    return report


if __name__ == "__main__":
    print(json.dumps(validate(*sys.argv[1:]), allow_nan=False, indent=2))
