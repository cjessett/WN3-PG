"""Join daily targets to weather without requiring a public upload for IGC calibration."""

from collections import defaultdict
from datetime import date
from math import cos, hypot, radians, sin, tau
from statistics import median

from .hrrr import FEATURES

# Approximate centres of the three launch groups seen in the archive.
LAUNCHES = ((34.494, -119.703), (34.48, -119.68), (34.51, -119.77))


def near_launch(lat, lon):
    """Use a local tangent-plane approximation for a 5 km radius."""
    return any(111.2 * hypot(lat - y, (lon - x) * cos(radians(y))) <= 5
               for y, x in LAUNCHES)


def predictors(row):
    day = date.fromisoformat(row["date"])
    phase = tau * (day.timetuple().tm_yday - 1) / 365.2425
    return [row[k] for k in FEATURES] + [sin(phase), cos(phase), int(day.weekday() >= 5)]


def _index(rows):
    result = {}
    for row in rows:
        day = row["date"]
        if day in result:
            raise ValueError(f"Duplicate day {day}")
        result[day] = row
    return result


def prepare(weather, labels, tracks):
    met, outcomes = _index(weather), _index(labels)
    groups = defaultdict(list)
    track_count = 0
    for track in tracks:
        track_count += 1
        if near_launch(track["launch_lat"], track["launch_lon"]):
            groups[track["date"]].append(track)

    # Pre-2019 records are very sparse. Use identical complete cases for all
    # Stage 1 comparisons. Stage 2 checks individual proxy availability.
    eligible = sorted(d for d in met.keys() & outcomes.keys() if d >= "2019-01-01")
    daily = [{**outcomes[d], **met[d]} for d in eligible
             if all(met[d][k] is not None for k in FEATURES)]
    personal = []
    for d in sorted(groups.keys() & met.keys()):
        rows = groups[d]
        result = {**met[d], "max_alt_msl_m": max(t["max_alt_msl_m"] for t in rows)}
        for key in ("climb_p50_mps", "climb_p85_mps"):
            values = [t[key] for t in rows if t[key] is not None]
            result[key] = median(values) if values else None
        personal.append(result)
    audit = dict(weather_days=len(met), checked_days=len(outcomes),
                 uploads=sum(r["flight_count"] for r in outcomes.values()),
                 matched_since_2019=len(eligible), complete_days=len(daily),
                 complete_uploads=sum(r["flight_count"] for r in daily),
                 recorded_days=sum(r["has_flight"] for r in daily),
                 xc60_days=sum(r["xc60"] for r in daily),
                 triangle100_days=sum(r["triangle100"] for r in daily),
                 tracks=track_count, local_tracks=sum(map(len, groups.values())),
                 local_dates=len(groups), matched_track_dates=len(personal))
    return daily, personal, audit
