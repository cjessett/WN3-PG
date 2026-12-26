"""Private route outcome experiments. No pilot identifiers in reports or weather inputs."""
import argparse
from collections import defaultdict
from datetime import date, timedelta
import json
from pathlib import Path
import numpy as np
import lightgbm as lgb
from .labels import _snapshots, _parse, SB_LAUNCHES, TRIANGLES
from .record_labels import snapshot, ROUTES
from .record_replay import fold
from .outlook import enrich, outlook
from .wind_upgrade import knn, average_precision, expected_hits


def adjustment(km, history):
    """Shrink the pilot's historical 90th percentile toward a 100 km reference."""
    if not history:
        return km
    n = len(history)
    reference = (n*np.quantile(history,.9)+10*100)/(n+10)
    return km*np.clip(100/reference,.7,1.4)


def adjusted(rows):
    history = defaultdict(list)
    result = {}
    for day, group in sorted(rows.items()):
        targets = {}
        counts = defaultdict(list)
        for key, km in group.items():
            route, pilot = key
            value = adjustment(km,history[key]) if pilot else km
            if pilot and len(history[key])>=10:
                counts[route].append(km>np.quantile(history[key],.9))
            targets[route] = max(targets.get(route,0),value)
        for route, values in counts.items():
            targets[route+"_exceptional"] = sum(values)/(len(values)+2)
        result[day] = targets
        for key, km in group.items():
            if key[1]:
                history[key].append(km)
    return result


def pilot_labels(directory, daily):
    seen = {}
    for day, stamp, rows in _snapshots(Path(directory)):
        for row in rows:
            key, f = _parse(row,day)
            if key not in seen or stamp >= seen[key][0]:
                seen[key] = stamp,row["launch"],f
    grouped = defaultdict(dict)
    for key, (_, launch, f) in seen.items():
        day = f.local.date()
        if launch not in SB_LAUNCHES or day not in daily:
            continue
        route = "triangle" if f.route in TRIANGLES else "free"
        pilot = key.split("/",1)[0][7:].casefold() if isinstance(key,str) and key.startswith("detail:") else ""
        k = route,pilot
        grouped[day][k] = max(f.km,grouped[day].get(k,0))
    for d, group in grouped.items():
        for route, value in daily[d].items():
            if max(v for (r,_),v in group.items() if r==route) != value:
                raise ValueError("Mismatched pilot and route distances")
    return adjusted(grouped)


