"""Compare local, east, west and combined features on the same dates per lead."""

from contextlib import ExitStack
import json
import sys
from zipfile import ZipFile
import numpy as np
from .backfill import targets, OFFSETS
from .corridor import GRID, WEST_GRID
from .exceptional import screen
from .labels import iter_days
from .wn3_validation import block, features


def matched(base, records, d, o, schemas):
    x = features(base, d, o)
    for side, r in records.items():
        grid, fmt = (
            (GRID, "wn3pg-corridor-v1")
            if side == "corridor"
            else (WEST_GRID, "wn3pg-west-v1")
        )
        if (
            r["grid"] != grid
            or r["format"] != fmt
            or any(r[k] != base[k] for k in ("date", "offset_days", "init_utc"))
        ):
            raise ValueError(f"Mismatched {side} {d} d{o}")
        f = r["features"]
        keys = schemas.setdefault(side, sorted(f))
        if sorted(f) != keys or not keys or not np.isfinite(list(f.values())).all():
            raise ValueError(f"Invalid {side} features")
        x[side] = x["vector"][:-3] + [f[k] for k in keys] + x["calendar"]
    if "west" in records:
        x["combined"] = x["corridor"][:-3] + x["west"][len(x["vector"]) - 3 :]
    return x


def evaluate(local, route, archive, west=None):
    labels = {r["date"]: r for r in iter_days(archive)}
    parts = {o: [[] for _ in range(4)] for o in OFFSETS}
    schemas = {}
    missing = []
    with ExitStack() as stack:
        sb = stack.enter_context(ZipFile(local))
        sides = {"corridor": stack.enter_context(ZipFile(route))}
        if west:
            sides["west"] = stack.enter_context(ZipFile(west))
        for z in (sb, *sides.values()):
            if len(z.namelist()) != len(set(z.namelist())) or set(z.namelist()) - set(
                sb.namelist()
            ):
                raise ValueError("Duplicate or unmatched forecast")
        for name, d, o in sorted(targets()):
            if name not in sb.NameToInfo:
                continue
            if any(name not in z.NameToInfo for z in sides.values()):
                missing.append(name)
                continue
            records = {side: json.loads(z.read(name)) for side, z in sides.items()}
            x = matched(json.loads(sb.read(name)), records, d, o, schemas)
            b = block(str(d))
            if b is not None:
                parts[o][b].append((labels[str(d)], x))
    report = {"missing": missing}
    for o, folds in parts.items():
        if any(not p for p in folds):
            raise ValueError("Incomplete chronological blocks")
        result = {"days": list(map(len, folds))}
        for mode in (
            ("vector", "corridor", "west", "combined")
            if west
            else ("vector", "corridor")
        ):
            result[mode] = screen(folds, mode)
            if west:
                for outcome in ("free100", "triangle100"):
                    result[mode][outcome + "_direct"] = screen(
                        folds, mode, outcome, outcome
                    )
                result[mode]["free100_proxy"] = screen(folds, mode, outcome="free100")
        report[str(o)] = result
    return report


if __name__ == "__main__":
    print(json.dumps(evaluate(*sys.argv[1:]), allow_nan=False, indent=2))
