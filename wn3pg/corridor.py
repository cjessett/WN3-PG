"""Extract unique WN3 cells and reduce matched member trajectories."""

import numpy as np
from .history import POINT, AIR, SOLAR, plan, select
from .ensemble import components
from .hrrr import RIDGE

POINTS = dict(
    santa_barbara=POINT,
    montecito=(34.47899, -119.62544),
    carpinteria=(34.47202, -119.52255),
    rincon=(34.45861, -119.45139),
    casitas=(34.47131, -119.38795),
    ojai=(34.4966, -119.261),
)
SURFACE_KEYS = ("temperature_2m_mean", "wind_speed_10m_mean", SOLAR)
GRID = {
    "surface": [-119.7, -119.6, -119.5, -119.5, -119.4, -119.3],
    "air": [-119.75, -119.75, -119.5, -119.5, -119.5, -119.25],
}
PREFIX = "wn3pg/corridor-v1/"
WEST_PREFIX = "wn3pg/west-v1/"
# Explicit regional grid centres. Inland is a surface contrast only.
WEST_GRID = {
    "surface": [-119.7, -119.8, -119.9, -120.1, -120.2, -120.5],
    "air": [-119.75, -120.0, -120.25, -120.5],
    "inland": [34.6, -120.1],
}
DEW = "dewpoint_temperature_2m_mean"


def west_geometry(ds, kind):
    lons = WEST_GRID[kind][1:]
    chosen = ds.sel(lat=34.5, lon=np.array(lons) % 360, method="nearest")
    if not np.isclose(chosen.lat.item(), 34.5) or not np.allclose(
        chosen.lon.values - 360, lons, rtol=0, atol=0.0001
    ):
        raise ValueError("Unexpected western grid")
    if kind == "surface":
        lat, lon = WEST_GRID["inland"]
        cell = ds.sel(lat=lat, lon=lon % 360, method="nearest")
        if not np.allclose(
            [cell.lat.item(), cell.lon.item() - 360], [lat, lon], rtol=0, atol=0.0001
        ):
            raise ValueError("Unexpected valley grid")
    return chosen.lon.values.tolist()


def additional(ds, kind):
    cells = []
    for lat, lon in POINTS.values():
        cell = ds.sel(lat=lat, lon=lon % 360, method="nearest")
        cells.append((float(cell.lat.item()), float(cell.lon.item())))
    if not np.allclose(
        cells, [(34.5, 360 + x) for x in GRID[kind]], rtol=0, atol=0.0001
    ):
        raise ValueError(f"Unexpected {kind} corridor geometry {cells}")
    return list(dict.fromkeys(x for _, x in cells))[1:]


