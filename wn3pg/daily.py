"""Private, first-write daily rankings for the four UTC cycles."""
import hashlib
import io
import json
import os
from datetime import datetime, UTC, timedelta
from math import sin, cos, radians, tau

import numpy as np
from . import cloud_cache, synoptic, outlook
from .history import AIR, SURFACE, SOLAR, plan, select, store
from .hrrr import PACIFIC, RIDGE

DIGEST = "26852e110079345f72eb122a61f9fa9b731c853b78a51b9affb28e970b38783c"
PREFIX = "wn3pg/daily/v2"


def lower_inputs(native,profile,steps,leads):
    w = (np.array([leads[int(h)] for h in ("11","12","15")]) - steps[0])/6
    assert steps[1]-steps[0] == 6 and np.all((w>=0)&(w<=1))

    def interp(a):
        return a[..., :1, :] + w[:,None]*(a[..., 1:, :]-a[..., :1, :])

    def point(data,k):
        a = np.asarray(data["fields"][k])[:,0,:]
        assert a.shape == (2,64)
        return interp(a)

    z,u,v,t,q = [point(profile,k) for k in AIR+["specific_humidity"]]
    high,x,y,temp = [point(native,k) for k in AIR]
    dz = (high-z)/9806.65
    assert (dz>0).all()
    lapse = (t-temp)/dz
    local = [a[i].mean() for i in (0,2) for a in
             (u,v,t,q,lapse,lapse<0,np.hypot(x-u,y-v)/dz)]
    local.extend([(lapse[-1]-lapse[0]).mean(), (lapse.min(0)>6).mean()])
    return local, interp


def vectors(model, day, offset, leads, ground, native, low, syn):
    base = []
    for h in (8,11,15):
        s = ground[h]
        t = s["temperature_2m_mean"]
        angle = radians(s["wind_direction_10m_mean"])
        speed = s["wind_speed_10m_mean"]
        base.extend([t,t-s["dewpoint_temperature_2m_mean"],s[SOLAR],
                     speed*sin(angle),speed*cos(angle)])
    lower, interp = lower_inputs(native,low,native["leads"],leads)
    z,u,v,t = [interp(np.asarray(native["fields"][k]).transpose(1,0,2)).mean(-1)
               for k in AIR]
    for i in (0,2):
        x,y = u[0,i],v[0,i]
        dz = (z[1,i]-z[0,i])/9806.65
        if dz<=0 or z[0,i]/9.80665<=953:
            raise ValueError("Invalid pressure column")
        base.extend([np.hypot(x,y),x*sin(RIDGE)+y*cos(RIDGE),
                     y*sin(RIDGE)-x*cos(RIDGE),(t[0,i]-t[1,i])/dz])
    phase = tau*(day.timetuple().tm_yday-1)/365.2425
    extra = [syn[k] - (np.dot([1,sin(phase),cos(phase)],model[f"{offset}_{k}"])
                      if k.startswith("z500_") else 0) for k in sorted(syn)]
    return {"triangle100":base+lower,"free100":base+extra+lower}


def rank(model, offset, target, vector):
    x = model[f"{offset}_{target}"]
    y = model[str(offset)]
    if not np.isfinite(vector).all() or not np.isfinite(x).all():
        raise ValueError("Nonfinite feature")
    sd = x.std(0)
    dist = np.linalg.norm((x-vector)/np.where(sd>1e-9,sd,1),axis=1)
    ix = np.argsort(dist,kind="stable")[:15]
    return float(np.average(y[ix],weights=1/np.maximum(dist[ix],1e-6)))


def inputs(surface,air,day,o,now,*,prospective,cycle=12):
    init,valid,leads,steps = plan(day,o,now,prospective=prospective,cycle=cycle)
    hours = (8,11,15)
    g = select(surface,init,SURFACE,[leads[h] for h in hours])
    ground = {h:{k:float(g[k].isel(lead_time=i).item()) for k in SURFACE}
              for i,h in enumerate(hours)}
    def read(keys,levels):
        data = select(air,init,keys,steps,True,levels=levels)
        return {k:data[k].transpose("lead_time","level","sample").values for k in keys}
    fields = read([AIR[0],AIR[3]],[850,700])
    fields.update(read(AIR[1:3],[850]))
    low = read(AIR+["specific_humidity"],[925])
    syn = synoptic.extract(air,day,o,now,prospective=prospective,cycle=cycle)["features"]
    return init,valid,leads,ground,dict(fields=fields,leads=steps),dict(fields=low),syn


def historical_inputs(surface,air,day,o,now):
    init,_,leads,ground,native,low,syn = inputs(surface,air,day,o,now,prospective=False)
    zeros = {f"{o}_{k}":[0.,0.,0.] for k in syn if k.startswith("z500_")}
    xs = vectors(zeros,day,o,leads,ground,native,low,syn)
    return dict(format="wn3pg-gaps-v1",date=str(day),offset=o,init=init.isoformat(),
                raw=xs,syn_keys=sorted(syn))


