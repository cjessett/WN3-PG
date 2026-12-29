"""Private paired comparison against the actual displayed 12Z XC rating."""
import hashlib
import io
from datetime import datetime,UTC,timedelta

import numpy as np
from .labels import is_claim_final, PACIFIC
from .route_knn import weights,analogs

KEY='wn3pg/regional/route-v1.npz'
DIGEST='d3351b9fbc08ddb717de8e34a99ae04d1afb96496fd832e70e6d284ff57d4502'
NAMES=('control','route_30','enhanced_30','plain_30')


def library(bucket):
    blob=bucket.blob(KEY)
    blob.reload()
    raw=blob.download_as_bytes(if_generation_match=blob.generation)
    if hashlib.sha256(raw).hexdigest()!=DIGEST:
        raise ValueError('Unexpected route model')
    with np.load(io.BytesIO(raw),allow_pickle=False) as f:
        return blob.time_created,dict(f)


def score(m,lead,features,wn):
    def get(name):
        return m[f'{lead}_{name}']
    cols=get('cols')
    x=(np.array([features[k] for k in cols])-get('mu'))/get('sd')
    out={}
    for key in NAMES[1:]:
        variant=key.split('_')[0]
        p=analogs(get('x'),get('y'),x,weights(cols,variant),[30])[30]
        raw=(wn+p)/2
        if not 0<=raw<=1:
            raise ValueError('Bad candidate score')
        ref=get(key)
        out[key]=dict(raw=raw,pct=round(50*((ref<raw).mean()+(ref<=raw).mean())))
    return out


def record(bucket,cache,row):
    init=datetime.fromisoformat(row['init'])
    lead=row['offset']
    if init.hour!=12 or lead not in (0,1) or 'short' not in row:
        return
    if 'library' not in cache:
        cache['library']=library(bucket)
    frozen,m=cache['library']
    if (frozen>=init or str(m[f'{lead}_last'])>=str(init.date()) or
            row['target']!=str(init.date()+timedelta(days=lead))):
        return
    wn=max(row['scores'][k] for k in ('triangle100','free100'))
    scores=score(m,lead,cache['weather'][row['target']],wn)
    public=row['public']
    pct=row['short']['fields'].get('hybrid',max(public['triangle100'],public['free100']))
    scores['control']=dict(pct=pct)
    issued=datetime.now(UTC)
    if init<=issued<min(datetime.fromisoformat(row['cutoff']),init+timedelta(hours=6)):
        row['route_trial']=dict(model=DIGEST,issued=issued.isoformat(),scores=scores)


def metrics(pairs):
    y=np.array([label['xc60'] for label,_ in pairs])
    result={}
    for key in NAMES:
        x=np.array([scores[key]['pct'] for _,scores in pairs])
        alerts=x>=90
        ap=float(np.mean([y[x>=s].mean() for s in x[y==1]])) if y.sum() else None
        result[key]=dict(ap=ap,alerts=int(alerts.sum()),hits=int(y[alerts].sum()),
                         **{t:sum(int(l[t]) for (l,_),flag in zip(pairs,alerts) if flag)
                            for t in ('triangle100','triangle120')})
    return dict(days=len(y),events=int(y.sum()),scores=result,
                **{t:sum(int(l[t]) for l,_ in pairs) for t in ('triangle100','triangle120')})


def weekly(bucket,rows,labels,now):
    frozen,_=library(bucket)
    by_init={(r['init'],r['offset']):r for r in rows if r.get('offset') in (0,1)}
    out={}
    for lead in (0,1):
        init=frozen.astimezone(UTC).replace(hour=12,minute=0,second=0,microsecond=0)
        if init<=frozen:
            init+=timedelta(days=1)
        eligible=available=0
        pairs=[]
        while init+timedelta(hours=6)<=now:
            day=init.date()+timedelta(days=lead)
            d=str(day)
            if not 6<=day.month<=9 and not 6<=init.month<=9:
                eligible+=1
                row=by_init.get((init.isoformat(),lead),{})
                trial=row.get('route_trial',{})
                if (trial.get('model')==DIGEST and row.get('target')==d and
                        init<=datetime.fromisoformat(trial['issued'])<
                        min(init+timedelta(hours=6),datetime.fromisoformat(row['cutoff']))):
                    available+=1
                    if (d in labels and is_claim_final(labels[d],d,now)
                            and d in (published(bucket,init) or [])):
                        pairs.append((labels[d],trial['scores']))
            init+=timedelta(days=1)
        result=metrics(pairs)
        enough=(result['days']>=30 and result['events']>=5 and available>=.95*eligible)
        out[str(lead)]=dict(eligible=eligible,available=available,review=enough,**result)
    return out


def published(bucket,init):
    import json
    from .daily import cycle_path
    blob=bucket.blob(cycle_path(init)+'/published.json')
    return json.loads(blob.download_as_bytes()) if blob.exists() else None


LIVE={'0':'route_30','1':'plain_30'}


def review(previous,report):
    """Latch rollback independently after two losing reviews with new labels."""
    state={}
    for lead,key in LIVE.items():
        prior=previous.get(lead,{})
        item=report.get(lead)
        if prior.get('blocked') or not item or item['days']<=prior.get('days',0):
            state[lead]=prior
            continue
        scores=item['scores']
        baseline=scores['control']['ap']
        current=scores[key]['ap']
        losing=(item['review'] and baseline is not None and current is not None
                and current<.95*baseline)
        count=prior.get('losses',0)+1 if losing else 0
        state[lead]=dict(days=item['days'],losses=count,blocked=count>=2)
    return state


def serve(bucket,cache,row):
    """Overlay only the XC percentile after recording the original control."""
    from .learning import read
    trial=row.get('route_trial')
    lead=str(row['offset'])
    if (not trial or trial.get('model')!=DIGEST or lead not in LIVE or
            row.get('served',row['model'])!=row['model']):
        return
    if 'release' not in cache:
        cache['release']=read(bucket)[1]
    state=cache['release']
    if state.get('paused') or state.get('route_guard',{}).get(lead,{}).get('blocked'):
        return
    key=LIVE[lead]
    pct=trial['scores'][key]['pct']
    if type(pct) is not int or not 0<=pct<=100:
        raise ValueError('Invalid short-range percentile')
    if datetime.now(UTC)>=datetime.fromisoformat(row['cutoff']):
        return
    row['short']['fields']['hybrid']=pct
    trial['selected']=key
    print('XC selected',row['target'],key,pct,flush=True)
