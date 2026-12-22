"""Audit issued HRRR and RRFS 850 hPa temperature at local noon.

See docs/W3.md for how decision offsets, lead and archive timestamps differ.
"""

import argparse
import itertools
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, time, timedelta
from email.utils import parsedate_to_datetime
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

PACIFIC = ZoneInfo("America/Los_Angeles")


def _read(url, bounds=None):
    request = Request(url)
    limit = 1_000_000
    if bounds:
        start, end = bounds
        limit = end - start + 1
        if start < 0 or not 1 <= limit <= 10_000_000:
            raise ValueError("Invalid temperature byte range")
        request.add_header("Range", f"bytes={start}-{end}")
    with urlopen(request, timeout=25) as response:
        if bounds and (
            response.status != 206
            or not response.headers.get("Content-Range", "").startswith(
                f"bytes {start}-{end}/"
            )
        ):
            raise ValueError("Unexpected GRIB range response")
        stamp = response.headers.get("Last-Modified")
        payload = response.read(limit + 1)
        if len(payload) > limit or (bounds and len(payload) != limit):
            raise ValueError("Unexpected archive response size")
        return payload, parsedate_to_datetime(stamp) if stamp else None


def _bounds(index, init, lead):
    lines = index.decode("ascii").splitlines()
    marker = [f"d={init:%Y%m%d%H}", "TMP", "850 mb", f"{lead} hour fcst"]
    matches = [
        (int(line.split(":")[1]), int(after.split(":")[1]) - 1)
        for line, after in itertools.pairwise(lines)
        if line.split(":")[2:6] == marker
    ]
    if len(matches) != 1:
        raise ValueError("Missing or ambiguous 850 hPa forecast")
    return matches[0]


def _temperature(payload, init, valid):
    import eccodes as ec

    handle = ec.codes_new_from_message(payload)
    try:
        expected = {
            "shortName": "t",
            "typeOfLevel": "isobaricInhPa",
            "level": 850,
            "units": "K",
            "stepType": "instant",
            "dataDate": int(init.strftime("%Y%m%d")),
            "dataTime": init.hour * 100,
            "validityDate": int(valid.strftime("%Y%m%d")),
            "validityTime": valid.hour * 100,
        }
        for key, value in expected.items():
            if ec.codes_get(handle, key) != value:
                raise ValueError(f"Unexpected GRIB {key}")
        (point,) = ec.codes_grib_find_nearest(handle, 34.494033, -119.70265)
        if point["distance"] > 3 or not 150 <= point["value"] <= 360:
            raise ValueError("Invalid or distant temperature")
        return point["value"]
    finally:
        ec.codes_release(handle)


def sample(day, source, offset_hours, *, reader=_read, decode=_temperature):
    """Return a noon forecast or an explicit gap for one 08 Pacific decision."""
    if source not in ("hrrr", "rrfs") or offset_hours not in (0, 24, 48):
        raise ValueError("Unsupported source or day offset")
    issue = day - timedelta(days=offset_hours // 24)
    init = datetime.combine(issue, time(12), UTC)
    cutoff = datetime.combine(issue, time(8), PACIFIC).astimezone(UTC)
    valid = datetime.combine(day, time(12), PACIFIC).astimezone(UTC)
    lead = (valid - init) // timedelta(hours=1)
    if not init <= cutoff < valid:
        raise ValueError("Invalid forecast window")
    if source == "hrrr":
        url = (
            f"https://noaa-hrrr-bdp-pds.s3.amazonaws.com/hrrr.{issue:%Y%m%d}/conus/"
            f"hrrr.t12z.wrfprsf{lead:02d}.grib2"
        )
    else:
        url = (
            f"https://noaa-rrfs-ops-pds.s3.amazonaws.com/rrfs.{issue:%Y%m%d}/12/"
            f"rrfs.t12z.prslev.3km.f{lead:03d}.conus.grib2"
        )
    row = {
        "source": source,
        "date": day.isoformat(),
        "hour": 12,
        "offset_hours": offset_hours,
        "init_utc": init.isoformat(),
        "valid_utc": valid.isoformat(),
        "lead_hours": lead,
        "cutoff_utc": cutoff.isoformat(),
        "archive_modified_utc": None,
        "retrieved_utc": None,
        "temp_850_k": None,
        "url": url,
    }
    if source == "hrrr" and lead > 48:
        return dict(row, status="outside_horizon")
    try:
        index, index_time = reader(url + ".idx")
        if index_time is None or not init <= index_time <= cutoff:
            return dict(row, status="index_unavailable")
        payload, field_time = reader(url, _bounds(index, init, lead))
    except HTTPError as error:
        if error.code == 404:
            return dict(row, status="missing")
        raise
    if field_time is None or not init <= field_time <= cutoff:
        return dict(row, status="field_unavailable")
    return dict(
        row,
        status="ok",
        archive_modified_utc=max(index_time, field_time).isoformat(),
        retrieved_utc=datetime.now(UTC).isoformat(),
        temp_850_k=decode(payload, init, valid),
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("day", type=date.fromisoformat)
    args = cli.parse_args()
    pairs = [(name, offset) for offset in (0, 24, 48) for name in ("hrrr", "rrfs")]
    with ThreadPoolExecutor(max_workers=3) as pool:
        for row in pool.map(lambda pair: sample(args.day, *pair), pairs):
            print(json.dumps(row, allow_nan=False), flush=True)