def direction(native,low,leads):
    # Positive points east along the 103-degree ridge. Use paired members.
    fractions=[]
    for profile in (native,low):
        u,v=[np.asarray(profile["fields"][k])[:,0,:] for k in AIR[1:3]]
        along=u*sin(RIDGE)+v*cos(RIDGE)
        t=(np.array([leads[h] for h in (11,12,15)])-native["leads"][0])/6
        fractions.append(along[0]+t[:,None]*(along[1]-along[0]))
    wind=np.asarray(fractions)
    for sign,label in ((1,"E"),(-1,"W")):
        if ((sign*wind>1).all(axis=(0,1))).mean()>=.65:
            return label
    return None


def forecast(model,surface,air,day,o,now,cycle=12):
    init,valid,leads,ground,native,low,syn = inputs(surface,air,day,o,now,prospective=True,cycle=cycle)
    # Every target has its own weather. Only the historical libraries differ.
    libraries = (o-1,o+1) if o in (2,4,6) and str(o) not in model else (o,)
    def evaluate(k):
        xs = vectors(model,day,k,leads,ground,native,low,syn)
        return dict(inputs=xs,scores={t:rank(model,k,t,x) for t,x in xs.items()})
    row = dict(target=str(day),offset=o,init=init.isoformat(),cutoff=valid[11].isoformat(),
               model=DIGEST,libraries=libraries,downwind=direction(native,low,leads))
    if len(libraries)==1:
        row.update(evaluate(o))
    else:
        row["components"] = {k:evaluate(k) for k in libraries}
    try:
        from .record_shadow import profile
        row["lift_probe"] = profile(ground,native,low,leads)
    except Exception as exc:
        print("Private lift probe unavailable",type(exc).__name__)
    return row


def public_row(model,row):
    if "components" not in row:
        return outlook.outlook(model,row["offset"],row["inputs"],row["scores"])
    a,b = [outlook.outlook(model,int(k),part["inputs"],part["scores"])
           for k,part in row["components"].items()]
    result = {k:round((a[k]+b[k])/2) for k in ("triangle100","free100")}
    result["route"] = a["route"] if a["route"]==b["route"] else "mixed"
    result["launch"] = None
    if a["launch"] and b["launch"]:
        lo,hi = [5*round((x+y)/10) for x,y in zip(a["launch"],b["launch"])]
        if lo<hi:
            result["launch"] = [lo,hi]
    return result


