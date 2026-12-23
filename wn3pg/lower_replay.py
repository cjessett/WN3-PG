"""Matched lower-air and corridor replay. Pass archive folder and Ridgecast folder."""
import json
import sys
from pathlib import Path
from contextlib import ExitStack
from zipfile import ZipFile

import lightgbm as lgb
import numpy as np

from .analogues import describe, standardize, neighbours
from .backfill import OFFSETS, targets
from .evaluate import _fit
from .history import AIR
from .labels import iter_days
from .wn3_validation import features, block


def predictors(base, low, route):
    native = base["native_pressure"]
    assert low["format"] == "wn3pg-lowair-v1" and low["levels_hpa"] == [925]
    assert route["format"] == "wn3pg-members-v2" and route["levels_hpa"] == [850]
    assert low["grid"] == [34.5, -119.75] and route["lat"] == 34.5
    assert route["lon"] == list(np.arange(-120.5, -119, .25))
    steps = native["leads"]
    assert steps == low["leads"] == route["leads"] and len(steps) == 2
    assert low["local_hour_leads"] == route["local_hour_leads"]
    w = (np.array([low["local_hour_leads"][h] for h in ("11","12","15")]) - steps[0])/6
    assert steps[1]-steps[0] == 6 and np.all((w>=0)&(w<=1))

    def interp(a):
        return a[..., :1, :] + w[:,None]*(a[..., 1:, :]-a[..., :1, :])

    def point(data,k):
        a = np.asarray(data["fields"][k])[:,0,:]
        assert a.shape == (2,64)
        return interp(a)

    z,u,v,t,q = [point(low,k) for k in AIR+["specific_humidity"]]
    high,x,y,temp = [point(native,k) for k in AIR]
    dz = (high-z)/9806.65
    assert (dz>0).all()
    lapse = (t-temp)/dz
    local = [a[i].mean() for i in (0,2) for a in
             (u,v,t,q,lapse,lapse<0,np.hypot(x-u,y-v)/dz)]
    local.extend([(lapse[-1]-lapse[0]).mean(), (lapse.min(0)>6).mean()])
    winds = []
    for k in AIR[1:3]:
        a = np.asarray(route["fields"][k])[:,:,0,:]
        assert a.shape == (6,2,64)
        assert np.allclose(a[3],np.asarray(native["fields"][k])[:,0,:],atol=.00051,rtol=0)
        winds.append(interp(a))
    east,north = winds
    speed = np.hypot(east,north)
    peak = speed.max((0,1))
    path = [(peak<=5).mean(),peak.mean(),peak.std(),
            (speed.max(0)[-1]-speed.max(0)[0]).mean(),
            np.ptp(speed,axis=0).max(0).mean(),abs(north).max((0,1)).mean(),
            east.max((0,1)).mean(),-east.min((0,1)).mean(),
            ((east[:,0].mean(0)<0)&(east[:,-1].mean(0)>0)).mean()]
    assert np.isfinite(local+path).all()
    return local,path


def score(rows):
    labels,base,syn,low,path = zip(*rows)
    f = np.array([block(r["date"]) for r in labels])
    fit,stop,train,test = f==0,f==1,f<3,f==3
    y = np.array([r["xc60"] for r in labels])
    b = np.array(base)
    season = np.column_stack((np.ones(len(b)),b[:,-3:-1]))
    s = np.array([[r[k] for k in sorted(r)] for r in syn])
    for j,k in enumerate(sorted(syn[0])):
        if k.startswith("z500_"):
            s[:,j] -= season @ np.linalg.lstsq(season[fit],s[fit,j],rcond=None)[0]
    out = {}
    for target in ("triangle100","free100"):
        for drop in (False,True):
            # Remove both 700 wind triplets and shear, retain thermal lapse.
            ref = b[:,:31]
            if drop:
                ref = np.delete(ref,[18,19,20,22,26,27,28,30],axis=1)
            if target == "free100":
                ref = np.column_stack((ref,s))
            for name,extra in [("base",[]),("low",[low]),("route",[path]),("both",[low,path])]:
                x = np.column_stack([ref]+extra)
                knn = neighbours(standardize(x,train),train,test,y)[0]
                x = np.column_stack((x,b[:,-3:]))
                def data(m):
                    return x[m],y[m],np.ones(m.sum())
                pilot = _fit(data(fit),data(stop))
                params = {k:v for k,v in pilot.params.items() if k!="num_iterations"}
                model = lgb.train(params,lgb.Dataset(x[train],label=y[train]),
                                  num_boost_round=pilot.best_iteration)
                for kind,p in (("knn",knn),("tree",model.predict(x[test],num_threads=1))):
                    key = "/".join([target,kind,"drop" if drop else "keep",name])
                    out[key] = describe(p,np.array(labels)[test])[target]
                    if target == "triangle100":
                        dates = np.array(labels)[test]
                        mask = np.array([r["date"] != "2026-12-06" for r in dates])
                        out[key]["excluding_dec6"] = describe(p[mask], dates[mask])[target]
    return out


def run(folder,archive):
    labels = {r["date"]:r for r in iter_days(archive)}
    rows = {o:[] for o in OFFSETS}
    with ExitStack() as stack:
        files = [stack.enter_context(ZipFile(Path(folder)/(k+".zip")))
                 for k in ("wn3-training","synoptic","lowair","members")]
        for z in files:
            assert len(z.namelist()) == len(set(z.namelist())) == 3573
            assert set(z.namelist()) == set(files[0].namelist())
        for name,d,o in sorted(targets()):
            if name not in files[0].NameToInfo:
                continue
            b,s,l,r = [json.loads(z.read(name)) for z in files]
            assert all(a[k]==b[k] for a in (s,l,r) for k in ("date","init_utc","offset_days"))
            low,path = predictors(b,l,r)
            x = features(b,d,o)
            if block(str(d)) is not None:
                rows[o].append((labels[str(d)],x["vector"],s["features"],low,path))
    return {o:score(rs) for o,rs in rows.items()}


if __name__ == "__main__":
    print(json.dumps(run(*sys.argv[1:]),allow_nan=False,indent=2))
