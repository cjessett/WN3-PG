"""Retry timed-out Zarr reads and preserve only the selected point values."""

import json
from pathlib import Path
from tempfile import NamedTemporaryFile
from time import sleep

import numpy as np
import zarr
from obstore.exceptions import GenericError

from . import cloud_cache


def is_timeout(exc):
    if isinstance(exc, BaseExceptionGroup):
        return all(is_timeout(item) for item in exc.exceptions)
    if isinstance(exc, TimeoutError):
        return True
    return isinstance(exc, GenericError) and any(
        word in str(exc).lower() for word in ("timeout", "timedout", "timed out")
    )


def retry_read(operation, label, stage):
    # Zarr can wrap a single GCS body timeout in multiple async task groups.
    for attempt, concurrency in enumerate((4, 2, 1), 1):
        try:
            with stage(f"{label} (attempt {attempt}/3)", limit=300):
                with zarr.config.set({"async.concurrency": concurrency}):
                    return operation()
        except Exception as exc:
            if not is_timeout(exc):
                raise
            if attempt == 3:
                raise TimeoutError(
                    f"{label} timed out three times. Rerun to resume from saved fields."
                ) from None
            delay = 5 * attempt
            print(
                f"Transfer timed out. Retrying only {label} in {delay}s with fewer concurrent reads.",
                flush=True,
            )
            sleep(delay)


def read_field(array, label, stage):
    return retry_read(lambda: array.load().values, label, stage)


def load_field(array, label, stage, directory=None):
    if directory is None:
        return read_field(array, label, stage)
    directory = Path(directory)
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = directory / f"{array.name}.npz"
    signature = json.dumps(
        {
            "version": 1,
            "dims": array.dims,
            "dtype": str(array.dtype),
            "lat": float(array.lat.item()),
            "lon": float(array.lon.item()),
            "init": str(array.init_time.values),
            "coords": {k: array[k].values.astype(str).tolist() for k in array.dims},
        },
        sort_keys=True,
    )
    if path.exists():
        with np.load(path, allow_pickle=False) as saved:
            values = saved["values"]
            if (
                saved["signature"].item() == signature
                and values.shape == array.shape
                and values.dtype == array.dtype
                and np.isfinite(values).all()
            ):
                print(f"Reusing {label}", flush=True)
                return values
    values = read_field(array, label, stage)
    if not np.isfinite(values).all():
        raise ValueError(f"Missing values in {label}")
    with NamedTemporaryFile(dir=directory, delete=False) as stream:
        np.savez(stream, signature=signature, values=values)
    Path(stream.name).replace(path)
    cloud_cache.save(path)
    return values
