"""Weekly HRRR builds and prospective comparisons. Only aggregate scores leave GCS."""
from datetime import datetime, timedelta, UTC
from hashlib import sha256
import json
from pathlib import Path

import numpy as np

from . import retrain, route_shadow
from .labels import is_claim_final

ROOT = retrain.ROOT + '/automatic/hrrr/'
BASE = 'baseline'
FIELDS = {'knn': 'hybrid', 'launch': 'hrrrLaunch'}


def build(kind, lead, examples, lib, launch):
    if kind == 'knn':
        cols = lib[lead+'_cols'].tolist()
    else:
        cols = launch['columns']
        examples = [e for e in examples if e[1]['launch_p10_min'] is not None]
    info = dict(count=len(examples), latest=examples[-1][0]['target'] if examples else None,
                flight=max((r['target'] for r,y in examples if y['has_flight']), default=None))
    if len(examples) < (30 if kind == 'launch' else 15):
        return info, None
    x = np.asarray([[r['hrrr']['weather'][k] for k in cols] for r,_ in examples])
    if not np.isfinite(x).all():
        raise ValueError('Invalid HRRR training features')
    model = dict(kind=kind, lead=lead, cols=cols, last=info['latest'])
    if kind == 'knn':
        # Keep the original scaling and percentile reference fixed across releases.
        model.update(x=((x-lib[lead+'_mu'])/lib[lead+'_sd']).tolist(),
                     y=[y['xc60'] for _,y in examples], base=route_shadow.DIGEST)
    else:
        from sklearn.ensemble import GradientBoostingRegressor
        errors = [y['launch_p10_min']-r['short']['raw']['hrrrLaunch'] for r,y in examples]
        fit = GradientBoostingRegressor(loss='absolute_error', n_estimators=60, max_depth=2,
                min_samples_leaf=10, learning_rate=.04, random_state=42).fit(x, errors)
        model.update(initial=float(fit.init_.constant_.item()), rate=fit.learning_rate,
                     trees=[list(zip(t.feature.tolist(), t.threshold.tolist(),
                                     t.children_left.tolist(), t.children_right.tolist(),
                                     t.value.ravel().tolist()))
                            for t in (e.tree_ for e in fit.estimators_[:,0])])
    return info, retrain.encode(model)


def estimate(bucket, version, kind, lead, row, weather, lib, baseline):
    if version == BASE:
        return baseline
    raw = bucket.blob(ROOT+version+'.json').download_as_bytes()
    if sha256(raw).hexdigest() != version:
        raise ValueError('HRRR artifact mismatch')
    model = json.loads(raw)
    if (model['kind'] != kind or model['lead'] != lead or
            model['last'] >= row['init'][:10]):
        raise ValueError('Invalid HRRR artifact for cycle')
    if kind == 'launch':
        from .short import predict
        correction = predict(model, np.array([weather[k] for k in model['cols']], np.float32))
        return int(np.clip(baseline + 5*round(correction/5), 0, 1435))
    if model['base'] != route_shadow.DIGEST or model['cols'] != lib[lead+'_cols'].tolist():
        raise ValueError('KNN library changed')
    expanded = dict(lib)
    for key in ('x','y'):
        expanded[lead+'_'+key] = np.concatenate((lib[lead+'_'+key], model[key]))
    wn = max(row['scores'][k] for k in ('triangle100','free100'))
    return route_shadow.score(expanded, lead, weather, wn)[route_shadow.LIVE[lead]]['pct']


def issue(bucket, cache, row):
    init = datetime.fromisoformat(row['init'])
    lead = str(row['offset'])
    if init.hour != 12 or lead not in ('0','1') or 'short' not in row:
        return
    weather = {k:float(v) for k,v in cache['weather'][row['target']].items()}
    if not np.isfinite(list(weather.values())).all():
        return
    state = cache.get('release')
    if state is None:
        from .learning import read
        state = cache['release'] = read(bucket)[1]
    if state.get('paused'):
        return
    fields = row['short']['fields']
    updates = {}
    audit = {}
    for kind, field in FIELDS.items():
        if kind == 'knn' and (row.get('route_trial',{}).get('selected') != route_shadow.LIVE[lead]
                              or state.get('route_guard',{}).get(lead,{}).get('blocked')):
            continue
        slot = state.get('hrrr',{}).get(kind+lead,{})
        values = {BASE:fields[field]}
        active = slot.get('active', BASE)
        for role in ('active','candidate','previous'):
            version = slot.get(role)
            if not version or version in values or slot[role+'_at'] >= init.isoformat():
                continue
            try:
                values[version] = estimate(bucket, version, kind, lead, row, weather,
                                           cache.get('library',(None,None))[1], fields[field])
            except Exception as exc:
                print('HRRR fallback', kind, lead, role, type(exc).__name__)
        served = active if active in values else BASE
        updates[field] = values[served]
        audit[kind] = dict(served=served, values=values)
    issued = datetime.now(UTC)
    if init <= issued < min(init+timedelta(hours=6),datetime.fromisoformat(row['cutoff'])):
        row['hrrr'] = dict(weather=weather, issued=issued.isoformat(), models=audit)
        fields.update(updates)


