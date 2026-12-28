"""One manually started, bounded Santa Barbara archive batch."""

import json
import os
from datetime import UTC, date, datetime, timedelta
from time import monotonic

from . import cloud_cache, corridor, synoptic
from .history import MissingWeather, UnavailableCycle, extract, store

PREFIX = "wn3pg/history-v1/"
LIMITS = (20, 200, 500, 3200)
OFFSETS = (0, 1, 3, 5, 7)


def member_winds(air, day, offset, now):
    """Keep native u,v aligned across all sites, leads and levels in one read."""
    import numpy as np
    from .history import AIR, plan, select

    init, _, leads, steps = plan(day, offset, now)
    lon = sorted(set(corridor.GRID["air"] + corridor.WEST_GRID["air"]))
    data = select(air, init, AIR[1:3], steps, True,
                  longitudes=[x % 360 for x in lon], latitude=34.5, levels=[850])
    if not np.allclose(data.lon.values - 360, lon, rtol=0, atol=1e-4) or not np.isclose(
        data.lat.item(), 34.5
    ):
        raise ValueError("Unexpected route grid")
    return dict(
        format="wn3pg-members-v2", date=str(day), offset_days=offset,
        init_utc=init.strftime("%Y-%m-%dT%H:%M:%SZ"), lon=lon, lat=34.5,
        levels_hpa=[850], leads=steps, local_hour_leads=leads,
        dimensions=["lon", "lead_time", "level", "sample"],
        fields={k: data[k].transpose("lon", "lead_time", "level", "sample")
                .values.astype(float).round(3).tolist() for k in AIR[1:3]},
    )


def targets():
    day = date(2026, 12, 19)
    while day >= date(2024, 1, 1):
        if day.month <= 5 or day.month >= 10:
            for offset in OFFSETS:
                yield f"{day}-d{offset}.json", day, offset
        day -= timedelta(days=1)


def gap_targets():
    for _, day, o in targets():
        if o==0:
            for lead in (2,4,6):
                if day-timedelta(days=lead)>=date(2024,1,1):
                    yield f"{day}-d{lead}.json",day,lead


