"""One generation-checked release state, independent decisions by 12Z lead."""
from datetime import UTC, datetime, timedelta
import json
from . import promotion, retrain
from .labels import PACIFIC, CLAIM_FINAL_DAYS, is_claim_final

ROOT = retrain.ROOT + "/automatic"
STATE = ROOT + "/state.json"
POLICY = "12z-xc90-v1"


def read(bucket):
    blob = bucket.blob(STATE)
    if not blob.exists():
        return 0, {}
    blob.reload()
    generation = int(blob.generation)
    return generation, json.loads(blob.download_as_bytes(if_generation_match=generation))


def write(bucket, generation, state):
    bucket.blob(STATE).upload_from_string(retrain.encode(state), if_generation_match=generation)


def bundle(bucket, key):
    raw = bucket.blob(f"{retrain.ROOT}/models/{key}.npz").download_as_bytes()
    return retrain.unpack(raw,key)


def pin(bucket, init, base, extension):
    if init.hour != 12:
        return {}
    path = f"{ROOT}/cycles/{init.date()}.json"
    blob = bucket.blob(path)
    if not blob.exists():
        _, state = read(bucket)
        try:
            retrain.save_once(bucket,path,retrain.encode({k:v for k,v in state.items() if k!="receipt"}))
        except Exception:
            if not blob.exists():
                raise
    state = json.loads(blob.download_as_bytes())
    if (state.get("model")!=base or state.get("extension")!=extension
            or state.get("policy")!=POLICY):
        return {}
    return state.get("leads",{})


def apply(bucket, cache, slots, row):
    """Only replace the public score with an already promoted version."""
    slot = slots.get(str(row["offset"]),{})
    def score(key):
        if key not in cache:
            cache[key] = bundle(bucket,key)
        return retrain.predict(cache[key],row)
    row["served"] = row["model"]
    for key in (slot.get("active"),slot.get("previous")):
        if not key:
            break
        try:
            prediction = score(key)
        except Exception as exc:
            print("Rejected serving artifact",type(exc).__name__)
            continue
        row["base_public"] = row["public"]
        row["public"] = prediction
        row["served"] = key
        break
    candidate = slot.get("candidate")
    if candidate and datetime.fromisoformat(slot["frozen"]) < datetime.fromisoformat(row["init"]) and row["served"]==slot.get("active",row["model"]):
        try:
            prediction = score(candidate)
            issued = datetime.now(UTC)
            if issued < datetime.fromisoformat(row["cutoff"]):
                row["challenger"] = dict(id=candidate,issued=issued.isoformat(),forecast=prediction)
        except Exception as exc:
            print("Rejected shadow artifact",type(exc).__name__)


    # Track the update strategy separately from the fixed release candidate.
    weekly = slot.get("weekly")
    if weekly and row["served"] == slot.get("active",row["model"]):
        try:
            frozen = slot["weekly_frozen"]
            init = datetime.fromisoformat(row["init"])
            if init.hour != 12 or datetime.fromisoformat(frozen) >= init:
                return
            shadow = row.get("challenger",{})
            prediction = shadow["forecast"] if shadow.get("id")==weekly else score(weekly)
            issued = datetime.now(UTC)
            if init <= issued < datetime.fromisoformat(row["cutoff"]):
                row["weekly"] = dict(id=weekly,frozen=frozen,issued=issued.isoformat(),
                                     forecast=prediction)
        except Exception as exc:
            print("Weekly comparison unavailable",type(exc).__name__)


def weekly_metrics(rows, labels, now, base, extension):
    """Score the sequence of weekly versions against what actually went live."""
    groups = {}
    for row in rows:
        pair = row.get("weekly")
        day = row["target"]
        if not pair or retrain.eligible(row,now,base,extension) or day not in labels:
            continue
        init = datetime.fromisoformat(row["init"])
        issued = datetime.fromisoformat(pair["issued"])
        if not (datetime.fromisoformat(pair["frozen"]) < init <= issued <= now
                and issued < datetime.fromisoformat(row["cutoff"])):
            continue
        age = (now.astimezone(PACIFIC).date()-datetime.fromisoformat(day).date()).days
        if age >= CLAIM_FINAL_DAYS+1 and not is_claim_final(labels[day],day,now):
            continue
        phase = "final" if age >= CLAIM_FINAL_DAYS+1 else "preliminary"
        sample = groups.setdefault(str(row["offset"]),{}).setdefault(phase,{})
        if day in sample:
            raise ValueError("Duplicate weekly forecast")
        sample[day] = dict(label=labels[day],base=row["public"],weekly=pair["forecast"])
    return {lead:{phase:{side:promotion.stats(list(sample.values()),side)
                         for side in ("base","weekly")} for phase,sample in phases.items()}
            for lead,phases in groups.items()}


