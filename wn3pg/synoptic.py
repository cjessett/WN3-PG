"""500 hPa regional stencil around Santa Barbara and 3 degrees upstream."""

import numpy as np

from .history import AIR, plan, select
from .wn3 import _utc

PREFIX = "wn3pg/synoptic-v1/"
LAT = [33.0, 34.5, 36.0]
LON = [-124.25, -122.75, -121.25, -119.75, -118.25]


def diagnostics(z, u, v, t):
    """Inputs have axes latitude, longitude, member. Derivatives on a sphere."""
    radius = 6371000.0
    step = np.deg2rad(1.5)
    cos = np.cos(np.deg2rad(LAT))
    dx = 2 * step * radius * cos[1]
    dy = 2 * step * radius
    out = {}
    for name, j in (("sb", 3), ("offshore", 1)):
        dvdx = (v[1, j + 1] - v[1, j - 1]) / dx
        ducos = (u[2, j] * cos[2] - u[0, j] * cos[0]) / (dy * cos[1])
        adv = -3600 * (
            u[1, j] * (t[1, j + 1] - t[1, j - 1]) / dx
            + v[1, j] * (t[2, j] - t[0, j]) / dy
        )
        out["z500_" + name] = float(z[1, j].mean() / 9.80665)
        out["vorticity_per_s_" + name] = float((dvdx - ducos).mean())
        out["advection_k_h_" + name] = float(adv.mean())
        out["temperature_k_" + name] = float(t[1, j].mean())
    out["west_minus_sb_m"] = out["z500_offshore"] - out["z500_sb"]
    return out


def extract(air, day, offset, now, *, prospective=False, cycle=12):
    init, _, _, steps = plan(day, offset, now, prospective=prospective,cycle=cycle)
    ds = select(
        air,
        init,
        AIR,
        steps,
        True,
        longitudes=[x % 360 for x in LON],
        latitude=LAT,
        levels=[500],
    )
    if not np.allclose(ds.lat.values, LAT, atol=0.0001, rtol=0) or not np.allclose(
        ds.lon.values - 360, LON, atol=0.0001, rtol=0
    ):
        raise ValueError("Unexpected synoptic grid")
    start, end = [
        diagnostics(
            *(
                ds[k]
                .isel(lead_time=i, level=0)
                .transpose("lat", "lon", "sample")
                .values
                for k in AIR
            )
        )
        for i in (0, -1)
    ]
    f = {**start, **{"change_" + k: end[k] - v for k, v in start.items()}}
    return dict(
        format="wn3pg-synoptic-v1",
        date=str(day),
        offset_days=offset,
        init_utc=_utc(init),
        features=f,
        leads=[steps[0], steps[-1]],
        lat=LAT,
        lon=LON,
        source="Google DeepMind WeatherNext 3.0.0, historical forecasts, CC BY 4.0",
    )
