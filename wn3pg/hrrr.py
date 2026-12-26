"""Santa Barbara daily features from cjessett/xc-forecaster's weather-data branch.

Use the hrrr/YYYY/MM.json.gz F00 analysis partitions. All hours are Pacific.
These retrospective weather covariates include afternoon analyses of
modeled conditions. They cannot measure morning or multi-day forecast skill.

* Peak terrain + boundary-layer depth (m MSL) and dry convective velocity
  scale (m/s) use 10–15 inclusive. These are mixing proxies. Neither one
  measures usable lift. Growth is the change in depth (m AGL) from 09 to 12.
* Solar exposure (MJ/m²) integrates downward shortwave from 08 to 15 by
  hourly trapezoids. Each summary requires all its own contributing samples.
* The 11 AM pressure column contains earth-relative east/north velocities.
  Along is positive toward bearing 103°, cross toward 13° (inland), per the
  approximate Santa Barbara ridge axis in xc-forecaster/config/points.json.
  Bulk 850–700 hPa lapse is positive for cooling with height (°C/km).
  Shear is the magnitude of the vector change per km, in (m/s)/km.

The archive lacks moisture, surface wind and station pressure. Missing,
masked or invalid measurements stay null. A date with no usable inputs is
preserved for auditing and should be filtered before fitting.
"""

import gzip
import json
import math
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

PACIFIC = ZoneInfo("America/Los_Angeles")
RIDGE = math.radians(103)
FEATURES = (
    "ceiling_m", "wstar_mps", "solar_mj_m2", "pbl_growth_m",
    "wind_850_mps", "along_850_mps", "cross_850_mps",
    "wind_700_mps", "along_700_mps", "cross_700_mps",
    "lapse_850_700_c_km", "shear_850_700_mps_km",
)
_UNITS = {
    "terrain": "m", "boundary_layer_depth": "m",
    "shortwave_radiation": "W/m2", "sensible_heat_flux": "W/m2",
    "geopotential_height": "m", "temperature": "degC",
    "wind_u": "m/s", "wind_v": "m/s",
}


def _samples(day, rows, source, point="santa_barbara"):
    """Index by local hour or pressure. Reject mixed sites, units and dates."""
    surface = source == "hrrr_sfc_anl"
    samples = {}
    for row in rows:
        name = row["variable"]
        t = datetime.fromisoformat(row["valid_utc"])
        if t.utcoffset() is None or t.minute or t.second or t.microsecond:
            raise ValueError(f"{day} expected offset-aware hourly samples")
        local = t.astimezone(PACIFIC)
        if (local.date() != day or row["point_id"] != point
                or row["source"] != source or row["unit"] != _UNITS[name]
                or (not surface and local.hour != 11)):
            raise ValueError(f"{day} mismatched HRRR sample for {name}")
        key = (local.hour if surface else row["level_value"], name)
        if key in samples:
            raise ValueError(f"{day} duplicate measurement {key}")
        value = row["value"]
        if row["quality"] != "ok" or value is None or not math.isfinite(value):
            value = None
        elif name == "boundary_layer_depth" and value < 0:
            value = None
        samples[key] = value
    return samples


def _dry_wstar(terrain, depth, flux):
    """Dry Deardorff scale with positive upward sensible heat only.

    w*³ ≈ g z_i H / (rho cp T). Substitute rho T = p/R_d using standard
    atmosphere pressure at model elevation. This neglects moisture buoyancy
    and day-to-day pressure variations. A nonpositive flux gives zero.
    """
    pressure_pa = 101325 * (1 - 2.25577e-5 * terrain) ** 5.25588
    return math.cbrt(9.80665 * depth * max(0, flux) * 287.05 / (1004 * pressure_pa))


def _surface(s, result):
    tops, speeds = [], []
    hours = range(10, 16)
    for h in hours:
        terrain = s.get((h, "terrain"))
        depth = s.get((h, "boundary_layer_depth"))
        flux = s.get((h, "sensible_heat_flux"))
        if terrain is not None and depth is not None:
            tops.append(terrain + depth)
            if flux is not None:
                speeds.append(_dry_wstar(terrain, depth, flux))
    if len(tops) == len(hours):
        result["ceiling_m"] = max(tops)
    if len(speeds) == len(hours):
        result["wstar_mps"] = max(speeds)

    start, end = (s.get((h, "boundary_layer_depth")) for h in (9, 12))
    if None not in (start, end):
        result["pbl_growth_m"] = end - start
    solar = [s.get((h, "shortwave_radiation")) for h in range(8, 16)]
    if None not in solar:
        result["solar_mj_m2"] = 0.0036 * (sum(solar) - (solar[0] + solar[-1]) / 2)


def _profile(p, terrain, result):
    if terrain is None:
        return
    heights, winds = {}, {}
    for level in (850, 700):
        z = p.get((level, "geopotential_height"))
        if z is None or z <= terrain:
            continue
        heights[level] = z
        u, v = p.get((level, "wind_u")), p.get((level, "wind_v"))
        if None not in (u, v):
            winds[level] = u, v
            result[f"wind_{level}_mps"] = math.hypot(u, v)
            result[f"along_{level}_mps"] = u * math.sin(RIDGE) + v * math.cos(RIDGE)
            result[f"cross_{level}_mps"] = v * math.sin(RIDGE) - u * math.cos(RIDGE)
    if len(heights) != 2 or heights[700] <= heights[850]:
        return
    dz_km = (heights[700] - heights[850]) / 1000
    lower, upper = (p.get((level, "temperature")) for level in (850, 700))
    if None not in (lower, upper):
        result["lapse_850_700_c_km"] = (lower - upper) / dz_km
    if len(winds) == 2:
        result["shear_850_700_mps_km"] = math.dist(winds[850], winds[700]) / dz_km


def iter_weather(directory):
    """Yield chronological daily records from a local hrrr/ directory."""
    paths = sorted(Path(directory).glob("[0-9][0-9][0-9][0-9]/[0-9][0-9].json.gz"))
    if not paths:
        raise FileNotFoundError(f"Expected {directory}/YYYY/MM.json.gz")
    for path in paths:
        with gzip.open(path, "rt", encoding="utf-8") as stream:
            month = json.load(stream)
        for iso_day, sites in sorted(month.items()):
            day = date.fromisoformat(iso_day)
            if path.parent.name != f"{day:%Y}" or path.name != f"{day:%m}.json.gz":
                raise ValueError(f"{iso_day} outside partition {path}")
            result = {"date": day.isoformat(), **dict.fromkeys(FEATURES)}
            site = sites.get("santa_barbara", {})
            s = _samples(day, site.get("surface", []), "hrrr_sfc_anl")
            p = _samples(day, site.get("profile", []), "hrrr_prs_anl")
            _surface(s, result)
            _profile(p, s.get((11, "terrain")), result)
            yield result
