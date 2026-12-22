"""Shared SB pressure features for HRRR and WeatherNext profiles."""

from .hrrr import FEATURES, _profile

PRESSURE_FEATURES = FEATURES[4:]


def pressure_features(column, terrain_m=953):
    """Use the same terrain mask and ridge geometry as the SB HRRR baseline."""
    samples = {}
    seen = set()
    for row in column or ():
        level = row["pressure_hpa"]
        if level not in (850, 700):
            continue
        if level in seen:
            raise ValueError("Repeated pressure level")
        seen.add(level)
        temp = row["temp_k"]
        samples[level, "geopotential_height"] = row["height_m"]
        samples[level, "wind_u"] = row["u_mps"]
        samples[level, "wind_v"] = row["v_mps"]
        samples[level, "temperature"] = temp - 273.15 if temp is not None else None
    result = dict.fromkeys(PRESSURE_FEATURES)
    _profile(samples, terrain_m, result)
    return result
