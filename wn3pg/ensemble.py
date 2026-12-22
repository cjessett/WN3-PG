"""Offline wind features from historical 64-member WeatherNext point files."""

import json
from pathlib import Path
import math

import numpy as np

from .hrrr import RIDGE


def components(
    native, lead, level, *, fields=("u_component_of_wind", "v_component_of_wind")
):
    """Interpolate component pairs for each member before taking its speed."""
    levels, steps = native["levels_hpa"], native["leads"]
    lo = lead // 6 * 6
    hi = lo + 6 if lead != lo else lo
    uv = []
    for component in fields:
        a = np.asarray(native["fields"][component], dtype=float)
        if a.shape != (len(steps), len(levels), 64):
            raise ValueError("Expected 64 members at each lead and pressure level")
        x = a[:, levels.index(level), :]
        v = x[steps.index(lo)] + (lead - lo) / 6 * (
            x[steps.index(hi)] - x[steps.index(lo)]
        )
        if not np.isfinite(v).all():
            raise ValueError("Incomplete member winds or profile")
        uv.append(v)
    u, v = uv
    return u, v


def speeds(native, lead, level):
    u, v = components(native, lead, level)
    return float(np.hypot(u.mean(), v.mean())), float(np.hypot(u, v).mean())


def wind_features(native, lead, level):
    u, v = components(native, lead, level)
    speed = np.hypot(u, v)
    vector = float(np.hypot(u.mean(), v.mean()))
    scalar = float(speed.mean())
    # Positive cross component points inland, consistent with the HRRR reader.
    cross = v * math.sin(RIDGE) - u * math.cos(RIDGE)
    return {
        "mean_vector_speed_mps": vector,
        "mean_member_speed_mps": scalar,
        "cancellation_mps": max(0.0, scalar - vector),
        "speed_weighted_direction_agreement": min(1.0, vector / scalar)
        if scalar
        else None,
        "speed_p10_mps": float(np.quantile(speed, 0.10)),
        "speed_p50_mps": float(np.quantile(speed, 0.50)),
        "speed_p90_mps": float(np.quantile(speed, 0.90)),
        "cross_ridge_std_mps": float(cross.std()),
    }


def training_rows(data):
    if data["format"] != "wn3pg-sb-v1":
        raise ValueError("Expected private historical WN3 point file")
    for row in data["rows"]:
        if row["hour"] not in (11, 12, 15):
            continue
        features = dict(row["features"])
        for level in (850, 700):
            values = wind_features(data["native_pressure"], row["lead_hours"], level)
            reference = features[f"wind_{level}_mps"]
            if reference is None:
                # Keep the existing terrain mask.
                values = dict.fromkeys(values)
            elif not math.isclose(
                values["mean_vector_speed_mps"], reference, rel_tol=1e-5, abs_tol=1e-4
            ):
                raise ValueError(f"Member reconstruction failed at {level} hPa")
            features.update(
                {
                    f"{level}_{k}": v
                    for k, v in values.items()
                    if k != "mean_vector_speed_mps"
                }
            )
        yield {
            **{
                k: data[k] for k in ("date", "offset_days", "init_utc", "available_utc")
            },
            **{k: row[k] for k in ("valid_utc", "hour", "lead_hours")},
            "features": features,
        }


def main():
    root = Path("data/wn3")
    files = sorted(root.glob("????-??-??-d*.json"))
    if not files:
        raise SystemExit("No cached historical forecasts in data/wn3")
    output = root.parent / "wind-features.jsonl"
    tmp = output.with_suffix(".tmp")
    count = 0
    with tmp.open("w") as stream:
        for path in files:
            for record in training_rows(json.loads(path.read_text())):
                stream.write(json.dumps(record, allow_nan=False) + "\n")
                count += 1
    tmp.replace(output)
    print(f"Exported {count} hourly rows from {len(files)} forecasts to {output}")


if __name__ == "__main__":
    main()
