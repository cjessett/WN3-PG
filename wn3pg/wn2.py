"""Small historical WN2 analogue library, matched at 18 UTC by forecast lead."""

import json, os, time
from datetime import date, timedelta
from functools import lru_cache
from concurrent.futures import ThreadPoolExecutor
from urllib.error import HTTPError
import numpy as np
from numcodecs import get_codec
from . import cloud_cache
from .history import credentials, AIR
from .wn2_probe import ROOT, PERIODS
from .wn2_range import fetch, scalar

PREFIX = "wn3pg/wn2-v1/"
START = date(2022, 1, 1)
LEVELS = [850, 700]
DIMS = ["time", "sample", "prediction_timedelta", "level", "lat", "lon"]


def targets():
    for i in range(730):
        day = START + timedelta(days=i)
        if 6 <= day.month <= 9:
            continue
        for o in (0, 1, 3, 5, 7):
            init = day - timedelta(days=o)
            if init >= START:
                yield f"{day}-d{o}.json", day, o


def read(path, **kwargs):
    for attempt in range(3):
        try:
            return fetch(credentials()["token"], path, **kwargs)
        except OSError as e:
            if (
                attempt == 2
                or isinstance(e, HTTPError)
                and e.code not in (429, 500, 502, 503, 504)
            ):
                raise
            time.sleep(2**attempt)


@lru_cache(maxsize=2)
def store(year):
    if year not in (2022, 2023):
        raise ValueError(year)
    root = ROOT + PERIODS[year - 2022] + "/predictions.zarr/"
    meta = json.loads(read(root + ".zmetadata", small=True))["metadata"]
    if (
        meta["time/.zattrs"]["units"] != f"hours since {year}-01-01 00:00:00"
        or meta["prediction_timedelta/.zattrs"]["units"] != "hours"
    ):
        raise ValueError("Unexpected time units")
    axes = []
    for key in DIMS:
        a = meta[key + "/.zarray"]
        if a.get("filters") or a["chunks"] != a["shape"]:
            raise ValueError(key)
        buf = read(root + key + "/0", small=True)
        if a["compressor"]:
            buf = get_codec(a["compressor"]).decode(buf)
        axes.append(np.frombuffer(buf, dtype=a["dtype"]))
    for key in AIR:
        a = meta[key + "/.zarray"]
        if (
            meta[key + "/.zattrs"]["_ARRAY_DIMENSIONS"] != DIMS
            or a["shape"] != list(map(len, axes))
            or a["chunks"] != [1, 4, 1, 13, 721, 1440]
        ):
            raise ValueError(key)
    return root, meta, axes


def field(source, init, o, key):
    root, meta, axes = source
    a = meta[key + "/.zarray"]
    cache = {}
    out = []
    hour = (init - date(init.year, 1, 1)).days * 24 + 12
    for level in LEVELS:
        coords = [hour, 0, 6 + 24 * o, level, 34.5, 240.25]
        idx = [int(np.flatnonzero(axis == v).item()) for axis, v in zip(axes, coords)]
        parts, inside = np.divmod(idx, a["chunks"])
        path = root + key + "/" + ".".join(map(str, parts))

        def get(start, length):
            k = (path, start, length)
            if k not in cache:
                cache[k] = read(path, start=start, length=length)
            return cache[k]

        value, _ = scalar(get, a, int(np.ravel_multi_index(inside, a["chunks"])))
        if not np.isfinite(value) or value == a.get("fill_value"):
            raise ValueError(f"Invalid {key}")
        out.append(float(value))
    return out, sum(map(len, cache.values())), len(cache)


def run(bucket, limit):
    if limit not in (20, 3600):
        raise ValueError(limit)
    known = {b.name for b in bucket.list_blobs(prefix=PREFIX)}
    pending = [r for r in targets() if PREFIX + r[0] not in known]
    if limit == 3600 and len(pending) > 2394:
        raise RuntimeError("Run WN2 pilot first")
    # Include both stores and all five offsets in the pilot.
    if limit == 20:
        first = [r for r in pending if r[1].month in (1, 10) and r[1].day == 15]
        pending = first + [r for r in pending if r not in first]
    start = time.monotonic()
    saved = size = requests = 0
    with ThreadPoolExecutor(max_workers=4) as pool:
        for name, day, o in pending[:limit]:
            init = day - timedelta(days=o)
            source = store(init.year)
            jobs = {k: pool.submit(field, source, init, o, k) for k in AIR}
            fields = {}
            for k, job in jobs.items():
                fields[k], n, q = job.result()
                size += n
                requests += q
            record = dict(
                format="wn3pg-wn2-v1",
                date=str(day),
                offset_days=o,
                init_date=str(init),
                lead_hours=6 + 24 * o,
                member=0,
                levels=LEVELS,
                fields=fields,
            )
            bucket.blob(PREFIX + name).upload_from_string(
                json.dumps(record, allow_nan=False),
                content_type="application/json",
                if_generation_match=0,
            )
            saved += 1
            print(f"WN2 saved {name} {saved}/{min(limit, len(pending))}", flush=True)
    return dict(
        saved=saved,
        remaining=len(pending) - saved,
        range_bytes=size,
        range_requests=requests,
        elapsed_seconds=round(time.monotonic() - start, 1),
    )


if __name__ == "__main__":
    if os.environ.get("CLOUD_RUN_JOB") != "wn3pg-wn2":
        raise SystemExit("Use cloud-pilot.sh wn2")
    bucket = cloud_cache.bucket()
    summary = json.dumps(run(bucket, int(os.environ["BATCH_LIMIT"])))
    print("WN2", summary)
    bucket.blob("wn3pg/reports/" + os.environ["BATCH_ID"] + ".json").upload_from_string(
        summary + "\n", if_generation_match=0
    )
