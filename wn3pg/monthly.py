"""Biweekly training and optional promotion of verified 12Z challengers."""
from datetime import UTC, date, datetime, timedelta
from .labels import PACIFIC
import json
import os
import re
from concurrent.futures import ThreadPoolExecutor
from . import cloud_cache, operations, retrain, promotion, registry
from .daily import DIGEST, PREFIX


def period_id(now):
    """Stable Pacific Sunday boundaries across DST, New Year and legacy monthly IDs."""
    if now.utcoffset() is None:
        raise ValueError("Expected timezone-aware training time")
    day = now.astimezone(PACIFIC).date()
    anchor = date(2027,1,3)
    start = day - timedelta(days=(day-anchor).days % 14)
    return f"biweekly-{start}"


def run(bucket, now, revision, code):
    run_id = period_id(now)
    automatic = os.getenv("AUTO_LEARN")=="1"
    root = retrain.ROOT + ("/automatic" if automatic else "")
    report = bucket.blob(f"{root}/runs/{run_id}.json")
    if report.exists():
        return json.loads(report.download_as_bytes())
    if callable(revision):
        revision = revision()
    if not re.fullmatch("[0-9a-f]{40}", revision):
        raise ValueError("Unpinned labels")
    raw = bucket.blob(PREFIX+"/sb-xc-v2.npz").download_as_bytes()
    base = retrain.unpack(raw,DIGEST)
    extension = operations.load_candidates(bucket,base)
    paths = sorted(b.name for b in bucket.list_blobs(prefix=PREFIX+"/")
                   if re.fullmatch(PREFIX+r"/\d{4}-\d{2}-\d{2}/d[0-7]\.json",b.name))
    with ThreadPoolExecutor(6) as pool:
        rows = list(pool.map(lambda k:json.loads(bucket.blob(k).download_as_bytes()),paths))
    years = sorted({int(r["target"][:4]) for r in rows})
    outcomes = operations.labels(years,revision)
    raw, info = retrain.build(base,rows,outcomes,now,DIGEST,extension)
    info.update(schema=1,model=DIGEST,extension=extension,revision=revision,code=code,
                asof=now.isoformat(),decision="hold",run=run_id,objects=len(paths))
    pointer = bucket.blob(retrain.ROOT+"/shadow.json")
    if not automatic and pointer.exists():
        meta = json.loads(pointer.download_as_bytes())
        mature = [r for r in rows if retrain.eligible(r,now,DIGEST,extension) not in
                  ("pending","outside_extension","cycle")]
        info["comparison"] = promotion.report(mature,outcomes,meta)
    if raw:
        candidate = retrain.digest(raw)
        info.update(candidate=candidate,bytes=len(raw))
        retrain.save_once(bucket,f"{retrain.ROOT}/models/{candidate}.npz",raw)
        if not automatic and not pointer.exists() and os.getenv("STAGE_PRIVATE")=="1":
            registry.switch(bucket,0,info)
    if automatic:
        from . import learning
        info = learning.advance(bucket,rows,outcomes,now,info,
                                retrain.unpack(raw,candidate) if raw else {})
    retrain.save_once(bucket,report.name,retrain.encode(info))
    return info


if __name__ == "__main__":
    import requests
    if os.getenv("CLOUD_RUN_JOB")!="wn3pg-monthly":
        raise RuntimeError("Run only in the private monthly job")
    def resolve_revision():
        response = requests.get("https://api.github.com/repos/cjessett/ridgecast/commits/data",
                            timeout=30)
        response.raise_for_status()
        return response.json()["sha"]
    info = run(cloud_cache.bucket(),datetime.now(UTC),resolve_revision,os.environ["CODE_REV"])
    print("Biweekly",info["run"],info["count"],info["decision"],info["excluded"])
