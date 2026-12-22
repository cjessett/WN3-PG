"""Run the offline study, or check the coverage of a private WN3 export."""

import argparse
import json
from pathlib import Path

from .wn3 import iter_forecasts


def study(args):
    from .calibration import evaluate_calibration
    from .dataset import prepare
    from .evaluate import evaluate
    from .hrrr import iter_weather
    from .igc import iter_tracks
    from .labels import iter_days

    daily, personal, coverage = prepare(iter_weather(args.hrrr), iter_days(args.ridgecast),
                                        iter_tracks(args.tracks))
    return {"weather": "HRRR retrospective analysis", "coverage": coverage,
            "annual": evaluate(daily), "personal": evaluate_calibration(personal)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="command", required=True)
    baseline = actions.add_parser("evaluate", help="score M1–M6 using local archives")
    baseline.add_argument("--hrrr", required=True, type=Path)
    baseline.add_argument("--ridgecast", required=True, type=Path)
    baseline.add_argument("--tracks", type=Path, default=Path("igc.cjessett.santa_barbara.zip"))
    check = actions.add_parser("check-wn3", help="validate a private Ridgecast v1 file")
    check.add_argument("path", type=Path)
    args = parser.parse_args()
    if args.command == "evaluate":
        report = study(args)
    else:
        rows = list(iter_forecasts(args.path))
        report = dict(init_utc=rows[0]["init_utc"], mode=rows[0]["mode"],
                      dates=sorted({row["date"] for row in rows}), samples=len(rows),
                      with_profile=sum(row["profile"] is not None for row in rows),
                      retrieved_utc=None)
    print(json.dumps(report, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