def summarize(surface, columns, leads, *, west=False):
    # Rows in each surface field are distinct cells, columns are 08–15 Pacific.
    t, v, sun = (np.asarray(surface[k], float) for k in SURFACE_KEYS)
    out = dict(
        min_warming=float(min(t[:, 3] - t[:, 0])),
        ojai_minus_sb_temp=float(t[-1, 3] - t[0, 3]),
        max_surface_growth=float(max(v[:, 7] - v[:, 3])),
        min_solar_sum=float(min(sun[:, 3:].sum(axis=1))),
    )
    if west:
        out["conception_minus_sb_temp"] = out.pop("ojai_minus_sb_temp")
    light = np.ones(64, dtype=bool)
    for hour in (11, 12, 15):
        lapse = []
        for column in columns:
            low, high = [
                np.stack(
                    components(
                        column, leads[hour], p, fields=("geopotential", "temperature")
                    )
                )
                for p in (850, 700)
            ]
            dz = (high[0] - low[0]) / 9.80665
            if np.any(dz <= 0):
                raise ValueError("Invalid layer thickness")
            lapse.append(1000 * (low[1] - high[1]) / dz)
        out[f"min_lapse_{hour}"] = float(np.min(np.mean(lapse, axis=1)))
        out[f"lapse_range_{hour}"] = float(np.ptp(np.mean(lapse, axis=1)))
        for level, limit in ((850, 5), (700, 8)):
            uv = np.array([components(c, leads[hour], level) for c in columns])
            u, v = uv[:, 0], uv[:, 1]
            speed = np.hypot(u, v)
            along = u * np.sin(RIDGE) + v * np.cos(RIDGE)
            if west:
                out[f"eastbound_p85_{level}_{hour}"] = float(
                    np.quantile((-along).max(axis=0), 0.85)
                )
                out[f"along_difference_{level}_{hour}"] = float(
                    (along[-1] - along[0]).mean()
                )
            light &= np.all(speed <= limit, axis=0)
            out[f"worst_speed_{level}_{hour}"] = float(speed.mean(axis=1).max())
            out[f"speed_range_{level}_{hour}"] = float(np.ptp(speed.mean(axis=1)))
            out[f"headwind_p85_{level}_{hour}"] = float(
                np.quantile(along.max(axis=0), 0.85)
            )
            out[f"member_spread_{level}_{hour}"] = float(speed.max(axis=0).std())
    out["joint_light_fraction"] = float(light.mean())
    for level in (850, 700):
        out[f"westbound_change_{level}"] = (
            out[f"headwind_p85_{level}_15"] - out[f"headwind_p85_{level}_11"]
        )
    if not np.isfinite(list(out.values())).all():
        raise ValueError("Nonfinite corridor")
    return out


def extract(surface, air, day, offset, now, sb, geometry, *, west=False):
    init, valid, leads, steps = plan(day, offset, now)
    if (
        sb["date"] != str(day)
        or sb["offset_days"] != offset
        or sb["init_utc"] != init.strftime("%Y-%m-%dT%H:%M:%SZ")
        or sb["native_pressure"]["leads"] != steps
        or [r["hour"] for r in sb["rows"]] != list(valid)
        or any(
            not np.allclose(sb["grid"][k], [34.5, lons[0]], rtol=0, atol=0.0001)
            for k, lons in GRID.items()
        )
    ):
        raise ValueError("Mismatched SB cache")
    ground = select(
        surface,
        init,
        list(SURFACE_KEYS) + ([DEW] if west else []),
        list(leads.values()),
        longitudes=geometry[0],
    )
    upper = select(air, init, AIR, steps, True, longitudes=geometry[1])
    fields = {
        k: np.vstack(
            [
                [r["surface"][k] for r in sb["rows"]],
                ground[k].transpose("lon", "lead_time").values,
            ]
        )
        for k in SURFACE_KEYS
    }
    columns = [sb["native_pressure"]]
    for i in range(upper.sizes["lon"]):
        columns.append(
            dict(
                levels_hpa=[850, 700],
                leads=steps,
                fields={
                    k: upper[k]
                    .isel(lon=i)
                    .transpose("lead_time", "level", "sample")
                    .values
                    for k in AIR
                },
            )
        )
    features = summarize(fields, columns, leads, west=west)
    if west:
        lat, lon = WEST_GRID["inland"]
        inland = select(
            surface,
            init,
            [SURFACE_KEYS[0], DEW],
            list(leads.values()),
            latitude=lat,
            longitudes=lon % 360,
        )
        coast = ground.isel(lon=WEST_GRID["surface"].index(lon) - 1)
        for hour in (8, 11, 15):
            for k in (SURFACE_KEYS[0], DEW):
                features[f"valley_minus_coast_{k}_{hour}"] = float(
                    (inland[k] - coast[k]).isel(lead_time=hour - 8).item()
                )
            features[f"sb_dew_minus_west_{hour}"] = float(
                sb["rows"][hour - 8]["surface"][DEW]
                - ground[DEW].isel(lon=-1, lead_time=hour - 8).item()
            )
    return dict(
        format="wn3pg-west-v1" if west else "wn3pg-corridor-v1",
        date=str(day),
        offset_days=offset,
        init_utc=sb["init_utc"],
        grid=WEST_GRID if west else GRID,
        features=features,
        source=sb["source"],
    )
