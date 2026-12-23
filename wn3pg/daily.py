"""Private, first-write daily rankings for the 12 UTC initialization."""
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


def forecast(model,surface,air,day,o,now):
    init,valid,leads,steps = plan(day,o,now,prospective=True)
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
    syn = synoptic.extract(air,day,o,now,prospective=True)["features"]
    xs = vectors(model,day,o,leads,ground,dict(fields=fields,leads=steps),dict(fields=low),syn)
    return dict(target=str(day),offset=o,init=init.isoformat(),cutoff=valid[11].isoformat(),
                model=DIGEST,inputs=xs,scores={k:rank(model,o,k,x) for k,x in xs.items()})


def main():
    if os.getenv("CLOUD_RUN_JOB")!="wn3pg-daily":
        raise RuntimeError("Use private daily job")
    bucket = cloud_cache.bucket()
    raw = bucket.blob(PREFIX+"/sb-xc-v2.npz").download_as_bytes()
    if hashlib.sha256(raw).hexdigest()!=DIGEST:
        raise ValueError("Wrong model version")
    model = dict(np.load(io.BytesIO(raw),allow_pickle=False))
    now = datetime.now(UTC)
    start = now.date()
    if now.hour<12:
        start -= timedelta(days=1)
    surface,air = store(False),store(True,humidity=True)
    failed = []
    days = {}
    for o in (0,1,3,5,7):
        day = start+timedelta(days=o)
        if 6<=day.month<=9:
            continue
        blob = bucket.blob(f"{PREFIX}/{start}/d{o}.json")
        if blob.exists():
            row = json.loads(blob.download_as_bytes())
            days[str(day)] = row["public"]
            continue
        if now >= datetime.combine(day,datetime.min.time(),PACIFIC)+timedelta(hours=11):
            continue
        try:
            row = forecast(model,surface,air,day,o,now)
            issued = datetime.now(UTC)
            if issued>=datetime.fromisoformat(row["cutoff"]):
                raise ValueError("Late score")
            row["public"] = outlook.outlook(model,o,row["inputs"],row["scores"])
            row["issued_utc"] = issued.isoformat()
            blob.upload_from_string(json.dumps(row,allow_nan=False),if_generation_match=0)
            days[str(day)] = row["public"]
            print(day,row["public"])
        except Exception as exc:
            print(day,type(exc).__name__)
            failed.append(o)
    if days:
        outlook.publish(datetime.combine(start,datetime.min.time(),UTC)+timedelta(hours=12),days)
    if failed:
        raise RuntimeError(f"Missing leads {failed}")


if __name__=="__main__":
    main()
