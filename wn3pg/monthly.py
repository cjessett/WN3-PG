"""Weekly training and optional promotion of verified 12Z challengers."""
from datetime import UTC, datetime, timedelta
from .labels import PACIFIC, iter_days
import json
import os
import re
import subprocess
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from concurrent.futures import ThreadPoolExecutor
from . import cloud_cache, operations, retrain, promotion, registry
from .daily import DIGEST, PREFIX


DATA_REPO = "https://github.com/cjessett/ridgecast.git"


def flight_snapshot():
    """Fetch one public Git snapshot. No GitHub REST quota or separate raw reads."""
    for attempt in range(3):
        with TemporaryDirectory() as tmp:
            repo = Path(tmp)/"ridgecast"
            try:
                subprocess.run(["git","clone","--quiet","--depth=1","--single-branch",
                                "--branch","data","--no-tags",DATA_REPO,str(repo)],
                               env={**os.environ,"GIT_TERMINAL_PROMPT":"0"},
                               timeout=90,check=True)
            except (subprocess.CalledProcessError,subprocess.TimeoutExpired):
                if attempt==2:
                    raise
                time.sleep(15*(attempt+1))
                continue
            revision = subprocess.check_output(["git","-C",str(repo),"rev-parse","HEAD"],
                                               text=True,timeout=10).strip()
            if not (repo/"flights.json").is_file() or any(p.is_symlink() for p in repo.glob("*.json")):
                raise ValueError("Invalid Ridgecast snapshot")
            outcomes = {row["date"]:row for row in iter_days(repo)}
            if not outcomes:
                raise ValueError("No covered flight dates")
            print("Ridgecast snapshot",revision,len(outcomes),"covered dates")
            return revision,outcomes


def period_id(now):
    """Stable Pacific Sunday boundaries across DST, New Year and legacy monthly IDs."""
    if now.utcoffset() is None:
        raise ValueError("Expected timezone-aware training time")
    day = now.astimezone(PACIFIC).date()
    start = day - timedelta(days=day.isoweekday() % 7)
    return f"weekly-{start}"


def run(bucket, now, revision, code):
    run_id = period_id(now)
    automatic = os.getenv("AUTO_LEARN")=="1"
    root = retrain.ROOT + ("/automatic" if automatic else "")
    report = bucket.blob(f"{root}/runs/{run_id}.json")
    if report.exists():
        return json.loads(report.download_as_bytes())
    # A pre-migration run may already have completed this Sunday’s window.
    legacy = bucket.blob(f"{root}/runs/biweekly-{run_id.removeprefix('weekly-')}.json")
    if legacy.exists():
        return json.loads(legacy.download_as_bytes())
    outcomes = None
    if revision is None:
        revision,outcomes = flight_snapshot()
    elif callable(revision):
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
    if outcomes is None:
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
        if os.getenv('ROUTE_SHADOW')=='1':
            try:
                from .route_shadow import weekly as route_weekly
                info['route_trial']=route_weekly(bucket,rows,outcomes,now)
                info['route_live']=os.getenv('ROUTE_LIVE')=='1'
            except Exception as exc:
                info['route_error']=type(exc).__name__
                print('Private route evaluation unavailable',type(exc).__name__)
        if os.getenv('REGIONAL_SHADOW')=='1':
            try:
                from .regional_shadow import weekly
                info['regional']=weekly(bucket,outcomes,now,run_id)
            except Exception as exc:
                info['regional_error']=type(exc).__name__
                print('Regional trial unavailable',type(exc).__name__)
        info = learning.advance(bucket,rows,outcomes,now,info,
                                retrain.unpack(raw,candidate) if raw else {})
    retrain.save_once(bucket,report.name,retrain.encode(info))
    return info


if __name__ == "__main__":
    if os.getenv("CLOUD_RUN_JOB")!="wn3pg-monthly":
        raise RuntimeError("Run only in the private monthly job")
    info = run(cloud_cache.bucket(),datetime.now(UTC),None,os.environ["CODE_REV"])
    print("Weekly",info["run"],info["count"],info["decision"],info["excluded"])
