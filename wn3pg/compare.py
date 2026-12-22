"""Check a private WN3 sample against the matched 11 AM Pacific HRRR analysis."""

import argparse
import json
from datetime import datetime, timedelta
from pathlib import Path
from math import isclose, isfinite

from .harmonize import PRESSURE_FEATURES, pressure_features
from .hrrr import PACIFIC, iter_weather


def compare(data, reference):
    if data["format"] != "wn3pg-sb-v1" or data["date"] != reference["date"]:
        raise ValueError("Expected matching WN3 and HRRR dates")
    (row,) = [r for r in data["rows"] if r["hour"] == 11]
    valid = datetime.fromisoformat(row["valid_utc"])
    init = datetime.fromisoformat(data["init_utc"])
    local = valid.astimezone(PACIFIC)
    if (
        valid.utcoffset() != timedelta(0)
        or init.utcoffset() != timedelta(0)
        or local.date().isoformat() != data["date"]
        or local.hour != 11
        or valid != init + timedelta(hours=row["lead_hours"])
        or row["lead_hours"] <= 0
    ):
        raise ValueError("Unexpected forecast time")
    features = pressure_features(row["profile"])
    result = []
    for key in PRESSURE_FEATURES:
        value = features[key]
        target = reference["features"][key]
        if value is None or target is None:
            result.append((key, value, target, None))
            continue
        if not isfinite(target) or not isclose(
            value, row["features"][key], abs_tol=1e-5
        ):
            raise ValueError(f"Inconsistent feature {key}")
        result.append((key, value, target, value - target))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "file", type=Path, nargs="?", default=Path("data/wn3/2026-12-06-d0.json")
    )
    parser.add_argument(
        "--hrrr", type=Path, help="Local HRRR archive for additional dates"
    )
    args = parser.parse_args()
    data = json.loads(args.file.read_text())
    if args.hrrr:
        ref = next(
            (r for r in iter_weather(args.hrrr) if r["date"] == data["date"]), None
        )
        if ref is None:
            parser.error("No matching HRRR analysis")
        reference = dict(date=ref["date"], features=ref)
    else:
        reference = json.loads(
            (Path(__file__).parent / "reference/2026-12-06.json").read_text()
        )
    rows = compare(data, reference)
    print(data["date"], "11 AM Pacific | WeatherNext init", data["init_utc"])
    print(f"{'Feature':24} {'WN3':>9} {'HRRR':>9} {'WN3-HRRR':>10}")
    for name, *values in rows:
        print(
            f"{name:24}",
            " ".join(f"{v:9.3f}" if v is not None else "       NA" for v in values),
        )
    print(
        "HRRR is a retrospective analysis. This comparison cannot establish forecast skill."
    )


if __name__ == "__main__":
    main()
