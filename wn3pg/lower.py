"""Bounded inventory and winter/spring lower-air smoke test, no full backfill."""
import json
import os
from datetime import UTC, date, datetime

import numpy as np

from . import cloud_cache
from .history import AIR, _open_store, plan, retry_read, select, stage, store


def inventory(ds):
    keys = ("temperature", "geopotential", "orograph", "terrain", "elevation",
            "pressure", "boundary", "mixing", "pbl", "inversion", "height",
            "humidity", "wind", "altitude")
    return {
        k: [v.attrs.get("units", ""), list(v.dims)]
        for k, v in ds.data_vars.items() if any(s in k.lower() for s in keys)
    }


def profile925(ds, day, offset, now):
    """One pressure cell matching the existing 850 hPa archive."""
    init, _, leads, steps = plan(day, offset, now)
    keys = AIR + ["specific_humidity"]
    data = select(ds, init, keys, steps, True, levels=[925])
    if not np.allclose([data.lat.item(), data.lon.item()], [34.5, 240.25],
                       rtol=0, atol=1e-4):
        raise ValueError("Unexpected SB pressure cell")
    return dict(
        format="wn3pg-lowair-v1", date=str(day), offset_days=offset,
        init_utc=init.strftime("%Y-%m-%dT%H:%M:%SZ"),
        grid=[34.5, -119.75], levels_hpa=[925], leads=steps,
        local_hour_leads=leads,
        fields={k: data[k].transpose("lead_time", "level", "sample").values.tolist()
                for k in keys},
    )


def sample(ds, day, now):
    init, _, leads, steps = plan(day, 0, now)
    low = select(ds, init, AIR, steps, True, levels=[925])
    high = select(ds, init, [AIR[0], AIR[3]], steps, True, levels=[850])
    if not np.allclose([low.lat.item(), low.lon.item()], [34.5, 240.25]):
        raise ValueError("Unexpected SB pressure cell")

    def values(data, key):
        return data[key].isel(level=0).transpose("lead_time", "sample").values.astype(float)

    dz = (values(high, AIR[0]) - values(low, AIR[0])) / 9.80665
    if np.any(dz <= 0):
        raise ValueError("Invalid pressure layer thickness")
    lapse = (values(low, AIR[3]) - values(high, AIR[3])) * 1000 / dz
    return dict(
        date=str(day), init=init.isoformat(), lead_hours=steps,
        local_hour_leads=leads, levels_hpa=[925],
        fields={k: values(low, k).tolist() for k in AIR},
        diagnostics={
            "height_925_m": (values(low, AIR[0]) / 9.80665).mean(1).tolist(),
            "wind_925_mps": np.hypot(values(low, AIR[1]), values(low, AIR[2])).mean(1).tolist(),
            "temperature_925_k": values(low, AIR[3]).mean(1).tolist(),
            "lapse_925_850_k_km": lapse.mean(1).tolist(),
            "warmer_aloft_fraction": (lapse < 0).mean(1).tolist(),
        },
    )


def run(bucket, batch):
    report = {}
    for upper, group in [(False, "res_0p1"), (True, "res_0p25"), (False, "res_0p25")]:
        key = ("ensemble_" if upper else "statistics_") + group
        try:
            ds = retry_read(lambda: _open_store(upper, group), key, stage)
        except Exception as exc:
            if upper or group == "res_0p1":
                raise
            report[key] = type(exc).__name__
            continue
        report[key] = inventory(ds)
        if "level" in ds.variables:
            report[key + "_levels"] = ds.variables["level"].values.tolist()
        ds.close()
    print("Inventory", json.dumps(report), flush=True)
    air = store(True)
    report["samples"] = []
    if {925, 850}.issubset(air.level.values.tolist()):
        for day in [date(2026, 12, 6), date(2026, 5, 15)]:
            row = sample(air, day, datetime.now(UTC))
            bucket.blob(f"wn3pg/lower-probe/{batch}/{day}.json").upload_from_string(
                json.dumps(row, allow_nan=False), if_generation_match=0)
            report["samples"].append([str(day), row["lead_hours"], row["diagnostics"]])
    else:
        report["reason"] = "Required levels unavailable in ensemble"
    return report


if __name__ == "__main__":
    if os.getenv("CLOUD_RUN_JOB") != "wn3pg-lower":
        raise SystemExit("Use cloud-pilot.sh lower")
    bucket = cloud_cache.bucket()
    batch = os.environ["BATCH_ID"]
    summary = json.dumps(run(bucket, batch), allow_nan=False)
    bucket.blob(f"wn3pg/reports/{batch}.json").upload_from_string(
        summary + "\n", if_generation_match=0)
