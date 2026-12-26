"""Exploratory comparison of launch-local circling climbs and route-wide gains."""

import itertools
from io import TextIOWrapper
from math import atan2, cos, degrees, hypot, radians
from statistics import median, quantiles
from zipfile import ZipFile

from . import igc


def _airborne_turn(points):
    """Return absolute net heading change in degrees, or None for poor motion."""
    headings = []
    distance = 0
    start = points[0]
    for end in points[1:]:
        dt = end[0] - start[0]
        if dt < 3:
            continue
        dx, dy = end[1] - start[1], end[2] - start[2]
        step = hypot(dx, dy)
        if step > 35 * dt:
            return None
        distance += step
        if step >= 5:
            headings.append(degrees(atan2(dy, dx)))
        start = end
    if distance < 3 * (points[-1][0] - points[0][0]):
        return None
    return abs(sum((b - a + 180) % 360 - 180 for a, b in itertools.pairwise(headings)))


def _local(lines, track):
    y0, x0 = track["launch_lat"], track["launch_lon"]
    metres_x = 111195 * cos(radians(y0))
    points, rates, pressure, offsets = [], [], [], []
    peak = last = None
    moving = 0
    for line in lines:
        if not line.startswith("B"):
            continue
        fix = igc._fix(line)
        if fix is None:
            points.clear()
            continue
        t, lat, lon, gps = fix
        if last is not None:
            dt = (t - last) % 86400
            if not 0 < dt <= 43200:
                continue
            if points and (
                dt > igc._MAX_GAP_S
                or abs(gps - points[-1][3]) > igc._MAX_VERTICAL_MPS * dt
            ):
                points.clear()
        last = t
        baro = int(line[25:30])
        if baro and -500 <= baro <= 9000 and abs(baro - gps) <= 250:
            pressure.append(baro)
            offsets.append(baro - gps)
        x, y = (lon - x0) * metres_x, (lat - y0) * 111195
        if hypot(x, y) > 5000:
            points.clear()
            continue
        seconds = points[-1][0] + dt if points else 0
        points.append((seconds, x, y, gps))
        if seconds < igc._WINDOW_S:
            continue
        turn = _airborne_turn(points)
        if turn is not None:
            moving += 1
            height = max(p[3] for p in points)
            peak = height if peak is None else max(peak, height)
            rate = (gps - points[0][3]) / seconds
            if turn >= 270 and rate >= igc._MIN_CLIMB_MPS:
                rates.append(rate)
        points = [(0, x, y, gps)]

    p50, p85 = None, None
    if rates:
        p50 = median(rates)
        p85 = quantiles(rates, n=20, method="inclusive")[16] if len(rates) > 1 else p50
    return {
        "local_max_alt_msl_m": peak,
        "local_climb_p50_mps": p50,
        "local_climb_p85_mps": p85,
        "local_climb_window_count": len(rates),
        "local_moving_window_count": moving,
        "pressure_peak_m": max(pressure, default=None),
        "pressure_minus_gps_m": median(offsets) if offsets else None,
    }


def iter_thermal_tracks(path):
    """Augment D1 summaries without excluding logs lacking evidence of circling."""
    with ZipFile(path) as archive:
        for entry in archive.infolist():
            if not entry.filename.lower().endswith(".igc"):
                continue
            with (
                archive.open(entry) as member,
                TextIOWrapper(member, encoding="latin-1") as lines,
            ):
                track = igc._summarize(lines, entry.filename)
            if track is not None:
                with (
                    archive.open(entry) as member,
                    TextIOWrapper(member, encoding="latin-1") as lines,
                ):
                    yield {**track, **_local(lines, track)}


def audit(tracks):
    """Report paired track-level medians without exposing dates or locations."""
    rows = list(tracks)
    result = {
        "tracks": len(rows),
        "dates": len({r["date"] for r in rows}),
        "circling_windows": sum(r["local_climb_window_count"] for r in rows),
    }
    for key in ("max_alt_msl_m", "climb_p50_mps", "climb_p85_mps"):
        paired = [
            r for r in rows if r[key] is not None and r["local_" + key] is not None
        ]
        result[key] = {
            "tracks": len(paired),
            "dates": len({r["date"] for r in paired}),
            "route": median(r[key] for r in paired) if paired else None,
            "local": median(r["local_" + key] for r in paired) if paired else None,
        }
    offsets = [
        r["pressure_minus_gps_m"] for r in rows if r["pressure_minus_gps_m"] is not None
    ]
    result["pressure_tracks"] = len(offsets)
    result["pressure_minus_gps_m"] = median(offsets) if offsets else None
    return result
