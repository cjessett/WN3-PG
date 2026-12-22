"""Evaluate matched corridor and local forecasts on identical dates by lead."""

import json
import sys
from zipfile import ZipFile
import numpy as np
from .backfill import targets, OFFSETS
from .corridor import GRID
from .exceptional import screen
from .labels import iter_days
from .wn3_validation import block, features


def evaluate(local, route, archive):
    labels = {r["date"]: r for r in iter_days(archive)}
    parts = {o: [[] for _ in range(4)] for o in OFFSETS}
    keys = None
    missing = []
    with ZipFile(local) as sb, ZipFile(route) as extra:
        for z in (sb, extra):
            if len(z.namelist()) != len(set(z.namelist())):
                raise ValueError("Duplicate forecast")
        if set(extra.namelist()) - set(sb.namelist()):
            raise ValueError("Unmatched corridor forecast")
        for name, d, o in sorted(targets()):
            if name not in sb.NameToInfo:
                continue
            if name not in extra.NameToInfo:
                missing.append(name)
                continue
            r = json.loads(extra.read(name))
            base = json.loads(sb.read(name))
            if (
                r["grid"] != GRID
                or r["format"] != "wn3pg-corridor-v1"
                or any(r[k] != base[k] for k in ("date", "offset_days", "init_utc"))
            ):
                raise ValueError(name)
            x = features(base, d, o)
            f = r["features"]
            if keys is None:
                keys = sorted(f)
            if sorted(f) != keys or not keys or not np.isfinite(list(f.values())).all():
                raise ValueError(name)
            x["corridor"] = x["vector"][:-3] + [f[k] for k in keys] + x["calendar"]
            b = block(str(d))
            if b is not None:
                parts[o][b].append((labels[str(d)], x))
    report = {"missing": missing}
    for o, folds in parts.items():
        if any(not p for p in folds):
            raise ValueError("Incomplete chronological blocks")
        report[str(o)] = {
            "days": list(map(len, folds)),
            **{mode: screen(folds, mode) for mode in ("vector", "corridor")},
        }
    return report


if __name__ == "__main__":
    print(json.dumps(evaluate(*sys.argv[1:]), allow_nan=False, indent=2))