def fit(x,y,test,q=None):
    params = dict(objective="regression" if q is None else "quantile", verbosity=-1,
                  num_threads=1, deterministic=True, force_col_wise=True, learning_rate=.05,
                  min_data_in_leaf=max(5,len(y)//20), num_leaves=5, lambda_l2=2, seed=42)
    if q is not None:
        params["alpha"] = q
    model = lgb.train(params, lgb.Dataset(x,label=y),num_boost_round=60)
    return np.maximum(0,model.predict(test,num_threads=1))


def metrics(scores, km, budget):
    result = {}
    for name, score in scores.items():
        if not np.isfinite(score).all():
            raise ValueError("Invalid prediction")
        result[name] = dict(hits=expected_hits(score,km,budget),
                            ap=[average_precision(score,km>=t) for t in (100,120)])
    return result


def loss(y, pred, q):
    error = y-pred
    return float(np.maximum(q*error,(q-1)*error).mean())


def replay(group,lead,daily,adjusted_days,year):
    days = [date.fromisoformat(r[0]["date"]) for r in group]
    if days != sorted(set(days)):
        raise ValueError("Nonunique target dates")
    for d,row in zip(days,group):
        if max(daily[d].values(),default=None)!=row[0]["top_km"]:
            raise ValueError("Mismatched flight outcomes")
    cutoff = date(year,1,1)-timedelta(days=int(lead)+2)
    n = sum(d<cutoff for d in days)
    end = sum(d.year<=year for d in days)
    test = np.array([i for i,d in enumerate(days) if d.year==year])
    xs = fold(group[:end],n)
    y = np.array([r[0]["xc60"] for r in group[:n]])
    model = {lead:y, **{lead+"_"+k:x[:n] for k,x in xs.items()}}
    enrich(model,{lead:group[:n]})
    raw = {k:knn(x,n,y,1,[15])[15] for k,x in xs.items()}
    ranks = [outlook(model,lead,{k:x[i] for k,x in xs.items()},
                     {k:v[i-n] for k,v in raw.items()}) for i in test]
    selected = [("triangle" if r["triangle100"]>r["free100"] else
                 "free" if r["triangle100"]<r["free100"] else r["route"]) for r in ranks]
    result = {}
    for route in ROUTES:
        km = np.array([daily[d].get(route,0.) for d in days])
        present = np.array([route in daily[d] for d in days])
        pilot = np.array([adjusted_days.get(d,{}).get(route,0.) for d in days[:n]])
        rank = np.array([r[route+"100"] for r in ranks])
        mask = np.array(selected)==route
        x = xs[route+"100"]
        scores = {"baseline":rank, "adjusted":fit(x[:n],pilot,x[test]),
                  "local":fit(xs["triangle100"][:n],km[:n],xs["triangle100"][test]),
                  "synoptic":fit(xs["free100"][:n],km[:n],xs["free100"][test])}
        participation = np.array([adjusted_days.get(d,{}).get(route+"_exceptional",0.)
                                  for d in days[:n]])
        scores["participation"] = fit(x[:n],participation,x[test])
        scores["synoptic_only"] = fit(xs["free100"][:n,23:41],km[:n],xs["free100"][test,23:41])
        mean = scores["local" if route=="triangle" else "synoptic"]
        scores["pilot_knn"] = knn(x,n,pilot,1,[15])[15][test-n]
        scores["km_knn"] = knn(x,n,km[:n],1,[15])[15][test-n]
        qloss = {}
        for condition in (False,True):
            train = present[:n] if condition else np.ones(n,dtype=bool)
            valid = present[test] if condition else np.ones(len(test),dtype=bool)
            for q in (.5,.9,.95):
                key = ("conditional" if condition else "all")+str(int(q*100))
                train_y = km[:n][train]
                pred = fit(x[:n][train],train_y,x[test],q)
                scores[key] = pred
                qloss[key] = [loss(km[test][valid],p,q) for p in
                              (pred[valid],np.quantile(train_y,q))]
        # Fixed mixing weights. No evaluation-period calibration or target labels.
        blend = (mean+scores["adjusted"]+scores["all90"]+scores["conditional90"])/4
        scores["blend"] = .8*rank + .2*blend
        scores["excellent"] = np.where(rank>=90,rank+.1*blend,rank)
        result[route] = dict(n=len(test), training_flights=int(present[:n].sum()),
            days_with_route=int(present[test].sum()),events=[int((km[test]>=t).sum()) for t in (100,120)],
            losses=qloss,
            all_days_ap={name:[average_precision(score,km[test]>=t) for t in (100,120)]
                         for name,score in scores.items()})
        for cutoff_rank in (90,95):
            budget = int(((rank>=cutoff_rank)&mask).sum())
            result[route][str(cutoff_rank)] = dict(alerts=budget,
                methods=metrics({k:v[mask] for k,v in scores.items()},km[test][mask],budget))
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out",type=Path)
    p.add_argument("data",type=Path)
    args = p.parse_args()
    groups = json.loads((args.out/"rawday.json").read_text())
    daily,_ = snapshot(args.data)
    pilot = pilot_labels(args.data,daily)
    print(json.dumps({lead:{year:replay(g,lead,daily,pilot,year) for year in (2025,2026)}
                      for lead,g in groups.items()},indent=2,allow_nan=False))


if __name__ == "__main__":
    main()
