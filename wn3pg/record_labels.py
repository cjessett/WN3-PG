"""Private SB archive benchmarks. Run python -m wn3pg.record_labels DATA_DIR."""
import argparse
import json
from collections import Counter, defaultdict
from datetime import datetime, time, timedelta
from decimal import Decimal
from pathlib import Path

from .labels import PACIFIC, SB_LAUNCHES, TRIANGLES, _parse, _snapshots

ROUTES = ("triangle", "free")
DAY = timedelta(days=1)


def snapshot(directory, as_of=None):
    """Only accept checks available by as_of. Rebuild from a pinned data commit."""
    if as_of is not None and as_of.utcoffset() is None:
        raise ValueError("Require timezone-aware issue time")
    checked, records = {}, {}
    audit = Counter()
    for day, stamp, flights in _snapshots(Path(directory)):
        if as_of is not None and stamp > as_of.timestamp() * 1000:
            continue
        checked[day] = max(stamp, checked.get(day, 0))
        for row in flights:
            key, flight = _parse(row, day)
            if key in records:
                audit["duplicates"] += 1
                if stamp < records[key][0]:
                    continue
            records[key] = stamp, row["launch"], flight
    maxima = defaultdict(dict)
    for _, launch, flight in records.values():
        if launch not in SB_LAUNCHES:
            audit["outside_sb"] += 1
            continue
        audit[flight.route] += 1
        if flight.route == "FREE_FLIGHT":
            audit["one_way_geometry_unverified"] += 1
        route = "triangle" if flight.route in TRIANGLES else "free"
        group = maxima[flight.local.date()]
        group[route] = max(flight.km, group.get(route, 0))
    # A checked empty day and a gap must remain distinguishable.
    daily = {}
    for day in sorted(checked):
        end = datetime.combine(day + DAY, time.min, PACIFIC)
        if min(checked[day], checked.get(day + DAY, 0)) >= end.timestamp() * 1000:
            daily[day] = maxima.get(day, {})
    audit["excluded_incomplete_flight_days"] = len(maxima.keys() - daily.keys())
    return daily, audit


def compare(km, best):
    known = km is not None and best is not None and best > 0
    return dict(km=km, prior_km=best,
                exceeds=km > best if known else None,
                near_or_above=Decimal(str(km)) >= Decimal("0.95") * Decimal(str(best))
                if known else None,
                **{f"km{t}": km >= t if km is not None else None
                   for t in (100, 120, 130, 140)})


def benchmark(outcomes, target, *, available, start):
    """Pass an issuance-time snapshot as available, never the final outcomes."""
    if start >= target:
        raise ValueError("History must start before target")
    prior = [v for d, v in available.items() if start <= d < target]
    return dict(date=str(target), covered=target in outcomes,
                baseline_complete=len(prior) == (target-start).days,
                missing_prior_days=(target-start).days-len(prior),
                **{r: compare(outcomes.get(target, {}).get(r),
                              max((v[r] for v in prior if r in v), default=None))
                   for r in ROUTES})


def issued_benchmark(outcomes, target, directory, issued, start):
    if issued is None or issued.utcoffset() is None or issued.astimezone(PACIFIC).date() > target:
        raise ValueError("Require an issue timestamp no later than the target day")
    available, _ = snapshot(directory, issued)
    return benchmark(outcomes, target, available=available, start=start)


def report(directory):
    """Retrospective only. Season starts Oct 1, archive best includes summer."""
    daily, audit = snapshot(directory)
    if not daily:
        raise ValueError("No complete dates")
    best, seasons = {}, {}
    start, end = min(daily), max(daily)
    for day, group in sorted(daily.items()):
        season = str(day.year + int(day.month >= 10))
        if day.month not in (6, 7, 8, 9):
            counts = seasons.setdefault(season, {r: Counter() for r in ROUTES})
            counts["covered"] = counts.get("covered", 0) + 1
            for r, km in group.items():
                result = compare(km, best.get(r, {}).get("km"))
                counts[r]["days"] += 1
                for k in ("exceeds", "near_or_above", "km100", "km120", "km130", "km140"):
                    counts[r][k] += int(bool(result[k]))
        for r, km in group.items():
            if r not in best or km > best[r]["km"]:
                best[r] = dict(date=str(day), km=km)
    return dict(mode="retrospective", start=str(start), end=str(end),
                gaps=(end-start).days+1-len(daily), audit=audit, best=best, seasons=seasons)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory")
    print(json.dumps(report(parser.parse_args().directory), indent=2))
