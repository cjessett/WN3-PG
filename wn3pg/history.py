"""Fetch compact Santa Barbara WN3 point samples inside the user's GCP session."""

import argparse
import json
import os
import subprocess
import sys
import threading
from contextlib import contextmanager
from time import monotonic
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path

import numpy as np

from . import cloud_cache
from .field_cache import load_field, retry_read
from .harmonize import pressure_features
from .hrrr import PACIFIC
from .wn3 import _utc

PROJECT = "wn3-forecast-518402"
POINT = (34.4944, -119.7125)
SOLAR = "surface_solar_radiation_downwards_1hr_mean"
SURFACE = [
    "temperature_2m_mean",
    "dewpoint_temperature_2m_mean",
    "wind_speed_10m_mean",
    "wind_direction_10m_mean",
    SOLAR,
]
AIR = ["geopotential", "u_component_of_wind", "v_component_of_wind", "temperature"]


@contextmanager
def stage(name, limit=180):
    """Bound each read even if a native library is waiting on I/O."""
    started = monotonic()
    done = threading.Event()
    print(f"Starting {name}", flush=True)

    def monitor():
        while not done.wait(15):
            elapsed = int(monotonic() - started)
            if elapsed >= limit:
                print(
                    f"Timeout after {elapsed}s during {name}. Completed fields and dates are cached.",
                    file=sys.stderr,
                    flush=True,
                )
                os._exit(124)
            print(f"Waiting on {name} ({elapsed}s)", flush=True)

    watcher = threading.Thread(target=monitor, daemon=True)
    watcher.start()
    try:
        yield
    finally:
        done.set()
        watcher.join()
    print(f"Finished {name} ({monotonic() - started:.1f}s)", flush=True)


_token_lock = threading.Lock()
_cached = None


def credentials():
    global _cached
    with _token_lock:
        if _cached is None or _cached["expires_at"] <= datetime.now(UTC) + timedelta(
            seconds=90
        ):
            _cached = _refresh()
        return _cached.copy()


def _refresh():
    if cloud_cache.enabled() or os.getenv("CLOUD_RUN_JOB") in ("wn3pg-backfill", "wn3pg-corridor", "wn3pg-west", "wn3pg-synoptic", "wn3pg-wn2", "wn3pg-members", "wn3pg-lower", "wn3pg-lowair", "wn3pg-daily", "wn3pg-gaps", "wn3pg-d2"):
        return cloud_cache.refresh_source()
    # The access token stays in memory. Never send it to stdout, files or logs.
    token = subprocess.check_output(
        ["gcloud", "auth", "print-access-token", "--quiet"],
        text=True,
        timeout=30,
        stdin=subprocess.DEVNULL,
    ).strip()
    if not token:
        raise RuntimeError("Cloud Shell authorization unavailable")
    return {"token": token, "expires_at": datetime.now(UTC) + timedelta(minutes=5)}


def _open_store(upper, group=None):
    import xarray as xr
    from obstore.store import GCSStore
    from zarr.storage import ObjectStore

    suffix = "ensembles" if upper else "statistics"
    billing = {"default_headers": {"x-goog-user-project": PROJECT}} if upper else {}
    bucket = GCSStore(
        f"weathernext_3_0_0_{suffix}",
        prefix="zarr/predictions.zarr",
        credential_provider=credentials,
        client_options={"timeout": "120s", "connect_timeout": "15s", **billing},
        retry_config={"max_retries": 1, "retry_timeout": timedelta(seconds=90)},
    )
    return xr.open_zarr(
        ObjectStore(bucket, read_only=True),
        group=group or ("res_0p25" if upper else "res_0p1"),
        consolidated=True,
        chunks=None,
        decode_timedelta=True,
        create_default_indexes=False,
    )


def store(upper, *, humidity=False):
    """Open metadata lazily and read only the indexes needed for this point."""
    kind = "ensemble" if upper else "surface"
    ds = retry_read(lambda: _open_store(upper), f"{kind} metadata", stage)
    fields = AIR + (["specific_humidity"] if humidity else []) if upper else SURFACE
    ds = ds[[*fields, "is_processed", "max_lead_hours"]]
    indexes = ["init_time", "lead_time", "lat", "lon"]
    if upper:
        indexes.append("level")
        if "sample" in ds.coords:
            indexes.append("sample")
    for name in indexes:
        # Loading a Variable avoids materializing sibling coordinates.
        variable = ds.variables[name]
        loaded = retry_read(variable.load, f"{kind} coordinate {name}", stage)
        ds = ds.assign_coords({name: loaded})
    return ds


