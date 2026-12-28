"""Weekly private regional analogs. Never write WN3 models or public forecasts."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, UTC, timedelta
import json

import numpy as np

from . import retrain
from .daily import PREFIX
from .labels import is_claim_final, PACIFIC
from .outlook import nearest
from .regional_features import vectors

ROOT='wn3pg/regional/v1'
TRIAL=ROOT+'/shadow-1'
MIN_DAYS=30


def read(bucket,name):
    obj=bucket.blob(name)
    return json.loads(obj.download_as_bytes()) if obj.exists() else None


def features(runs,lead):
    init=datetime.fromisoformat(runs['rrfs']['init'])
    if init.utcoffset()!=timedelta(0) or init.time().isoformat()!='12:00:00':
        raise ValueError('Expected 12Z')
    target=str(init.date()+timedelta(days=lead))
    result=[]
    for model in (('hrrr','rrfs') if lead<2 else ('rrfs',)):
        run=runs[model]
        if run['model']!=model or run['init']!=init.isoformat():
            raise ValueError('Mixed regional cycles')
        result.extend(vectors(run,target)[1])
    if len(result)!=(80 if lead<2 else 40) or not np.isfinite(result).all():
        raise ValueError('Bad regional vector')
    return target,list(map(float,result))


def fit(examples):
    examples=sorted(examples)
    days=[d for d,_,_ in examples]
    if len(days)!=len(set(days)):
        raise ValueError('Duplicate regional training day')
    y=[label for _,_,label in examples]
    if len(y)<MIN_DAYS or min(sum(y),len(y)-sum(y))<3:
        return None
    return dict(x=[x for _,x,_ in examples],y=y,last=days[-1])


def score(model,x,row,frozen,issued):
    init=datetime.fromisoformat(row['init'])
    if not (datetime.fromisoformat(frozen)<init<=datetime.fromisoformat(row['issued_utc'])<=issued
            <min(init+timedelta(hours=6),datetime.fromisoformat(row['cutoff']))):
        return None
    if model['last']>=str(init.date()) or 'components' in row:
        return None
    ix,w=nearest(np.asarray(model['x']),np.asarray(x))
    regional=float(np.average(np.asarray(model['y'])[ix],weights=w))
    raw=max(row['scores'][k] for k in ('triangle100','free100'))
    public=max(row['public'][k] for k in ('triangle100','free100'))
    return dict(target=row['target'],init=row['init'],issued=issued.isoformat(),frozen=frozen,
                public=public,raw=raw,regional=regional,hybrid=(raw+regional)/2)


def issue(bucket,now):
    if not 15<=now.hour<18:
        return
    day=now.date()
    sunday=day-timedelta(days=day.isoweekday()%7)
    for week in (sunday,sunday-timedelta(days=7)):
        build=read(bucket,f'{TRIAL}/builds/weekly-{week}.json')
        if build and datetime.fromisoformat(build['frozen'])<now.replace(hour=12,minute=0,second=0,microsecond=0):
            break
    else:
        return
    if not build['models']:
        return
    runs={m:read(bucket,f'{ROOT}/{m}/{day}.json') for m in ('hrrr','rrfs')}
    for key,model in build['models'].items():
        lead=int(key)
        dest=f'{TRIAL}/pairs/{day}/d{lead}.json'
        if bucket.blob(dest).exists() or not runs['rrfs'] or (lead<2 and not runs['hrrr']):
            continue
        row=read(bucket,f'{PREFIX}/{day}/d{lead}.json')
        target,x=features(runs,lead)
        if (not row or row['offset']!=lead or row['init']!=runs['rrfs']['init']
                or row['init'][:10]!=str(day) or row['target']!=target):
            continue
        pair=score(model,x,row,build['frozen'],datetime.now(UTC))
        if pair:
            retrain.save_once(bucket,dest,retrain.encode(pair))


def precision(pairs,labels):
    y=np.array([labels[p['target']]['xc60'] for p in pairs])
    out={'days':len(pairs),'events':int(y.sum())}
    for key in ('public','raw','regional','hybrid'):
        scores=np.array([p[key] for p in pairs])
        out[key]=float(np.mean([y[scores>=v].mean() for v in scores[y==1]])) if 0<sum(y)<len(y) else None
    return out


def weekly(bucket,labels,now,run):
    # One snapshot per Sunday. Only aggregate results enter the WN3 receipt.
    sources={}
    for m in ('hrrr','rrfs'):
        for b in bucket.list_blobs(prefix=f'{ROOT}/{m}/'):
            if b.name.endswith('.json'):
                sources.setdefault(b.name.split('/')[-1][:-5],{})[m]=b
    def get(item):
        day,refs=item
        runs={m:json.loads(b.download_as_bytes()) for m,b in refs.items()}
        if any(r['init'][:10]!=day for r in runs.values()):
            raise ValueError('Regional cycle path mismatch')
        return runs
    groups={str(i):[] for i in range(4)}
    pairs={k:[] for k in groups}
    cutoff=str(now.astimezone(PACIFIC).date()-timedelta(days=16))
    with ThreadPoolExecutor(6) as pool:
        for runs in pool.map(get,[(d,v) for d,v in sources.items() if 'rrfs' in v]):
            for k,samples in groups.items():
                if int(k)<2 and 'hrrr' not in runs:
                    continue
                d,x=features(runs,int(k))
                if d<=cutoff and d in labels and not '06'<=d[5:7]<='09':
                    samples.append((d,x,labels[d]['xc60']))
        def load_pair(b):
            return b.name,json.loads(b.download_as_bytes())
        for path,pair in pool.map(load_pair,bucket.list_blobs(prefix=TRIAL+'/pairs/')):
            lead=int(path.split('/')[-1][1])
            init=datetime.fromisoformat(pair['init'])
            d=pair['target']
            if (d!=str(init.date()+timedelta(days=lead)) or
                path!=f'{TRIAL}/pairs/{init.date()}/d{lead}.json' or
                not datetime.fromisoformat(pair['frozen'])<init<=datetime.fromisoformat(pair['issued'])<init+timedelta(hours=6)):
                raise ValueError('Invalid shadow pairing')
            if d in labels and is_claim_final(labels[d],d,now):
                pairs[str(lead)].append(pair)
    models={k:m for k,examples in groups.items() if (m:=fit(examples))}
    path=f'{TRIAL}/builds/{run}.json'
    if not bucket.blob(path).exists():
        retrain.save_once(bucket,path,retrain.encode(dict(frozen=datetime.now(UTC).isoformat(),models=models)))
    else:
        models=read(bucket,path)['models']
    return {k:dict(training=len(v),ready=k in models,**precision(pairs[k],labels))
            for k,v in groups.items()}