def compare(kind, examples, slot, role):
    active = slot.get('active',BASE)
    pairs = []
    eligible = 0
    for row,label in examples:
        audit = row['hrrr']['models'].get(kind,{})
        if (role not in slot or not audit or
                row['init'] <= max(slot.get('active_at',''),slot[role+'_at'])):
            continue
        if kind == 'launch' and label['launch_p10_min'] is None:
            continue
        eligible += 1
        if audit['served'] != active or slot[role] not in audit['values']:
            continue
        pairs.append((label, audit['values'][active], audit['values'][slot[role]]))
    stats = dict(days=len(pairs), eligible=eligible, ready=False, wins=False)
    if not pairs:
        return stats
    labels,a,b = zip(*pairs)
    a,b = np.array(a),np.array(b)
    if kind == 'launch':
        truth = np.array([y['launch_p10_min'] for y in labels])
        old,new = [float(np.abs(v-truth).mean()) for v in (a,b)]
        ready = len(pairs)>=30
        wins = new <= old-2
    else:
        y = np.array([l['xc60'] for l in labels])
        stats['events'] = int(y.sum())
        if not y.sum():
            return stats
        old,new = [float(np.mean([y[v>=s].mean() for s in v[y==1]])) for v in (a,b)]
        ready = len(pairs)>=30 and y.sum()>=5 and (1-y).sum()>=5
        def hits(v, key):
            return sum(l[key] for l,p in zip(labels,v) if p>=90)
        wins = (new > old*1.02 and all(hits(b,k)>=hits(a,k) for k in
                ('xc60','triangle100','triangle120','free100','free120'))
                and ((b>=90)&(y==0)).sum() <= ((a>=90)&(y==0)).sum())
    ready = ready and len(pairs)>=.95*eligible
    stats.update(current=old, challenger=new, ready=bool(ready), wins=bool(ready and wins))
    return stats


def review(slot, kind, examples, version, stamp):
    trial = compare(kind,examples,slot,'candidate')
    prior = compare(kind,examples,slot,'previous')
    decision = 'collecting'
    if prior['days'] > slot.get('reviewed',0):
        slot['reviewed'] = prior['days']
        slot['losses'] = slot.get('losses',0)+1 if prior['wins'] else 0
    if slot.get('losses',0)>=2:
        previous = slot['previous']
        slot.clear()
        slot.update(active=previous,active_at=stamp,blocked=True)
        decision = 'rollback'
    elif slot.get('blocked'):
        decision = 'paused'
    elif trial['ready']:
        candidate = slot.pop('candidate')
        slot.pop('candidate_at')
        decision = 'hold'
        if trial['wins']:
            slot.update(previous=slot.get('active',BASE),previous_at=stamp,
                        active=candidate,active_at=stamp,losses=0,reviewed=0)
            decision = 'promote'
    if (version and not slot.get('blocked') and 'candidate' not in slot and
            version != slot.get('active') and version != slot.get('tested')):
        slot.update(candidate=version,candidate_at=stamp,tested=version)
    return dict(decision=decision, trial=trial, prior=prior, pending=bool(slot.get('candidate')))


def weekly(bucket, rows, labels, now, state, guards):
    _,lib = route_shadow.library(bucket)
    launch = json.loads(Path(__file__).with_name('short.json').read_text())
    slots = {k:dict(v) for k,v in state.items()}
    report = {}
    published = {}
    for lead in ('0','1'):
        days = {}
        for row in rows:
            if row.get('offset') != int(lead) or 'hrrr' not in row:
                continue
            init = datetime.fromisoformat(row['init'])
            d = row['target']
            issued = datetime.fromisoformat(row['hrrr']['issued'])
            if (init.hour!=12 or d!=str(init.date()+timedelta(days=int(lead))) or
                    d<=str(lib[lead+'_last']) or 6<=init.month<=9 or
                    not init<=issued<min(init+timedelta(hours=6),datetime.fromisoformat(row['cutoff'])) or
                    d not in labels or not is_claim_final(labels[d],d,now)):
                continue
            if init not in published:
                published[init] = route_shadow.published(bucket,init) or []
            if d in published[init]:
                if d in days:
                    raise ValueError('Duplicate HRRR target')
                days[d] = (row, labels[d])
        examples = [days[d] for d in sorted(days)]
        for kind in FIELDS:
            name = kind+lead
            slot = slots.setdefault(name,{})
            if kind=='knn' and guards.get(lead,{}).get('blocked'):
                report[name] = dict(decision='guard blocked')
                continue
            info,raw = build(kind,lead,examples,lib,launch[lead])
            version = None
            if raw:
                version = sha256(raw).hexdigest()
                retrain.save_once(bucket,ROOT+version+'.json',raw)
            report[name] = dict(info,**review(slot,kind,examples,version,datetime.now(UTC).isoformat()))
    return slots,report
