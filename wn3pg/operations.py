"""Private monitoring and lead-specific libraries using the Ridgecast data branch."""
import hashlib
import io
import json
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from .labels import iter_days, PACIFIC, is_claim_final
from .outlook import enrich

EXTRA="wn3pg/training/lead246-v1.npz"
ROOT="wn3pg/daily/v2"


def labels(years, revision="data"):
    import requests
    with TemporaryDirectory() as folder:
        for name in ["flights.json"]+[f"history-{y}.json" for y in sorted(years)]:
            r=requests.get(f"https://raw.githubusercontent.com/cjessett/ridgecast/{revision}/"+name,timeout=30)
            if r.status_code==404 and name!="flights.json":
                continue
            r.raise_for_status()
            Path(folder,name).write_bytes(r.content)
        return {r["date"]:r for r in iter_days(folder)}


def aligned(raw, outcomes, o):
    records=sorted((r for r in raw if r["offset"]==o and r["date"] in outcomes
                    and not ("2024-12-25"<=r["date"]<"2025-01-01" or
                             "2025-02-22"<=r["date"]<"2025-03-01" or
                             "2025-12-25"<=r["date"]<"2026-01-01")),key=lambda r:r["date"])
    if len(records)<650 or len({r["date"] for r in records})!=len(records):
        raise ValueError("Incomplete or repeated training days")
    dates=np.array([r["date"] for r in records])
    phase=2*np.pi*np.array([datetime.fromisoformat(d).timetuple().tm_yday-1 for d in dates])/365.2425
    season=np.column_stack((np.ones(len(records)),np.sin(phase),np.cos(phase)))
    fit=dates<"2025"
    keys=records[0]["syn_keys"]
    if len(keys)!=18 or any(r["syn_keys"]!=keys for r in records):
        raise ValueError("Synoptic schema mismatch")
    model={}
    for k,n in (("triangle100",39),("free100",57)):
        x=np.asarray([r["raw"][k] for r in records],float)
        if x.shape!=(len(records),n) or not np.isfinite(x).all():
            raise ValueError("Invalid training vector")
        if k=="free100":
            for j,key in enumerate(keys,23):
                if key.startswith("z500_"):
                    beta=np.linalg.lstsq(season[fit],x[fit,j],rcond=None)[0]
                    x[:,j]-=season@beta
                    model[f"{o}_{key}"]=beta
        model[f"{o}_{k}"]=x
    rows=[(outcomes[d],) for d in dates]
    model[str(o)]=np.array([r[0]["xc60"] for r in rows])
    return dates,rows,model


def train(bucket):
    from .backfill import gap_targets
    from .daily import DIGEST, rank
    outcomes=labels([2024,2025,2026])
    names={b.name:b for b in bucket.list_blobs(prefix="wn3pg/gaps-v1/")}
    selected=[]
    for name,day,o in gap_targets():
        key="wn3pg/gaps-v1/"+name
        if key in names:
            selected.append((names[key],day,o))
        elif key+".missing" not in names:
            raise ValueError("Finish gap backfill first")
    def read(item):
        blob,day,o=item
        r=json.loads(blob.download_as_bytes())
        if (r["format"]!="wn3pg-gaps-v1" or r["date"]!=str(day) or r["offset"]!=o or
            r["init"]!=str(day-timedelta(days=o))+"T12:00:00+00:00"):
            raise ValueError(blob.name)
        return r
    with ThreadPoolExecutor(8) as pool:
        raw=list(pool.map(read,selected))
    data=bucket.blob(ROOT+"/sb-xc-v2.npz").download_as_bytes()
    if hashlib.sha256(data).hexdigest()!=DIGEST:
        raise ValueError("Wrong reference model")
    old=dict(np.load(io.BytesIO(data),allow_pickle=False))
    extension={}
    report={}
    for o in (2,4,6):
        dates,rows,m=aligned(raw,outcomes,o)
        for year in ("2025","2026"):
            fit=dates<year
            test=np.flatnonzero(np.char.startswith(dates,year))
            n=int(fit.sum())
            train_model={k:v[:n] for k,v in m.items() if "_z500_" not in k}
            for k in ("triangle100","free100"):
                scores=[rank(train_model,o,k,m[f"{o}_{k}"][i]) for i in test]
                y=np.array([rows[i][0][k] for i in test])
                hits=int(y[np.argsort(-np.array(scores),kind="stable")[:24]].sum())
                report[f"{o}/{year}/{k}"]=dict(days=len(test),events=int(y.sum()),hits=hits)
        extension.update(enrich(m,{o:rows}))
    if set(extension)&set(old):
        raise ValueError("Refusing to overwrite original leads")
    stream=io.BytesIO()
    np.savez_compressed(stream,**extension)
    artifact=bucket.blob(EXTRA)
    if not artifact.exists():
        artifact.upload_from_string(stream.getvalue(),if_generation_match=0)
    elif artifact.download_as_bytes()!=stream.getvalue():
        raise ValueError("Training data changed since first fit")
    return report


