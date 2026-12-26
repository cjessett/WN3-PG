"""Review the private record screen against matching historical 12Z forecasts."""
import argparse
from contextlib import ExitStack
import json
from pathlib import Path
from zipfile import ZipFile

from .record_labels import snapshot
from .record_replay import predict
from .record_shadow import profile, screen, assess


def replay(lead, rows, base, low):
    for row in rows:
        day = str(row["day"])
        filename = f"{day}-d{lead}.json"
        main, lower = [json.loads(z.read(filename)) for z in (base, low)]
        if (main["date"] != day or main["offset_days"] != int(lead)
                or any(main[k] != lower[k] for k in ("date", "offset_days", "init_utc"))
                or lower["levels_hpa"] != [925]
                or main["native_pressure"]["levels_hpa"] != [850, 700]
                or lower["leads"] != main["native_pressure"]["leads"]):
            raise ValueError(filename)
        ground = {r["hour"]: r["surface"] for r in main["rows"]}
        leads = {r["hour"]: r["lead_hours"] for r in main["rows"]}
        estimates = profile(ground, main["native_pressure"], lower, leads)
        yield dict(target=day, offset=int(lead), init=main["init_utc"],
                   record_shadow=screen(row["public"], estimates))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("out", "data", "archives"):
        parser.add_argument(key, type=Path)
    args = parser.parse_args()
    daily, _ = snapshot(args.data)
    groups = json.loads((args.out/"rawday.json").read_text())
    outcomes = {str(d): {r+"120": int(km.get(r, 0) >= 120)
                         for r in ("triangle", "free")} for d, km in daily.items()}
    results = {}
    with ExitStack() as stack:
        files = {k: stack.enter_context(ZipFile(args.archives/(k+".zip")))
                 for k in ("corridor", "west", "wn3-training", "lowair")}
        for lead, group in groups.items():
            rows = predict(group, lead, daily, {k: files[k] for k in ("corridor", "west")})
            records = list(replay(lead, rows, files["wn3-training"], files["lowair"]))
            results.update(assess(records, outcomes))
            for r in records:
                if r["target"] == "2026-12-06" and lead == "0":
                    results["dec6"] = r["record_shadow"]
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
