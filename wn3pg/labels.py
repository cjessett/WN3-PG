"""Daily Santa Barbara outcomes from a local Ridgecast data branch checkout.

A zero means *no SB upload found*, never proof of unflyable weather. Participation
and archive coverage vary greatly over time. Even a check after midnight can
miss late uploads. Treat these rows as training labels only, never predictors.

Ridgecast keys can use UTC or local dates. Require both UTC buckets spanning
a Pacific day to have been checked after it ended. Ignore missing, unchecked
and still in-progress dates. Union overlapping checked snapshots by flight ID,
preferring corrections from the latest check (recent file wins ties).

Use reported points literally, including zero scores on long flights. The top
route is the highest scorer's XContest category, not necessarily the longest
flight's category. Use Ridgecast routeType. Out-and-returns belong with triangles.
The label is a scoring category, not an independent GPS check. Launch times reflect actual pilot behavior, not thermal onset.
"""

import json
import math
from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

PACIFIC = ZoneInfo("America/Los_Angeles")
SB_LAUNCHES = {"EJ Bowl", "Skyport", "VOR"}
CLAIM_FINAL_DAYS = 15

TRIANGLES = {"FREE_TRIANGLE", "FAI_TRIANGLE", "OUT_AND_RETURN", "OUT_RETURN"}


@dataclass(frozen=True)
class _Flight:
    local: datetime
    km: float
    points: float
    route: str


def _parse(row, day):
    instant = datetime.fromisoformat(row["at"])
    if instant.tzinfo is None or day not in (
        instant.astimezone(UTC).date(), instant.astimezone(PACIFIC).date()
    ):
        raise ValueError(f"Invalid UTC launch time in {day} bucket")
    for field in ("points", "km"):
        value = row[field]
        if type(value) not in (int, float) or not 0 <= value < math.inf:
            raise ValueError(f"Invalid {field} in {day} bucket")
    if not row["launch"] or row["routeType"] not in TRIANGLES | {"FREE_FLIGHT"}:
        raise ValueError(f"Missing launch or route in {day} bucket")

    # The same XContest detail URL can appear with and without a season prefix.
    path = urlsplit(row.get("link") or "").path.rstrip("/")
    if path:
        key = path.split("/flights/")[-1]
    elif row.get("pilot"):
        key = (row["pilot"], instant)
    else:
        raise ValueError(f"No flight identity in {day} bucket")
    flight = _Flight(instant.astimezone(PACIFIC), row["km"], row["points"], row["routeType"])
    return key, flight


def _snapshots(directory, *, include_final=False):
    paths = sorted(directory.glob("history-*.json"))
    recent = directory / "flights.json"
    if recent.is_file():
        paths.append(recent)
    if not paths:
        raise FileNotFoundError(f"No Ridgecast flight snapshots in {directory}")
    for path in paths:
        data = json.loads(path.read_text(encoding="utf-8"))
        days = data["days"] if path == recent else data
        for key, bucket in days.items():
            checked = bucket.get("checked")
            if type(checked) not in (int, float) or not 0 < checked < math.inf:
                continue
            if not isinstance(bucket.get("flights"), list):
                raise ValueError(f"Invalid flights list in {path.name} on {key}")
            snapshot = (date.fromisoformat(key), checked, bucket["flights"])
            if include_final:
                snapshot += (bucket.get("version") == 2 and bucket.get("claimFinalized") is True,)
            yield snapshot


def _quantile(values, q):
    """Linearly interpolate sorted observations, including singletons."""
    pos = (len(values) - 1) * q
    lo = math.floor(pos)
    return values[lo] + (pos - lo) * (values[math.ceil(pos)] - values[lo])


def _summarize(day, flights):
    minutes = sorted(f.local.hour * 60 + f.local.minute + f.local.second / 60 for f in flights)
    best = max(flights, key=lambda f: (f.points, f.km, f.route), default=None)
    return {
        "date": day.isoformat(),
        "flight_count": len(flights),
        "has_flight": int(bool(flights)),
        "xc60": int(any(f.points >= 60 for f in flights)),
        "triangle100": int(any(f.route in TRIANGLES and f.km >= 100 for f in flights)),
        "free100": int(any(f.route == "FREE_FLIGHT" and f.km >= 100 for f in flights)),
        "triangle_km": max((f.km for f in flights if f.route in TRIANGLES), default=None),
        "free_km": max((f.km for f in flights if f.route == "FREE_FLIGHT"), default=None),
        "triangle120": int(any(f.route in TRIANGLES and f.km >= 120 for f in flights)),
        "free120": int(any(f.route == "FREE_FLIGHT" and f.km >= 120 for f in flights)),
        "top_km": max((f.km for f in flights), default=None),
        "top_route": best.route if best else None,
        "top_triangle": int(best.route in TRIANGLES) if best else None,
        "launch_minutes": minutes,
        "launch_p10_min": _quantile(minutes, 0.10) if minutes else None,
        "launch_p50_min": _quantile(minutes, 0.50) if minutes else None,
    }


def claim_cutoff_ms(day):
    """Earliest conservative post-claim read, in epoch milliseconds."""
    return datetime.combine(day + timedelta(days=CLAIM_FINAL_DAYS), time.min, PACIFIC).timestamp() * 1000


def is_claim_final(label, day, now):
    """Never infer claim closure from a calendar date or ordinary checked flag."""
    day = date.fromisoformat(day)
    for key, d in (("claim_final_checked_ms", day),
                   ("claim_final_next_checked_ms", day + timedelta(days=1))):
        stamp = label.get(key)
        if (type(stamp) not in (int, float) or not math.isfinite(stamp)
                or not claim_cutoff_ms(d) <= stamp <= now.timestamp() * 1000):
            return False
    return True


def iter_days(directory):
    """Yield complete days in order. Time labels are fractional local minutes."""
    checked = {}
    records = {}
    latest = {}
    for day, stamp, rows, finalized in _snapshots(Path(directory), include_final=True):
        if day not in latest or stamp >= latest[day][0]:
            latest[day] = (stamp, rows, finalized)
        checked[day] = max(checked.get(day, 0), stamp)
        for row in rows:
            key, flight = _parse(row, day)
            if key not in records or stamp >= records[key][0]:
                records[key] = (stamp, row["launch"], flight)

    by_day = defaultdict(list)
    for _, launch, flight in records.values():
        if launch in SB_LAUNCHES:
            by_day[flight.local.date()].append(flight)
    for day in sorted(checked):
        tomorrow = day + timedelta(days=1)
        end_ms = datetime.combine(tomorrow, time.min, PACIFIC).timestamp() * 1000
        # The archive has historically mixed local and UTC buckets. Require
        # both authoritative post-window reads before using release labels.
        # Use only the latest full snapshots, so deleted/corrected flights
        # cannot be resurrected by stale duplicates from other snapshots.
        pair = [(d, latest.get(d)) for d in (day, tomorrow)]
        if all(s and s[2] and s[0] >= claim_cutoff_ms(d) for d, s in pair):
            final_records = {}
            for d, (stamp, rows, _) in sorted(pair, key=lambda item: item[1][0]):
                for row in rows:
                    key, flight = _parse(row, d)
                    final_records[key] = (row["launch"], flight)
            label = _summarize(day, [flight for launch, flight in final_records.values()
                                     if launch in SB_LAUNCHES and flight.local.date() == day])
            label["claim_final_checked_ms"] = latest[day][0]
            label["claim_final_next_checked_ms"] = latest[tomorrow][0]
            yield label
        elif min(checked[day], checked.get(tomorrow, 0)) >= end_ms:
            yield _summarize(day, by_day[day])
