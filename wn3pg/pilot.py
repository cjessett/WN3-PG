"""Compare four fixed calendar days by lead, keeping Dec 6 separate."""

import argparse
from datetime import UTC, date, datetime, timedelta
import json
from math import hypot
from pathlib import Path
from statistics import mean

from .compare import compare
from . import cloud_cache
from .history import AIR, SURFACE, POINT, credentials, extract, plan, stage, store

CONTROL = ("2026-01-15", "2026-03-15", "2026-05-15", "2026-10-15")
CASE = "2026-12-06"
OFFSETS = (0, 1, 3, 7)


def errors(data, day, offset):
    expected, _, _, _ = plan(date.fromisoformat(day), offset, datetime.now(UTC))
    if (
        data["offset_days"] != offset
        or datetime.fromisoformat(data["init_utc"]) != expected
        or tuple(data["site"]) != POINT
    ):
        raise ValueError(f"Wrong run or point for {day} d{offset}")
    ref = json.loads((Path(__file__).parent / "reference" / f"{day}.json").read_text())
    delta = {k: v for k, _, _, v in compare(data, ref)}
    if None in delta.values():
        return None
    for p in (850, 700):
        delta[f"vector_{p}_mps"] = hypot(
            delta[f"along_{p}_mps"], delta[f"cross_{p}_mps"]
        )
    return delta


def summarize(rows, days=CONTROL, offsets=OFFSETS):
    matched = [
        day for day in days if all(rows.get((day, o)) is not None for o in offsets)
    ]
    if not matched:
        return {}
    return {
        offset: {
            k: {
                "mean": mean(rows[d, offset][k] for d in matched),
                "mae": mean(abs(rows[d, offset][k]) for d in matched),
            }
            for k in rows[matched[0], offset]
        }
        for offset in offsets
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--fetch", action="store_true", help="Use Requester Pays for missing entries"
    )
    args = parser.parse_args()
    root = Path("data/wn3")
    slots = {(d, o): root / f"{d}-d{o}.json" for d in (CASE, *CONTROL) for o in OFFSETS}
    cloud_cache.restore(slots, AIR + SURFACE)
    missing = sum(not path.exists() for path in slots.values())
    print(f"{len(slots) - missing} cached, {missing} uncached date/lead pairs")
    rows = {}
    for key, path in slots.items():
        if path.exists():
            rows[key] = errors(json.loads(path.read_text()), *key)
    if missing and args.fetch:
        root.mkdir(parents=True, exist_ok=True)
        with stage("Cloud Shell authorization", 45):
            credentials()
        surface = store(False)
        air = store(True)
        for (d, o), path in slots.items():
            if (d, o) in rows:
                continue
            print(f"Reading {d} d{o}", flush=True)
            now = datetime.now(UTC)
            result = extract(
                surface, air, date.fromisoformat(d), o, now, path.with_suffix(".fields")
            )
            result["retrieved_utc"] = datetime.now(UTC).isoformat()
            rows[d, o] = errors(result, d, o)
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(result, allow_nan=False, separators=(",", ":")))
            tmp.replace(path)
            cloud_cache.save(path)
            print(f"Saved {path.name}",flush=True)
    print("11 AM Pacific | WN3 minus HRRR analysis")
    print("Date        Day   850 speed  700 speed   lapse   shear")
    for d, o in slots:
        r = rows.get((d, o))
        if r is not None:
            print(
                f"{d}  +{o}   {r['wind_850_mps']:9.3f}  {r['wind_700_mps']:9.3f}  {r['lapse_850_700_c_km']:6.3f}  {r['shear_850_700_mps_km']:6.3f}"
            )
        else:
            print(d, f"+{o} unavailable")
    matched = sum(all(rows.get((d, o)) is not None for o in OFFSETS) for d in CONTROL)
    print(f"Matched calendar dates {matched}/{len(CONTROL)} excluding Dec 6")
    print("Day  700 bias   850 vector MAE  700 vector MAE  lapse MAE  shear MAE")
    for o, s in summarize(rows).items():
        print(
            f"+{o}   {s['wind_700_mps']['mean']:8.3f} {s['vector_850_mps']['mae']:15.3f} {s['vector_700_mps']['mae']:15.3f} {s['lapse_850_700_c_km']['mae']:10.3f} {s['shear_850_700_mps_km']['mae']:10.3f}"
        )


if __name__ == "__main__":
    main()
