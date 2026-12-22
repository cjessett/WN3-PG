"""Extract track-level training targets from a ZIP of Santa Barbara IGC logs.

Use the GPS altitude field as an MSL proxy. Pressure altitude can be zero or
referenced to standard pressure. GPS datum and recorder errors remain sources
of uncertainty. Peak height anywhere on a route describes the pilot's flight,
not necessarily the launch site's ceiling. The first valid fix approximates
launch. Keep all sites and group repeat flights by local date for validation.

Climbs are net pilot gains averaged over rolling 30 s windows (up to 34 s
with missing samples), with a 0.5 m/s noise floor. Overlapping windows weight
long climbs more heavily in these roughly 1 Hz logs. They can include ridge
lift, and do not measure air-mass vertical velocity or identify thermal cores.
"""

from collections import deque
from collections.abc import Iterable, Iterator
from datetime import UTC, datetime, timedelta
from io import TextIOWrapper
from pathlib import Path
import re
from statistics import quantiles
from warnings import warn
from zipfile import ZipFile
from zoneinfo import ZoneInfo

_LOCAL = ZoneInfo("America/Los_Angeles")
_DATE = re.compile(r"H[FO]DTE(?:DATE:)?([0-9]{6})(?:,|$)")
_FIX = re.compile(
    r"B([0-9]{6})([0-9]{7})([NS])([0-9]{8})([EW])A"
    r"(?:[0-9-][0-9]{4})([0-9-][0-9]{4})"
)
_WINDOW_S = 30
_MAX_GAP_S = 5
_MAX_VERTICAL_MPS = 15
_MIN_CLIMB_MPS = 0.5


def _coordinate(value: str, hemisphere: str) -> float:
    minutes = int(value[-5:])
    degrees = int(value[:-5]) + minutes / 60_000
    if minutes >= 60_000 or degrees > (90 if hemisphere in "NS" else 180):
        raise ValueError("Invalid coordinate")
    return -degrees if hemisphere in "SW" else degrees


def _fix(line: str) -> tuple[int, float, float, int] | None:
    match = _FIX.match(line)
    if not match:
        return None
    clock, lat, ns, lon, ew, gps = match.groups()
    hour, minute, second = int(clock[:2]), int(clock[2:4]), int(clock[4:])
    if hour >= 24 or minute >= 60 or second >= 60 or not -500 <= int(gps) <= 9000:
        return None
    try:
        latitude, longitude = _coordinate(lat, ns), _coordinate(lon, ew)
    except ValueError:
        return None
    if latitude == longitude == 0:
        return None
    return hour * 3600 + minute * 60 + second, latitude, longitude, int(gps)


def _summarize(lines: Iterable[str], name: str) -> dict | None:
    midnight = first = last = peak = site = gps_datum = None
    segment_peak = 0
    valid = invalid = breaks = windows = 0
    window = deque()
    rates = []
    for line in lines:
        if line.startswith("H") and first is None:
            if match := _DATE.match(line):
                try:
                    midnight = datetime.strptime(match[1], "%d%m%y").replace(tzinfo=UTC)
                except ValueError:
                    return None
            elif line[2:5] == "ALG":
                gps_datum = line.partition(":")[2].strip() or None
            elif line[2:5] == "SIT":
                site = line.partition(":")[2].strip() or None
            continue
        if not line.startswith("B"):
            continue
        fix = _fix(line)
        if fix is None:
            invalid += 1
            window.clear()
            continue
        t, lat, lon, alt = fix
        if last is not None:
            # Unwrap midnight without converting a repeated or late fix into a day.
            t += last // 86400 * 86400
            if t < last - 43200:
                t += 86400
            if t <= last or t - last > 43200:
                invalid += 1
                continue
        if first is None:
            first, launch_lat, launch_lon = t, lat, lon
        if window:
            dt = t - window[-1][0]
            if dt > _MAX_GAP_S or abs(alt - window[-1][1]) > _MAX_VERTICAL_MPS * dt:
                breaks += 1
                window.clear()
        segment_peak = max(segment_peak, alt) if window else alt
        last = t
        valid += 1
        window.append((t, alt))
        while len(window) > 1 and t - window[1][0] >= _WINDOW_S:
            window.popleft()
        elapsed = t - window[0][0]
        if elapsed < _WINDOW_S:
            continue
        # Only continuous stretches lasting at least 30 s can set a peak.
        peak = segment_peak if peak is None else max(peak, segment_peak)
        windows += 1
        rate = (alt - window[0][1]) / elapsed
        if rate >= _MIN_CLIMB_MPS:
            rates.append(rate)

    if midnight is None or peak is None or peak == 0:
        return None
    start = midnight + timedelta(seconds=first)
    if len(rates) >= 2:
        percentiles = quantiles(rates, n=100, method="inclusive")
        p50, p85 = percentiles[49], percentiles[84]
    else:
        p50 = p85 = rates[0] if rates else None
    return {
        "source_file": name,
        "date": start.astimezone(_LOCAL).date().isoformat(),
        "start_utc": start.isoformat(),
        "duration_s": last - first,
        "launch_lat": launch_lat,
        "launch_lon": launch_lon,
        "site_hint": site,
        "max_alt_msl_m": peak,
        "altitude_source": "igc_gps",
        "gps_datum_hint": gps_datum,
        "climb_p50_mps": p50,
        "climb_p85_mps": p85,
        "valid_fixes": valid,
        "invalid_fixes": invalid,
        "gap_or_jump_count": breaks,
        "window_count": windows,
        "climb_window_count": len(rates),
    }


def iter_tracks(path: str | Path) -> Iterator[dict]:
    """Read one log at a time in archive order. Warn on unusable IGC entries."""
    with ZipFile(path) as archive:
        for entry in archive.infolist():
            if not entry.filename.lower().endswith(".igc"):
                continue
            with archive.open(entry) as member, TextIOWrapper(member, encoding="latin-1") as lines:
                track = _summarize(lines, entry.filename)
            if track is None:
                warn(f"Skipping {entry.filename}: no dated, usable GPS track", stacklevel=2)
            else:
                yield track