def plan(day, offset, now, *, prospective=False, cycle=12):
    if not 0 <= offset <= 14:
        raise ValueError("Expected a day offset from 0 to 14")
    if cycle not in (0,6,12,18) or (not prospective and cycle!=12):
        raise ValueError("Invalid initialization")
    init = datetime.combine(day - timedelta(days=offset), time(cycle), UTC)
    valid = {
        h: datetime.combine(day, time(h), PACIFIC).astimezone(UTC) for h in range(8, 16)
    }
    if prospective:
        if not init <= now < valid[11] or init >= valid[8]:
            raise ValueError("Outside prospective issue window")
    elif valid[15] > now - timedelta(hours=1):
        raise ValueError(
            "Historical runs only. Target afternoon must be at least one hour old."
        )
    leads = {h: int((t - init) / timedelta(hours=1)) for h, t in valid.items()}
    steps = sorted(
        {s for h in (11, 12, 15) for s in (leads[h] // 6 * 6, (leads[h] + 5) // 6 * 6)}
    )
    return init, valid, leads, steps


class UnavailableCycle(ValueError):
    """The archive has no complete run at this initialization."""


class MissingWeather(UnavailableCycle):
    """A required grid value is nonfinite on two reads."""


def select(ds, init, fields, steps, upper=False, checkpoint=None, *, longitudes=None, latitude=POINT[0], levels=None):
    kind = "ensemble" if upper else "surface"
    stamp = np.datetime64(init.replace(tzinfo=None), "s")
    if stamp not in ds.indexes["init_time"]:
        raise UnavailableCycle(f"Missing {kind} initialization {init}")
    run = ds.sel(init_time=stamp)
    for flag in ("is_processed", "max_lead_hours"):
        retry_read(run.variables[flag].load, f"{kind} cycle {flag}", stage)
    if run.is_processed.item() != 1 or run.max_lead_hours.values != np.timedelta64(
        360, "h"
    ):
        raise UnavailableCycle("Requested run is unavailable or incomplete")
    cell = run.sel(lat=latitude, lon=POINT[1] % 360 if longitudes is None else longitudes, method="nearest")
    coords = {"lead_time": np.array(steps, dtype="timedelta64[h]")}
    if upper:
        coords["level"] = [850, 700] if levels is None else levels
        if cell.sizes.get("sample") != 64:
            raise ValueError("Expected 64 members")
    data = cell[fields].sel(**coords)
    for field in fields:
        values = load_field(data[field], f"{kind} field {field}", stage, checkpoint)
        if not np.isfinite(values).all():
            # load() materializes the selection. Reselect from the lazy source.
            values = load_field(cell[field].sel(**coords), f"reread {kind} {field}", stage)
            invalid = ~np.isfinite(values)
            if invalid.any():
                axis = data[field].get_axis_num("lead_time")
                indices = np.unique(np.nonzero(invalid)[axis])
                hours = [int(steps[i]) for i in indices]
                valid = [(init + timedelta(hours=h)).astimezone(PACIFIC).isoformat()
                         for h in hours]
                raise MissingWeather(
                    f"{kind} {field} init={init.isoformat()} lead_hours={hours} "
                    f"valid_pacific={valid} invalid={invalid.sum()}/{values.size}"
                )
        data[field] = (data[field].dims, values)
    return data


def extract(surface, air, day, offset, now, checkpoint=None):
    init, valid, leads, steps = plan(day, offset, now)
    ground = select(surface, init, SURFACE, list(leads.values()), checkpoint=checkpoint)
    upper = select(air, init, AIR, steps, True, checkpoint=checkpoint)
    mean = upper.mean("sample", skipna=False)
    rows = []
    for i, (hour, lead) in enumerate(leads.items()):
        row = dict(
            valid_utc=_utc(valid[hour]),
            hour=hour,
            lead_hours=lead,
            surface={k: float(ground[k].isel(lead_time=i).item()) for k in SURFACE},
        )
        if hour in (11, 12, 15):
            lo, rem = divmod(lead, 6)
            col = mean.sel(lead_time=np.timedelta64(lo * 6, "h"))
            if rem:
                b = mean.sel(lead_time=np.timedelta64(lo * 6 + 6, "h"))
                col = col + (b - col) * (rem / 6)
            profile = []
            for level in [850, 700]:
                z, u, v, t = (float(col[k].sel(level=level).item()) for k in AIR)
                profile.append(
                    dict(
                        pressure_hpa=level,
                        height_m=z / 9.80665,
                        u_mps=u,
                        v_mps=v,
                        temp_k=t,
                    )
                )
            row["profile"] = profile
            row["features"] = pressure_features(profile)
        rows.append(row)
    return dict(
        format="wn3pg-sb-v1",
        date=day.isoformat(),
        offset_days=offset,
        init_utc=_utc(init),
        available_utc=None,
        site=POINT,
        rows=rows,
        grid={
            k: [float(ds.lat.item()), float(ds.lon.item()) - 360]
            for k, ds in [("surface", ground), ("air", upper)]
        },
        native_pressure=dict(
            leads=steps,
            levels_hpa=[850, 700],
            fields={
                k: upper[k].transpose("lead_time", "level", "sample").values.tolist()
                for k in AIR
            },
        ),
        source="Google DeepMind WeatherNext 3.0.0, historical forecasts, CC BY 4.0",
    )


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("day", type=date.fromisoformat)
    cli.add_argument("--offset", type=int, default=0)
    cli.add_argument("--days", type=int, choices=range(1, 32), default=1)
    cli.add_argument("--fetch", action="store_true")
    args = cli.parse_args()
    now = datetime.now(UTC)
    root = Path("data/wn3")
    work = []
    for n in range(args.days):
        day = args.day + timedelta(days=n)
        init, _, _, steps = plan(day, args.offset, now)
        path = root / f"{day}-d{args.offset}.json"
        print(
            day,
            "init",
            _utc(init),
            "pressure leads",
            steps,
            "cached" if path.exists() else "pending",
        )
        if not path.exists():
            work.append((day, path))
    if not args.fetch or not work:
        return
    os.umask(0o077)
    root.mkdir(parents=True, exist_ok=True)
    with stage("Cloud Shell authorization", 45):
        credentials()
    surface = store(False)
    air = store(True)
    for day, path in work:
        result = extract(
            surface, air, day, args.offset, now, path.with_suffix(".fields")
        )
        result["retrieved_utc"] = _utc(datetime.now(UTC))
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(result, allow_nan=False, separators=(",", ":")))
        tmp.replace(path)
        count = sum(v is not None for v in result["rows"][3]["features"].values())
        print(
            "Saved",
            path,
            "8 surface hours, 64 members,",
            count,
            "usable 11 AM pressure features",
        )


if __name__ == "__main__":
    main()
