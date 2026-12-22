"""Compare morning HRRR forecasts at launch and a fixed Santa Barbara point."""

import json
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, time, timedelta
from email.utils import parsedate_to_datetime
from pathlib import Path
from time import sleep
from urllib.request import urlopen
from zoneinfo import ZoneInfo

import blosc
import numpy as np
from pyproj import Proj

from .dataset import TRACK_RADIUS_KM, launch_distance_km
from .hrrr import _dry_wstar

PT = ZoneInfo("America/Los_Angeles")
GRID = Proj("+proj=lcc +lat_1=38.5 +lat_2=38.5 +lat_0=38.5 +lon_0=-97.5 +R=6371229")
FIELDS = ("HGT", "HPBL", "SHTFL")
ANCHOR = (226, 462)


def cell(lat, lon):
    x, y = GRID(lon, lat)
    return round((x + 2697520) / 3000), round((y + 1587306) / 3000)


def download(job):
    folder, run, field, cells = job
    key = run.strftime("%Y%m%d")
    path = folder / f"{key}-{field}.json"
    if path.exists():
        saved = json.loads(path.read_text())["points"]
        prior = {tuple(map(int, k.split(","))) for k in saved}
        if cells <= prior:
            return
        cells = cells | prior
    url = (
        f"https://hrrrzarr.s3.amazonaws.com/sfc/{key}/{key}_12z_fcst.zarr/"
        f"surface/{field}/surface/{field}/0.3.1"
    )
    for attempt in range(3):
        try:
            with urlopen(url, timeout=40) as response:
                stamp = parsedate_to_datetime(response.headers["Last-Modified"])
                payload = response.read()
            if not blosc.cbuffer_validate(payload):
                raise ValueError("Invalid Blosc data")
            size = blosc.get_cbuffer_sizes(payload)[0]
            dtype = {48 * 150 * 150 * 2: "<f2", 48 * 150 * 150 * 4: "<f4"}[size]
            data = np.frombuffer(blosc.decompress(payload), dtype).reshape(48, 150, 150)
            points = {}
            for x, y in cells:
                if x // 150 != 1 or y // 150 != 3:
                    raise ValueError("Point outside local HRRR chunk")
                col = data[:, y % 150, x % 150]
                points[f"{x},{y}"] = [
                    float(v) if np.isfinite(v) and v != -9999 else None for v in col
                ]
            tmp = path.with_suffix(".tmp")
            tmp.write_text(
                json.dumps({"modified": stamp.isoformat(), "points": points})
            )
            tmp.replace(path)
            return
        except (OSError, ValueError, KeyError) as exc:
            if attempt == 2:
                print(key, field, str(exc), flush=True, file=sys.stderr)
                return
            sleep(2**attempt)


def collect(tracks, folder, offset=0):
    folder.mkdir(parents=True, exist_ok=True)
    runs = {}
    for t in tracks:
        lat, lon = t["launch_lat"], t["launch_lon"]
        if launch_distance_km(lat, lon) > TRACK_RADIUS_KM:
            continue
        run = date.fromisoformat(t["date"]) - timedelta(days=offset)
        runs.setdefault(run, {ANCHOR}).add(cell(lat, lon))
    jobs = [(folder, d, f, c) for d, c in runs.items() for f in FIELDS]
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(download, jobs))