def latest_cycle(now):
    # Allow three hours for processing, then poll until both stores are ready.
    t=now.astimezone(UTC)-timedelta(hours=3)
    return t.replace(hour=t.hour//6*6,minute=0,second=0,microsecond=0)


def cycle_path(init):
    # Retain the original morning archive layout.
    root=f"{PREFIX}/{init.date()}"
    return root if init.hour==12 else root+f"/{init.hour:02d}Z"


def ready(ds,init):
    stamp=np.datetime64(init.replace(tzinfo=None),"s")
    if stamp not in ds.indexes["init_time"]:
        return False
    run=ds.sel(init_time=stamp)
    return (run.is_processed.load().item()==1 and
            run.max_lead_hours.load().values==np.timedelta64(360,"h"))


def common_cycle(surface,air,now):
    """Use the newest complete pair within the public feed lifetime."""
    latest=latest_cycle(now)
    for i in range(5):
        candidate=latest-timedelta(hours=6*i)
        if now-candidate>=timedelta(hours=23):
            break
        if all(ready(ds,candidate) for ds in (surface,air)):
            return candidate
    return None


def display(row):
    return {**row["public"],**row.get("short",{}).get("fields",{})}


def main():
    if os.getenv("CLOUD_RUN_JOB")!="wn3pg-daily":
        raise RuntimeError("Use private daily job")
    bucket = cloud_cache.bucket()
    from .operations import monitor, load_candidates
    now=datetime.now(UTC)
    init=latest_cycle(now)
    start=init.date()
    root=cycle_path(init)
    done=bucket.blob(root+"/published.json")
    if done.exists():
        print("Cycle already published",init)
        return
    surface,air=store(False),store(True,humidity=True)
    available=common_cycle(surface,air,now)
    if available is None:
        print("Waiting for common WN3 cycle",init)
        return
    if available!=init:
        print("Waiting for common WN3 cycle",init,"using",available)
        init=available
        start=init.date()
        root=cycle_path(init)
        done=bucket.blob(root+"/published.json")
        if done.exists():
            print("Cycle already published",init)
            return
    raw = bucket.blob(PREFIX+"/sb-xc-v2.npz").download_as_bytes()
    if hashlib.sha256(raw).hexdigest()!=DIGEST:
        raise ValueError("Wrong model version")
    model=dict(np.load(io.BytesIO(raw),allow_pickle=False))
    version=load_candidates(bucket,model)
    challenger = None
    slots, cache = {}, {}
    try:
        from . import retrain
        if os.getenv("AUTO_LEARN")=="1":
            from . import learning
            slots = learning.pin(bucket,init,DIGEST,version)
        else:
            challenger = retrain.shadow(bucket,init,DIGEST,version)
    except Exception as exc:
        print("Private challenger unavailable",type(exc).__name__)
    short_cache={}
    failed=[]
    days={}
    for o in range(8):
        day=start+timedelta(days=o)
        if 6<=day.month<=9:
            continue
        blob=bucket.blob(f"{root}/d{o}.json")
        if blob.exists():
            row = json.loads(blob.download_as_bytes())
            days[str(day)] = display(row)
            continue
        if o==0 and (init.hour==18 or now>=datetime.combine(day,datetime.min.time(),PACIFIC)+timedelta(hours=11)):
            # Keep the last pre-launch estimate on the display, never rescore it.
            for prior in (12,6,0):
                if prior>=init.hour:
                    continue
                earlier=bucket.blob(cycle_path(init.replace(hour=prior))+"/d0.json")
                if earlier.exists():
                    days[str(day)]=display(json.loads(earlier.download_as_bytes()))
                    break
            continue
        try:
            row = forecast(model,surface,air,day,o,now,cycle=init.hour)
            row["extension"]=version
            issued = datetime.now(UTC)
            if issued>=datetime.fromisoformat(row["cutoff"]):
                raise ValueError("Late score")
            row["public"] = public_row(model,row)
            if slots:
                learning.apply(bucket,cache,slots,row)
                issued = datetime.now(UTC)
                if issued>=datetime.fromisoformat(row["cutoff"]):
                    raise ValueError("Late score")
            p=row["public"]
            if row["downwind"] and (p["free100"]>p["triangle100"] or
                    (p["free100"]==p["triangle100"] and p["route"]=="free")):
                p["downwind"]=row["downwind"]
            if "lift_probe" in row:
                from .record_shadow import screen
                row["record_shadow"] = screen(p,row.pop("lift_probe"))
            if challenger:
                try:
                    key, candidate = challenger
                    forecast_shadow = retrain.predict(candidate,row)
                    stamp = datetime.now(UTC)
                    if stamp < datetime.fromisoformat(row["cutoff"]):
                        row["challenger"] = dict(id=key, issued=stamp.isoformat(), forecast=forecast_shadow)
                except Exception as exc:
                    print("Private comparison unavailable",type(exc).__name__)
            row["issued_utc"] = issued.isoformat()
            if os.getenv("SHORT_HRRR")=="1" and o<=1:
                try:
                    from .short import overlay
                    if init.hour==12:
                        overlay(row,short_cache)
                    else:
                        prior=init.replace(hour=12)-timedelta(days=int(init.hour<12))
                        previous=bucket.blob(cycle_path(prior)+"/d1.json")
                        if (day-prior.date()).days==1 and previous.exists():
                            old=json.loads(previous.download_as_bytes())
                            if old["target"]==str(day) and "short" in old:
                                row["short"]=old["short"]
                except Exception as exc:
                    print("Using WN3 fallback",type(exc).__name__)
            if os.getenv("ROUTE_SHADOW")=="1" and init.hour==12 and o<=1:
                try:
                    from .route_shadow import record
                    record(bucket,short_cache,row)
                    if os.getenv("ROUTE_LIVE")=="1":
                        from .route_shadow import serve
                        serve(bucket,short_cache,row)
                except Exception as exc:
                    print("Private route trial unavailable",type(exc).__name__)
            if (os.getenv("AUTO_LEARN")=="1" and os.getenv("ROUTE_LIVE")=="1"
                    and init.hour==12 and o<=1 and "short" in row):
                try:
                    from .short_learning import issue
                    issue(bucket,short_cache,row)
                except Exception as exc:
                    print("HRRR learning unavailable",type(exc).__name__)
            blob.upload_from_string(json.dumps(row,allow_nan=False),if_generation_match=0)
            days[str(day)] = display(row)
            print(day,display(row))
        except Exception as exc:
            print(day,type(exc).__name__)
            failed.append(o)
    if days and (not failed or len(days)>1):
        outlook.publish(init,days)
    if failed:
        raise RuntimeError(f"Missing leads {failed}")
    if init.hour==12:
        try:
            monitor(bucket,now)
        except Exception as exc:
            print("Monitoring unavailable",type(exc).__name__)
    done.upload_from_string(json.dumps(sorted(days)),if_generation_match=0)


if __name__=="__main__":
    main()
    if os.getenv("REGIONAL_ARCHIVE")=="1":
        try:
            from .regional import archive_recent
            archive_recent(cloud_cache.bucket(),datetime.now(UTC))
            if os.getenv('REGIONAL_SHADOW')=='1':
                from .regional_shadow import issue
                issue(cloud_cache.bucket(),datetime.now(UTC))
        except Exception as exc:
            print("Regional collection unavailable",type(exc).__name__)
