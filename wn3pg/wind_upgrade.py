"""Development-only matched-budget replay for triangle wind refinements."""
import argparse
from contextlib import ExitStack
from datetime import date, timedelta
import json
from pathlib import Path
from zipfile import ZipFile

import numpy as np

from .record_labels import snapshot
from .record_replay import fold
from .outlook import enrich, outlook


def favor(u, v):
    """Smooth half-credit at 6 mph E/W and 10 mph in the southern sectors."""
    speed = np.hypot(u, v)/.44704
    south = np.degrees(np.arctan2(np.abs(u), v))
    limit = np.interp(south, [0, 55, 80, 100, 130, 180], [10, 10, 6, 6, 0, 0])
    return np.interp(speed-limit, [-2, 2], [1., 0.])


def signals(u, v, corridor):
    # Hours by member. Keep each member paired through time and along the route.
    if u.shape != (3,64) or v.shape != u.shape or corridor.shape != (6,3,64):
        raise ValueError("Unexpected wind shape")
    speed = np.hypot(u, v)/.44704
    score = favor(u,v)
    direction = np.hypot(u.mean(1),v.mean(1))/np.maximum(.44704*speed.mean(1),1e-8)
    result = np.array([favor(u.mean(1),v.mean(1)).min(),
                       score.min(0).mean(), (score.min(0) >= .5).mean(),
                       (speed.max(0)>10).mean(), (speed[-1]>speed[0]+2).mean(),
                       direction.mean(), (corridor.max((0,1)) < 10*.44704).mean()])
    if not np.isfinite(result).all() or not all(np.isfinite(a).all() for a in (u,v,corridor)):
        raise ValueError("Nonfinite wind")
    return result


def extract(day, lead, archives):
    low, route = [json.loads(z.read(f"{day}-d{lead}.json")) for z in archives]
    for r, level in ((low,925),(route,850)):
        if (r["date"] != str(day) or r["offset_days"] != int(lead)
                or r["init_utc"] != f"{day-timedelta(days=int(lead))}T12:00:00Z"
                or r["levels_hpa"] != [level]):
            raise ValueError("Forecast mismatch")
    def uv(r):
        a,b = r["leads"]
        w = (np.array([r["local_hour_leads"][h] for h in ("11","12","15")])-a)/(b-a)
        if b-a != 6 or np.any((w<0)|(w>1)):
            raise ValueError("Time mismatch")
        for axis in "uv":
            x = np.array(r["fields"][axis+"_component_of_wind"])[...,0,:]
            yield x[...,:1,:]+w[:,None]*(x[...,1:,:]-x[...,:1,:])
    return signals(*uv(low),np.hypot(*uv(route)))


def knn(x, n, y, weights, ks):
    """Use training-only scale, then apply metric weights."""
    sd = x[:n].std(0)
    z = (x-x[:n].mean(0))/np.where(sd>1e-9,sd,1)*np.sqrt(weights)
    dist = np.array([np.linalg.norm(z[:n]-p,axis=1) for p in z[n:]])
    ix = np.argsort(dist,axis=1,kind="stable")[:,:max(ks)]
    w = 1/np.maximum(np.take_along_axis(dist,ix,axis=1),1e-6)
    return {k:np.average(y[ix[:,:k]],axis=1,weights=w[:,:k]) for k in ks}


def rerank(rank, bonus):
    """Only reorder Excellent days. Keep every lower score below them."""
    return np.where(rank>=90,rank+bonus,rank)


def live_score(rank, agreement):
    """Centered wind adjustment within Excellent. Keep the original route fixed."""
    return np.where(rank>=90,np.clip(np.rint(rank+5*(agreement-.5)),90,100),rank)


def average_precision(score, truth):
    if not truth.any():
        return None
    return float(np.mean([truth[score>=s].mean() for s in score[truth]]))


def evaluate(group, lead, daily, archives):
    days = [date.fromisoformat(row[0]["date"]) for row in group]
    if days != sorted(set(days)):
        raise ValueError("Duplicate or unsorted target dates")
    wind = np.array([extract(day,lead,archives) for day in days])
    for i,day in enumerate(days):
        if day not in daily or max(daily[day].values(),default=None)!=group[i][0]["top_km"]:
            raise ValueError("Archive outcome mismatch")
    result = {}
    for year in (2025,2026):
        n = sum(d<date(year,1,1)-timedelta(days=int(lead)+2) for d in days)
        end = sum(d.year<=year for d in days)
        test = [i for i in range(n,end) if days[i].year==year]
        xs = fold(group[:end],n)
        y = np.array([r[0]["xc60"] for r in group[:n]])
        model = {lead:y, **{lead+"_"+k:x[:n] for k,x in xs.items()}}
        enrich(model,{lead:group[:n]})
        scores = {k:knn(x,n,y,1,[15])[15] for k,x in xs.items()}
        baseline, selected = [], []
        for i in test:
            r = outlook(model,lead,{k:x[i] for k,x in xs.items()},
                        {k:s[i-n] for k,s in scores.items()})
            t,f = r["triangle100"],r["free100"]
            baseline.append(t)
            selected.append(t>f or (t==f and r["route"]=="triangle"))
        rank = np.array(baseline)
        a = np.array(test)-n
        local = xs["triangle100"]
        extended = np.column_stack((local,wind[:end]))
        weights = np.ones(extended.shape[1])
        weights[[23,24,30,31]] = 3
        weights[-1] = 2
        variants = {"rank":rank, "direction":rank+5*wind[test,0],
                    "ensemble":rank+5*wind[test,1],
                    "excellent":rerank(rank,5*wind[test,1])}
        for k,z in knn(extended,n,y,weights,[7,15,25]).items():
            variants[f"weighted{k}"] = z[a]
            if k==15:
                variants["combined"] = rerank(rank,5*(wind[test,1]+z[a]))
        km = np.array([daily[days[i]].get("triangle",0) for i in test])
        for threshold in (90,95,98):
            count = int(np.sum((rank>=threshold)&selected))
            live = (live_score(rank,wind[test,1]) >= threshold) & selected
            base = (rank>=threshold) & selected
            result[f"{year}/{threshold}"] = {
                "ap":{name:[average_precision(z[selected],km[selected]>=d) for d in (100,120)]
                      for name,z in (("rank", rank), ("live", live_score(rank,wind[test,1])))},
                "live_alerts":int(live.sum()),
                "live_hits":[int(np.sum(live & (km>=d))) for d in (100,120)],
                "changed":[[str(days[test[j]]),bool(live[j]),float(km[j])]
                           for j in np.flatnonzero(live!=base)],
                "alerts":count, "events":[int((km>=d).sum()) for d in (100,120)],
                "hits":{name:expected_hits(z[selected],km[selected],count)
                        for name,z in variants.items()}}
    return result


def expected_hits(scores, km, budget):
    if budget==0:
        return [0.,0.]
    cutoff = np.sort(scores)[-budget]
    tied = scores==cutoff
    above = scores>cutoff
    weights = above+tied*((budget-above.sum())/tied.sum())
    return [float(weights[km>=d].sum()) for d in (100,120)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for k in ("out","data","archives"):
        parser.add_argument(k,type=Path)
    args = parser.parse_args()
    groups = json.loads((args.out/"rawday.json").read_text())
    daily,_ = snapshot(args.data)
    with ExitStack() as stack:
        archives = [stack.enter_context(ZipFile(args.archives/(k+".zip")))
                    for k in ("lowair","members")]
        print(json.dumps({k:evaluate(g,k,daily,archives) for k,g in groups.items()},indent=2))


if __name__ == "__main__":
    main()