def proxies(folder, day, point, offset):
    """Use only forecast chunks modified by 08 Pacific on the issue day."""
    issue = day - timedelta(days=offset)
    cutoff = datetime.combine(issue, time(8), PT).astimezone(UTC)
    run = datetime.combine(issue, time(12), UTC)
    indices = [
        int(
            (datetime.combine(day, time(h), PT).astimezone(UTC) - run)
            / timedelta(hours=1)
        )
        - 1
        for h in range(10, 16)
    ]
    if min(indices) < 0 or max(indices) >= 48:
        return None
    fields = {}
    for field in FIELDS:
        path = folder / f"{issue:%Y%m%d}-{field}.json"
        if not path.exists():
            return None
        obj = json.loads(path.read_text())
        if not run <= datetime.fromisoformat(obj["modified"]) <= cutoff:
            return None
        col = obj["points"].get(f"{point[0]},{point[1]}")
        if col is None or any(col[i] is None for i in indices):
            return None
        fields[field] = [col[i] for i in indices]
    samples = list(zip(*(fields[f] for f in FIELDS)))
    if not all(
        -500 < z < 5000 and 0 <= depth < 12000 and abs(flux) < 2000
        for z, depth, flux in samples
    ):
        return None
    return max(z + d for z, d, _ in samples), max(_dry_wstar(*s) for s in samples)


def score(rows, target, point):
    """Expanding earlier-year folds, with one observation per local date."""
    from sklearn.isotonic import IsotonicRegression
    from sklearn.linear_model import Ridge
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    rows = [r for r in rows if r[target] is not None]
    y = np.array([r[target] for r in rows])
    x = np.array([r[point] for r in rows])
    years = np.array([r["year"] for r in rows])
    losses = []
    for year in sorted(set(years)):
        train, test = years < year, years == year
        if train.sum() < 10:
            continue
        if target.endswith("_m"):
            raw = x[:, 0]
            model = make_pipeline(StandardScaler(), Ridge(alpha=25))
            model.fit(x[train], y[train] - raw[train])
            pred = raw[test] + model.predict(x[test])
        else:
            raw = x[:, 1]
            model = IsotonicRegression(out_of_bounds="clip").fit(raw[train], y[train])
            pred = model.predict(raw[test])
        errors = np.column_stack(
            [raw[test], np.full(test.sum(), np.median(y[train])), pred]
        )
        losses.extend(abs(errors - y[test, None]))
    result = {"eligible_days": len(rows), "test_days": len(losses)}
    if losses:
        for name, v in zip(("raw", "median", "corrected"), np.mean(losses, axis=0)):
            result[name] = round(float(v), 5)
    return result


def compare(tracks, folder, offset):
    from collections import defaultdict
    from statistics import median

    groups = defaultdict(list)
    for t in tracks:
        if launch_distance_km(t["launch_lat"], t["launch_lon"]) <= TRACK_RADIUS_KM:
            groups[date.fromisoformat(t["date"])].append(t)
    rows = []
    different = 0
    targets = ("local_max_alt_msl_m", "local_climb_p50_mps", "local_climb_p85_mps")
    for day, flights in sorted(groups.items()):
        points = {cell(t["launch_lat"], t["launch_lon"]) for t in flights}
        local = [proxies(folder, day, p, offset) for p in sorted(points)]
        fixed = proxies(folder, day, ANCHOR, offset)
        if fixed is None or None in local:
            continue
        different += points != {ANCHOR}
        row = {"year": day.year, "fixed": fixed, "launch": np.mean(local, axis=0)}
        for k in targets:
            vals = [t[k] for t in flights if t[k] is not None]
            row[k] = (max(vals) if k.endswith("_m") else median(vals)) if vals else None
        rows.append(row)
    return {
        "total_days": len(groups),
        "paired_days": len(rows),
        "changed_cell_days": different,
        "metrics": {
            target: {p: score(rows, target, p) for p in ("fixed", "launch")}
            for target in targets
        },
    }


if __name__ == "__main__":
    import argparse

    from .thermal import iter_thermal_tracks

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--fetch", action="store_true", help="Fetch missing public forecast chunks"
    )
    parser.add_argument("--folder", type=Path, default=Path("data/runs"))
    args = parser.parse_args()
    tracks = list(iter_thermal_tracks("igc.cjessett.santa_barbara.zip"))
    if args.fetch:
        for offset in (0, 1):
            collect(tracks, args.folder, offset)
    print(json.dumps({d: compare(tracks, args.folder, d) for d in (0, 1)}, indent=2))