def evaluate(rows, labels, now, lead, slot, base, extension):
    frozen = datetime.fromisoformat(slot["frozen"])
    # Adjacent UTC or local source buckets each need a successful day-15 read.
    # Keep the most recent dates provisional; do not silently skip older gaps.
    last = now.astimezone(PACIFIC).date()-timedelta(days=CLAIM_FINAL_DAYS+1)
    init = frozen.replace(hour=12,minute=0,second=0,microsecond=0)
    if init<=frozen:
        init += timedelta(days=1)
    expected = set()
    while init.date()+timedelta(days=lead)<=last:
        target = init.date()+timedelta(days=lead)
        if target.month not in (6,7,8,9):
            expected.add(str(target))
        init += timedelta(days=1)
    matched = []
    for r in rows:
        if r["offset"]!=lead or r["target"] not in expected:
            continue
        if (retrain.eligible(r,now,base,extension) is not None
                or r.get("served")!=slot.get("active",base)):
            continue
        matched.append(r)
    unfinalized = sorted(d for d in expected if not is_claim_final(labels.get(d,{}),d,now))
    final_labels = {d: labels[d] for d in expected if d not in unfinalized}
    meta = dict(slot,model=base,extension=extension)
    result = promotion.report(matched,final_labels,meta)
    result["missing"] += len(expected)-len(matched)
    blockers = promotion.review(result["groups"],result["missing"])
    if unfinalized:
        blockers.append("missing finalized claim-window labels")
    for route in ("triangle","free"):
        if not matched or any(route+"120" not in final_labels.get(r["target"],{}) for r in matched):
            blockers.append("missing 120 km labels")
            break
    else:
        extended = {d:dict(y,triangle100=y["triangle120"],free100=y["free120"])
                    for d,y in final_labels.items() if "free120" in y and "triangle120" in y}
        audit = promotion.report(matched,extended,meta)
        result["long_flights"] = audit["groups"]
        for group in audit["groups"].values():
            for route in ("triangle","free"):
                a,b = (group["covered"][k][route] for k in ("base","candidate"))
                if not a["events"]:
                    blockers.append(route+" missing 120 km events")
                elif b["hits"] < a["hits"] or (a["precision"] or 0) > (b["precision"] or 0):
                    blockers.append(route+" 120 km regression")
    result.update(expected=len(expected),blockers=blockers,
                  unfinalized_labels=unfinalized,label_policy="claim-day15-plus-neighbor-v1",
                  finalized_checks={d:[y["claim_final_checked_ms"],y["claim_final_next_checked_ms"]]
                                    for d,y in sorted(final_labels.items())},
                  incumbent=slot.get("active",base),decision="hold" if blockers else "promote",
                  reason=", ".join(blockers) if blockers else "Paired gate passed")
    # Reporting only. Never feed provisional labels to the release gate.
    recent = [r for r in rows if r["offset"]==lead and r["target"]>str(last)
              and r.get("served")==slot.get("active",base)
              and retrain.eligible(r,now,base,extension) is None]
    preview = promotion.report(recent,labels,meta)
    result["preliminary"] = preview["groups"]
    result["latest_preliminary"] = preview["latest_paired"]
    return result