def load_candidates(bucket,model):
    blob=bucket.blob(EXTRA)
    if not blob.exists():
        return None
    raw=blob.download_as_bytes()
    with np.load(io.BytesIO(raw),allow_pickle=False) as archive:
        if any(k.split("_")[0] not in ("2","4","6") for k in archive.files):
            raise ValueError("Unexpected candidate keys")
        model.update(archive)
    return hashlib.sha256(raw).hexdigest()


def assess(records,outcomes):
    report={}
    for r in records:
        d=r["target"]
        if d not in outcomes or datetime.fromisoformat(r["issued_utc"])>=datetime.fromisoformat(r["cutoff"]):
            continue
        y=outcomes[d]
        p=r["public"]
        a,b=p["triangle100"],p["free100"]
        pick="triangle" if a>b else "free" if b>a else p["route"]
        method="blend" if "components" in r else "direct"
        key=f'{datetime.fromisoformat(r["init"]).hour:02d}Z/d{r["offset"]}/{method}'
        g=report.setdefault(key,dict(scored=0,xc60=0,alerts=0,alert_xc60=0,
            route_calls=0,correct_route=0,launch_n=0,launch_abs_minutes=0,
            distance_n=0,distance_abs_km=0))
        g["scored"]+=1
        g["xc60"]+=y["xc60"]
        if max(a,b)>=90:
            g["alerts"]+=1
            g["alert_xc60"]+=y["xc60"]
        if y["xc60"] and pick!="mixed":
            g["route_calls"]+=1
            g["correct_route"]+=int((pick=="triangle")==bool(y["top_triangle"]))
        if y["launch_p50_min"] is not None and p["launch"]:
            g["launch_n"]+=1
            g["launch_abs_minutes"]+=abs(sum(p["launch"])/2-y["launch_p50_min"])
        if y["top_km"] is not None:
            typical=[9,12,22,62][sum(max(a,b)>=v for v in (50,75,90))]
            g["distance_n"]+=1
            g["distance_abs_km"]+=abs(y["top_km"]-typical)
    for g in report.values():
        for measurement,n in (("launch_abs_minutes","launch_n"),("distance_abs_km","distance_n")):
            total=g.pop(measurement)
            g[measurement.replace("abs","mae")]=round(total/g[n],1) if g[n] else None
    return report


def monitor(bucket,now):
    today=now.astimezone(PACIFIC).date()
    first=today-timedelta(days=35)
    outcomes=labels({first.year,today.year})
    blobs=[]
    for i in range(43):
        day=today-timedelta(days=i)
        for b in bucket.list_blobs(prefix=f"{ROOT}/{day}/"):
            if b.name.split("/")[-1] in {f"d{o}.json" for o in range(8)}:
                blobs.append(b)
    with ThreadPoolExecutor(8) as pool:
        rows=list(pool.map(lambda b:json.loads(b.download_as_bytes()),blobs))
    mature=[r for r in rows if str(first)<=r["target"]<=str(today-timedelta(days=2))]
    from .record_shadow import assess as shadow_assess, VERSION
    report=dict(record_version=VERSION, record_status="private_only",
                label_status="provisional_after_two_days",
                finalized_targets=len({r["target"] for r in mature
                                       if is_claim_final(outcomes.get(r["target"],{}),r["target"],now)}),
                record_missing=sum(r.get("record_shadow",{}).get("version")!=VERSION for r in mature),
                record_shadow=shadow_assess(mature,outcomes),
                as_of=str(today),issued=len(mature),missing_labels=sum(
        r["target"] not in outcomes for r in mature),by_cycle=assess(mature,outcomes))
    bucket.blob(f"wn3pg/monitor/{today}.json").upload_from_string(json.dumps(report))
    print("Verification",report)
