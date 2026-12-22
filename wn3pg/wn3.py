"""Read a local Ridgecast scripts/weathernext.py point export for Santa Barbara.

Each row is a forecast at 09, 12 or 15 Pacific. Do not fill a partial day
or infer retrieval time from the run or file timestamp. The v1 exporter
does not record actual availability. Historical runs are valid inputs here.

Surface values retain K, m/s and meteorological degrees from north (360
north, 0 unspecified). Radiation is already in W/m² for the preceding hour.
Profiles are ensemble means, possibly interpolated in time by Ridgecast.
Only a complete six-position column identifies pressure by position. Short
columns retain their heights with pressure unset. No terrain filter is
applied. Low-altitude and launch columns refer to different sample points.
"""

import json
import math
from datetime import UTC, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

PACIFIC = ZoneInfo("America/Los_Angeles")
PRESSURES = (1000, 925, 850, 700, 600, 500)


def _time(value):
    if not isinstance(value, str):
        raise ValueError("Expected WeatherNext timestamp")
    t = datetime.fromisoformat(value)
    if t.utcoffset() is None or t.minute or t.second or t.microsecond:
        raise ValueError("Expected offset-aware whole hour")
    t = t.astimezone(UTC)
    if t.minute:
        raise ValueError("Expected whole UTC hour")
    return t


def _utc(t):
    return t.isoformat().replace("+00:00", "Z")


def _number(value, lo, hi):
    if type(value) in (int, float) and lo <= value <= hi and math.isfinite(value):
        return value
    return None


def _column(rows):
    if rows is None or rows == []:
        return None
    if not isinstance(rows, list) or len(rows) > len(PRESSURES):
        raise ValueError("Invalid WeatherNext column")
    column = []
    for i, fields in enumerate(rows):
        if not isinstance(fields, list) or len(fields) != 4:
            raise ValueError("Expected height, u, v and temperature")
        z, u, v, t = fields
        column.append({
            "pressure_hpa": PRESSURES[i] if len(rows) == len(PRESSURES) else None,
            "height_m": _number(z, -500, 20000),
            "u_mps": _number(u, -200, 200), "v_mps": _number(v, -200, 200),
            "temp_k": _number(t, 150, 360),
        })
    return column


def _humidity(rows):
    if rows is None or rows == []:
        return None
    if not isinstance(rows, list):
        raise ValueError("Invalid humidity profile")
    values = {}
    for pair in rows:
        if not isinstance(pair, list) or len(pair) != 2 or pair[0] not in PRESSURES:
            raise ValueError("Expected pressure and specific humidity")
        pressure, q = pair
        key = str(int(pressure))
        if key in values:
            raise ValueError("Duplicate humidity level")
        values[key] = _number(q, 0, 1)
    return values


def iter_forecasts(path):
    """Yield one run in valid-time order, rejecting duplicate or invalid times.

    The nullable humidity mapping uses hPa strings as keys and kg/kg values.
    'hour' and 'date' describe the valid time in America/Los_Angeles.
    """
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if (not isinstance(data, dict) or data.get("format") != "ridgecast-wn3-v1"
            or data.get("mode") not in ("surface", "profiles")
            or not isinstance(data.get("sites"), dict)):
        raise ValueError("Expected Ridgecast WeatherNext 3 v1 export")
    init = _time(data.get("init"))
    items = data["sites"].get("sb")
    if init.hour % 6 or not isinstance(items, list) or not 1 <= len(items) <= 21:
        raise ValueError("Invalid initialization or Santa Barbara series")

    rows = {}
    for item in items:
        if not isinstance(item, dict):
            raise ValueError("Invalid forecast row")
        valid = _time(item.get("time"))
        local = valid.astimezone(PACIFIC)
        lead = (valid - init) // timedelta(hours=1)
        if valid in rows or local.hour not in (9, 12, 15) or not 1 <= lead <= 360:
            raise ValueError("Unexpected or duplicate WeatherNext valid time")
        extra = item if data["mode"] == "profiles" else {}
        rows[valid] = {
            "source": "weathernext3", "mode": data["mode"],
            "init_utc": _utc(init), "valid_utc": _utc(valid),
            "retrieved_utc": None, "lead_hours": lead,
            "date": local.date().isoformat(), "hour": local.hour,
            "wind_10m_mps": _number(item.get("speed"), 0, 150),
            "direction_deg": _number(item.get("direction"), 0, 360) or None,
            "temp_k": _number(item.get("temp"), 150, 360),
            "town_temp_k": _number(item.get("townTemp"), 150, 360),
            "dew_k": _number(extra.get("dew"), 150, 360),
            "solar_w_m2": _number(extra.get("solar"), 0, 1600),
            "direct_w_m2": _number(extra.get("direct"), 0, 1600),
            "profile": _column(extra.get("profile")),
            "low_profile": _column(extra.get("low")),
            "humidity": _humidity(extra.get("humidity")),
        }
    for valid in sorted(rows):
        yield rows[valid]
