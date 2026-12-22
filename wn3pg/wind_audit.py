"""Offline decomposition of the speed difference in the 20 cached pilot files."""

import json
from pathlib import Path

import numpy as np

from .pilot import CASE, CONTROL, OFFSETS, errors


def speeds(native, lead, level):
    """Interpolate component pairs for each member before taking its speed."""
    levels, steps = native["levels_hpa"], native["leads"]
    lo = lead // 6 * 6
    hi = lo + 6 if lead != lo else lo
    uv = []
    for component in ("u_component_of_wind", "v_component_of_wind"):
        a = np.asarray(native["fields"][component], dtype=float)
        if a.shape != (len(steps), len(levels), 64):
            raise ValueError("Expected 64 members at each lead and pressure level")
        x = a[:, levels.index(level), :]
        v = x[steps.index(lo)] + (lead - lo) / 6 * (
            x[steps.index(hi)] - x[steps.index(lo)]
        )
        if not np.isfinite(v).all():
            raise ValueError("Incomplete member winds")
        uv.append(v)
    u, v = uv
    return float(np.hypot(u.mean(), v.mean())), float(np.hypot(u, v).mean())


def audit(data, day, offset):
    delta = errors(data, day, offset)
    if delta is None:
        raise ValueError(f"Missing pressure features for {day} +{offset}")
    (row,) = [r for r in data["rows"] if r["hour"] == 11]
    result = {}
    for level in (850, 700):
        key = f"wind_{level}_mps"
        vector, scalar = speeds(data["native_pressure"], row["lead_hours"], level)
        if not np.isclose(vector, row["features"][key], rtol=1e-5, atol=1e-4):
            raise ValueError(
                f"Member reconstruction failed for {day} +{offset} at {level}"
            )
        gap = scalar - vector
        result[level] = (delta[key], gap, delta[key] + gap)
    return result


def main():
    root = Path("data/wn3")
    samples = {}
    for d in (*CONTROL, CASE):
        for o in OFFSETS:
            path = root / f"{d}-d{o}.json"
            if not path.is_file():
                raise SystemExit(
                    f"Missing {path}. Run from the checkout containing the completed pilot."
                )
            samples[d, o] = audit(json.loads(path.read_text()), d, o)
    print("Speed differences vs HRRR at 11 AM Pacific (m/s)")
    print(
        "Group      hPa day  vector_bias  cancellation  member_bias  vector_MAE  member_MAE"
    )
    for group, days in (("calendar", CONTROL), ("Dec-06", [CASE])):
        for level in (850, 700):
            for o in OFFSETS:
                pairs = np.array([samples[d, o][level] for d in days])
                v, gap, m = pairs.mean(axis=0)
                va, _, ma = np.abs(pairs).mean(axis=0)
                print(
                    f"{group:9} {level}  +{o}  {v:11.3f}  {gap:12.3f}  {m:11.3f}  {va:10.3f}  {ma:10.3f}"
                )


if __name__ == "__main__":
    main()
