"""Exploratory same-date pilot weighting. No production writes."""
import argparse
import json
from datetime import date,timedelta
from pathlib import Path

import numpy as np
from sklearn.preprocessing import StandardScaler
from sklearn.neighbors import KNeighborsClassifier

from .expanded_features import load
from .expanded_model import trial,ap,SEASONS,iter_days
from .regional_compare import paired_interval


def progression(run):
    # Hours 08 through 17 PT. These are upper winds, never 3,000 ft.
    u,v,p=[np.asarray(run[k]) for k in ('u850','v850','pbl')]
    speed=np.hypot(u,v)
    light=speed<7*.44704
    return dict(early_light=light[1:4,0:2].mean(),
                outbound_light=light[3:6,2:5].mean(),
                turn_light=light[5:7,4:].mean(),
                return_light=light[7:9,2:4].mean(),
                return_west=u[7:9,3].mean(),
                late_depth=p[7:9,:4].min(),
                duration=light[1:9].all(axis=1).mean(),
                shift=float((u[1:3,0].mean()<0 or v[1:3,0].mean()<0)
                            and v[3:6,0].mean()>0 and light[1:6,0].all()))


def neighbors(rows,lead,weather,labels,root,cutoff):
    train=sorted(d for d in weather.keys() & labels.keys() if d<cutoff)
    dates=train+[r['date'] for r in rows]
    columns=sorted(weather[train[0]])
    base=np.array([[weather[d][k] for k in columns] for d in dates])
    extra=[]
    for d in dates:
        init=date.fromisoformat(d)-timedelta(days=lead)
        run=json.loads((root/'hrrr-noaa'/f'{init}.json').read_text())
        extra.append(list(progression(run['days'][d]).values()))
    def standard(x):
        return StandardScaler().fit(x[:len(train)]).transform(x)
    x=standard(base)
    weights=np.sqrt([3 if 'lapse' in k or 'light' in k else 1 for k in columns])
    for variant,z in [('plain',x),('weighted',x*weights),
                      ('route',np.column_stack([x*weights,standard(extra)*np.sqrt(3)]))]:
        for count in (5,10,15,20,30,50):
            model=KNeighborsClassifier(count,weights='distance')
            model.fit(z[:len(train)],[labels[d]['xc60'] for d in train])
            preds=model.predict_proba(z[len(train):])[:,1]
            for r,p in zip(rows,preds):
                r['scores'][f'{variant}_{count}']=(r['wn3_raw']+p)/2


def report(rows,lead):
    y=[r['label']['xc60'] for r in rows]
    scores={k:ap(y,[r['scores'][k] for r in rows]) for k in rows[0]['scores']}
    control='blend_raw' if lead==0 else 'wn3_raw'
    assert np.isclose(scores['plain_15'],scores['blend_knn'])
    return dict(days=len(rows),events=sum(y),ap=scores,route15_minus_control_95=paired_interval([
        dict(r,wn3_raw=r['scores'][control],blend_raw=r['scores']['route_15']) for r in rows]))


def run(root,groups,labels):
    features,missing=load(root)
    if missing:
        raise ValueError('Incomplete features')
    result={}
    for lead in (0,1):
        pooled=[]
        result[lead]={}
        for a,b in SEASONS:
            rows,meta=trial(groups[str(lead)],features[lead],labels,lead,a,b)
            neighbors(rows,lead,features[lead],labels,root,meta['cutoff'])
            pooled.extend(rows)
            result[lead][a]=report(rows,lead)
        result[lead]['overall']=report(pooled,lead)
    return result


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('root',type=Path)
    p.add_argument('wn3',type=Path)
    p.add_argument('ridgecast')
    args=p.parse_args()
    labels={r['date']:r for r in iter_days(args.ridgecast)}
    print(json.dumps(run(args.root,json.loads(args.wn3.read_text()),labels),indent=2,allow_nan=False))
