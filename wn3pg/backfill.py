"""One manually started, bounded Santa Barbara archive batch."""

import json
import os
from datetime import UTC, date, datetime, timedelta
from time import monotonic

from . import cloud_cache
from .history import MissingWeather, UnavailableCycle, extract, store

PREFIX = "wn3pg/history-v1/"
LIMITS = (20, 200, 500, 3200)
OFFSETS = (0, 1, 3, 5, 7)


def targets():
    day = date(2026, 12, 19)
    while day >= date(2024, 1, 1):
        if day.month <= 5 or day.month >= 10:
            for offset in OFFSETS:
                yield f"{day}-d{offset}.json", day, offset
        day -= timedelta(days=1)


def run(bucket, limit=20):
    if limit not in LIMITS:
        raise ValueError(f"Expected a batch size in {LIMITS}")
    started = monotonic()
    known = {
        blob.name.removeprefix(prefix)
        for prefix in (cloud_cache.PREFIX, PREFIX)
        for blob in bucket.list_blobs(prefix=prefix, delimiter="/")
    }
    pending = [
        row
        for row in targets()
        if row[0] not in known and row[0] + ".missing" not in known
    ]
    if limit == 3200 and len(pending) > limit:
        raise RuntimeError("More than 3200 pending pairs. Verify the private cache first.")
    batch = pending[:limit]
    print(f"Backfill {len(batch)} selected from {len(pending)} pending", flush=True)
    saved = size = 0
    missing = []
    reasons = {}
    streak = 0
    if batch:
        surface, air = store(False), store(True)
    for index, (name, day, offset) in enumerate(batch):
        if index and index % 500 == 0:
            print(f"Backfill progress {index}/{len(batch)} saved={saved} gaps={len(missing)}", flush=True)
        print(f"Backfill reading {name}", flush=True)
        try:
            record = extract(surface, air, day, offset, datetime.now(UTC))
        except UnavailableCycle as error:
            streak = streak + 1 if isinstance(error, MissingWeather) else 0
            if streak >= 5:
                raise RuntimeError(f"Five consecutive invalid samples at {name}") from error
            reasons[name] = str(error)
            bucket.blob(PREFIX + name + ".missing").upload_from_string(
                str(error), if_generation_match=0
            )
            missing.append(name)
            print(f"Backfill unavailable {name} {error}", flush=True)
            continue
        streak = 0
        record["retrieved_utc"] = datetime.now(UTC).isoformat()
        data = json.dumps(record, allow_nan=False, separators=(",", ":")).encode()
        bucket.blob(PREFIX + name).upload_from_string(
            data, content_type="application/json", if_generation_match=0
        )
        saved += 1
        size += len(data)
        print(f"Backfill saved {name} after {monotonic() - started:.1f}s", flush=True)
    return {
        "attempted": len(batch),
        "saved": saved,
        "unavailable": missing,
        "unavailable_reasons": reasons,
        "remaining": len(pending) - len(batch),
        "output_bytes": size,
        "elapsed_seconds": round(monotonic() - started, 1),
    }


if __name__ == "__main__":
    if os.getenv("CLOUD_RUN_JOB") != "wn3pg-backfill":
        raise SystemExit("Use bash scripts/cloud-pilot.sh backfill")
    report = "wn3pg/reports/" + os.environ["BATCH_ID"] + ".json"
    bucket = cloud_cache.bucket()
    summary = json.dumps(run(bucket, int(os.environ.get("BATCH_LIMIT", "20"))))
    print("Backfill", summary)
    bucket.blob(report).upload_from_string(
        summary + "\n", content_type="application/json", if_generation_match=0
    )