def advance(bucket, rows, labels, now, info, latest):
    generation,state = read(bucket)
    if state.get("run","") >= info["run"]:
        if state["run"]==info["run"]:
            return state["receipt"]
        raise ValueError("Stale evaluation")
    identity = dict(model=info["model"],extension=info["extension"],policy=POLICY)
    reset = state and any(state.get(k)!=v for k,v in identity.items())
    if reset:
        info["reset"] = "Frozen base, extension or policy changed. Start fresh comparisons."
    if state.get("paused"):
        raise ValueError("Automatic releases paused")
    leads = {} if reset else state.get("leads",{})
    decisions = {}
    changed = []
    staged = info.get("candidate")
    if staged:
        bundle(bucket,staged)
    for o in range(8):
        slot = leads.setdefault(str(o),{})
        if slot.get("candidate"):
            result = evaluate(rows,labels,now,o,slot,info["model"],info["extension"])
            decisions[str(o)] = result
            if result["decision"]=="promote":
                key = slot["candidate"]
                candidate = bundle(bucket,key)
                sample = next(r for r in rows if r["offset"]==o and
                              r.get("challenger",{}).get("id")==key)
                if retrain.predict(candidate,sample)!=sample["challenger"]["forecast"]:
                    raise ValueError("Candidate smoke replay failed")
                slot["previous"] = slot.get("active")
                slot["active"] = key
                changed.append(o)
            elif result["unfinalized_labels"]:
                # Source may still be reconciling old claims. Keep the same frozen
                # comparison until it has real labels; never omit pending dates.
                continue
            elif (not result["missing"] and (not result["expected"]
                  or "insufficient events" in result["blockers"]
                  or any("missing 120 km events" in b for b in result["blockers"]))):
                continue
            # Replace a failed or gapped challenge. It cannot earn a release by losing dates.
            slot.pop("candidate")
            slot.pop("frozen")
        supported = str(o) in latest or (
            o in (2,4,6) and str(o-1) in latest and str(o+1) in latest)
        if staged and staged!=slot.get("active") and supported:
            slot.update(candidate=staged,frozen=datetime.now(UTC).isoformat())
    # Refresh even when the fixed challenger is held for insufficient events.
    # Never switch public models on the strength of this diagnostic.
    if staged:
        frozen = datetime.now(UTC).isoformat()
        for lead,slot in leads.items():
            o = int(lead)
            if lead in latest or (o in (2,4,6) and str(o-1) in latest and str(o+1) in latest):
                slot.update(weekly=staged,weekly_frozen=frozen)
    try:
        info["weekly_metrics"] = weekly_metrics(rows,labels,now,info["model"],info["extension"])
    except (ValueError,KeyError,TypeError) as exc:
        info["weekly_error"] = type(exc).__name__
    info.update(decision="promote" if changed else "hold",promoted=changed,
                comparisons=decisions,policy=POLICY)
    new = dict(identity,leads=leads,run=info["run"],receipt=info)
    if 'route_trial' in info or 'route_guard' in state:
        from .route_shadow import review
        new['route_guard']=review(state.get('route_guard',{}),info.get('route_trial',{}))
        info['route_guard']=new['route_guard']
    if not reset and 'hrrr' in state:
        new['hrrr'] = state['hrrr']
    if info.get('route_live'):
        try:
            from .short_learning import weekly
            new['hrrr'],info['hrrr'] = weekly(bucket,rows,labels,now,
                                              new.get('hrrr',{}),new.get('route_guard',{}))
        except Exception as exc:
            info['hrrr_error'] = type(exc).__name__
            print('HRRR weekly update unavailable',type(exc).__name__)
    if state:
        retrain.save_once(bucket,f"{ROOT}/history/{generation}.json",retrain.encode(state))
    write(bucket,generation,new)
    return info


def rollback(bucket, lead, expected):
    generation,state = read(bucket)
    if generation!=expected:
        raise ValueError("Stale rollback")
    slot = state["leads"][str(lead)]
    if not slot.get("active"):
        raise ValueError("Already serving base")
    retrain.save_once(bucket,f"{ROOT}/history/{generation}.json",retrain.encode(state))
    previous = slot.get("previous")
    if previous:
        bundle(bucket,previous)
    slot.clear()
    if previous:
        slot["active"] = previous
    state["paused"] = True
    write(bucket,generation,state)


if __name__=="__main__":
    import argparse
    from .cloud_cache import bucket
    p = argparse.ArgumentParser()
    p.add_argument("--rollback",type=int,choices=range(8),required=True)
    p.add_argument("--generation",type=int,required=True)
    args=p.parse_args()
    rollback(bucket(),args.rollback,args.generation)