def run(bucket, limit=20, *, route=False, west=False, upper_only=False, members=False, lowair=False, gaps=False, d2_only=False):
    if d2_only and not gaps:
        raise ValueError("D+2 requires gap mode")
    route = route or gaps
    upper_only = upper_only or members or lowair
    route = route or west or upper_only
    if limit not in ((20, 3600) if route else LIMITS):
        raise ValueError(f"Expected a batch size in {LIMITS}")
    started = monotonic()
    originals = {
        blob.name.removeprefix(prefix): blob
        for prefix in (cloud_cache.PREFIX, PREFIX)
        for blob in bucket.list_blobs(prefix=prefix, delimiter="/")
    }
    output = PREFIX
    known = set(originals)
    if route:
        output = (
            synoptic.PREFIX
            if upper_only
            else (corridor.WEST_PREFIX if west else corridor.PREFIX)
        )
        if members:
            output = "wn3pg/members-v2/"
        if lowair:
            output = "wn3pg/lowair-v1/"
        if gaps:
            output = "wn3pg/gaps-v1/"
        known = {
            blob.name.removeprefix(output)
            for blob in bucket.list_blobs(prefix=output, delimiter="/")
        }
        if sum(name in originals for name, _, _ in targets()) != 3573:
            raise RuntimeError("Expected the verified 3573 SB samples")
        if not gaps and limit == 3600 and not any(name in known for name, _, _ in targets()):
            raise RuntimeError("Complete a corridor or synoptic pilot before finish")
    pending = [
        row
        for row in targets()
        if (not route or row[0] in originals)
        and row[0] not in known
        and row[0] + ".missing" not in known
    ]
    if gaps:
        pending = [r for r in gap_targets() if (not d2_only or r[2]==2)
                   and r[0] not in known and r[0]+".missing" not in known]
        if d2_only and limit==3600 and sum(n in known for n,_,o in gap_targets() if o==2)<7:
            raise RuntimeError("Expected seven D+2 pilot records")
        if not d2_only and limit == 3600 and sum(n in known for n,_,_ in gap_targets())<20:
            raise RuntimeError("Run a successful gaps pilot first")
    if limit == 3200 and len(pending) > limit:
        raise RuntimeError(
            "More than 3200 pending pairs. Verify the private cache first."
        )
    if members and limit == 3600 and len(pending) > 3553:
        raise RuntimeError("Complete the 20-pair members pilot first")
    if lowair:
        if limit == 3600 and sum(name in known for name, _, _ in targets()) < 20:
            raise RuntimeError("Complete the 20-pair lowair pilot first")
        pilot = {"2026-12-06", "2026-05-15", "2025-10-15", "2024-01-15"}
        pending.sort(key=lambda r: str(r[1]) not in pilot)
    batch = pending[:limit]
    print(f"Backfill {len(batch)} selected from {len(pending)} pending", flush=True)
    saved = size = 0
    missing = []
    reasons = {}
    streak = 0
    if batch:
        surface, air = None if upper_only else store(False), store(True, humidity=True) if lowair or gaps else store(True)
        if route and not upper_only and not gaps:
            locate = corridor.west_geometry if west else corridor.additional
            geometry = (
                locate(surface, "surface"),
                locate(air, "air"),
            )
            print("Unique extra longitudes", geometry, flush=True)
    for index, (name, day, offset) in enumerate(batch):
        if index and index % 500 == 0:
            print(
                f"Backfill progress {index}/{len(batch)} saved={saved} gaps={len(missing)}",
                flush=True,
            )
        print(f"Backfill reading {name}", flush=True)
        try:
            if gaps:
                from .daily import historical_inputs
                record = historical_inputs(surface,air,day,offset,datetime.now(UTC))
            elif lowair:
                from .lower import profile925
                record = profile925(air, day, offset, datetime.now(UTC))
            elif members:
                record = member_winds(air, day, offset, datetime.now(UTC))
            elif upper_only:
                record = synoptic.extract(air, day, offset, datetime.now(UTC))
            elif route:
                sb = json.loads(originals[name].download_as_bytes())
                record = corridor.extract(
                    surface,
                    air,
                    day,
                    offset,
                    datetime.now(UTC),
                    sb,
                    geometry,
                    west=west,
                )
            else:
                record = extract(surface, air, day, offset, datetime.now(UTC))
        except UnavailableCycle as error:
            streak = streak + 1 if isinstance(error, MissingWeather) else 0
            if streak >= 5:
                raise RuntimeError(
                    f"Five consecutive invalid samples at {name}"
                ) from error
            reasons[name] = str(error)
            bucket.blob(output + name + ".missing").upload_from_string(
                str(error), if_generation_match=0
            )
            missing.append(name)
            print(f"Backfill unavailable {name} {error}", flush=True)
            continue
        streak = 0
        record["retrieved_utc"] = datetime.now(UTC).isoformat()
        data = json.dumps(record, allow_nan=False, separators=(",", ":")).encode()
        bucket.blob(output + name).upload_from_string(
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
    job = os.getenv("CLOUD_RUN_JOB")
    if job not in ("wn3pg-backfill", "wn3pg-corridor", "wn3pg-west", "wn3pg-synoptic", "wn3pg-members", "wn3pg-lowair","wn3pg-gaps"):
        raise SystemExit("Use bash scripts/cloud-pilot.sh backfill")
    report = "wn3pg/reports/" + os.environ["BATCH_ID"] + ".json"
    bucket = cloud_cache.bucket()
    summary = json.dumps(
        run(
            bucket,
            int(os.environ.get("BATCH_LIMIT", "20")),
            gaps=job == "wn3pg-gaps",
            route=job == "wn3pg-corridor",
            west=job == "wn3pg-west",
            lowair=job == "wn3pg-lowair",
            members=job == "wn3pg-members",
            upper_only=job == "wn3pg-synoptic",
        )
    )
    if job=="wn3pg-gaps" and os.environ.get("BATCH_LIMIT")=="3600" and not json.loads(summary)["remaining"]:
        from .operations import train
        summary=json.dumps(dict(json.loads(summary),evaluation=train(bucket)))
    print("Backfill", summary)
    bucket.blob(report).upload_from_string(
        summary + "\n", content_type="application/json", if_generation_match=0
    )
