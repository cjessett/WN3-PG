"""Paired 12Z development gate. Review only, no production write path."""
from datetime import datetime
import numpy as np

POLICY = "xc90-paired-v1"


def stats(rows, field):
    n = len(rows)
    result = {"days":n}
    for route in ("triangle","free"):
        hit = miss = false = 0
        for row in rows:
            p = row[field]
            t,f = p["triangle100"],p["free100"]
            pick = "triangle" if t>f else "free" if f>t else p["route"]
            called = max(t,f)>=90 and pick==route
            event = bool(row["label"][route+"100"])
            hit += int(called and event)
            miss += int(not called and event)
            false += int(called and not event)
        result[route] = dict(events=hit+miss,hits=hit,missed=miss,false_alerts=false,
                             precision=hit/(hit+false) if hit+false else None,
                             recall=hit/(hit+miss) if hit+miss else None)
    errors, correct, ranked = [], [], []
    for row in rows:
        p,y = row[field],row["label"]
        if y.get("launch_p10_min") is not None and p.get("launch"):
            errors.append(abs(p["launch"][0]-y["launch_p10_min"]))
        t,f = p["triangle100"],p["free100"]
        if y["xc60"]:
            correct.append(("triangle" if t>f else "free" if f>t else p["route"]) ==
                           ("triangle" if y["top_triangle"] else "free"))
        ranked.append((max(t,f),y["xc60"]))
    positives = [s for s,y in ranked if y]
    result.update(launch_n=len(errors),launch_mae=sum(errors)/len(errors) if errors else None,
                  route_accuracy=sum(correct)/len(correct) if correct else None,
                  xc60_ap=float(np.mean([sum(y for s,y in ranked if s>=v)/sum(s>=v for s,_ in ranked)
                                        for v in positives])) if positives else None)
    return result


def paired_gain(rows, route):
    """Resample paired event dates within one cycle/lead, never pooled horizons."""
    differences = []
    for row in rows:
        if row["label"][route+"100"]:
            differences.append(stats([row],"candidate")[route]["hits"]-
                               stats([row],"base")[route]["hits"])
    if not differences:
        return None
    rng = np.random.default_rng(2026)
    sample = rng.choice(differences,size=(2000,len(differences)))
    return np.quantile(sample.mean(axis=1),[.025,.975]).tolist()


def review(results, missing):
    reasons = set()
    if missing or not results:
        reasons.add("missing comparisons")
    for group in results.values():
        a,b = group["covered"]["base"],group["covered"]["candidate"]
        for name in ("triangle","free"):
            lo = group["gain"][name]
            if a[name]["events"]<10 or lo is None:
                reasons.add("insufficient events")
            elif lo[0]<=0:
                reasons.add("uncertain recall gain")
            if a[name]["precision"] is None or b[name]["precision"] is None:
                reasons.add("undefined precision")
            elif b[name]["precision"]<a[name]["precision"]:
                reasons.add("precision loss")
        for k in ("xc60_ap","route_accuracy"):
            if a[k] is None or b[k] is None or b[k]<a[k]:
                reasons.add(k+" missing or worse")
        if (a["launch_mae"] is None or b["launch_mae"] is None
                or b["launch_n"]<a["launch_n"] or b["launch_mae"]>a["launch_mae"]):
            reasons.add("launch missing or worse")
    return sorted(reasons)


def report(records, labels, meta):
    frozen = datetime.fromisoformat(meta["frozen"])
    groups, seen = {},set()
    paired_dates = []
    missing = 0
    for r in records:
        init = datetime.fromisoformat(r["init"])
        if init<=frozen or init.hour!=12:
            continue
        pair = r.get("challenger",{})
        key = r["target"],r["offset"]
        if key in seen:
            raise ValueError("Duplicate target and lead")
        seen.add(key)
        paired_dates.append(r["target"])
        if (pair.get("id")!=meta["candidate"] or r["model"]!=meta["model"]
                or r.get("extension")!=meta["extension"] or r["target"] not in labels
                or not all(init<=datetime.fromisoformat(t)<datetime.fromisoformat(r["cutoff"])
                           for t in (pair["issued"],r["issued_utc"]))):
            missing+=1
            continue
        name = f'12Z/d{r["offset"]}/'+("blend" if "components" in r else "direct")
        groups.setdefault(name,[]).append(dict(label=labels[r["target"]],base=r["public"],
                                                candidate=pair["forecast"]))
    results = {}
    for name, rows in groups.items():
        flights = [r for r in rows if r["label"]["has_flight"]]
        results[name] = {kind:{side:stats(sample,side) for side in ("base","candidate")}
                         for kind,sample in (("covered",rows),("flights",flights))}
        results[name]["gain"] = {r:paired_gain(rows,r) for r in ("triangle","free")}
    reasons = review(results,missing)
    return dict(policy=POLICY,decision="hold",candidate=meta["candidate"],model=meta["model"],
                blockers=reasons,
                latest_paired=max(paired_dates,default=None),missing=missing,groups=results,reason="Private evaluation only")
