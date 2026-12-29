"""Keep the WN3 evaluation row intact. Overlay only the tested public fields."""
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, UTC
from math import exp
from pathlib import Path

import numpy as np

from .expanded_archive import FIELDS
from .expanded_features import features, noon
from .regional_hrrr import extract, tile


def predict(model, x):
    total=model['initial']
    for tree in model['trees']:
        i=0
        while tree[i][0]>=0:
            j,t,left,right,_=tree[i]
            i=left if float(x[j])<=t else right
        total+=model['rate']*tree[i][4]
    return total


def forecast(day,weather=None):
    with ThreadPoolExecutor(6) as pool:
        core=pool.submit(extract,day)
        fields=dict(zip(FIELDS,pool.map(lambda f:tile(day,f),FIELDS.values())))
    base=core.result()['days']
    solar=fields.pop('solar')
    bundle=json.loads(Path(__file__).with_name('short.json').read_text())
    result={}
    for lead,target in enumerate(sorted(base)):
        model=bundle[str(lead)]
        idx=noon(day,lead)-1
        data={k:a[idx-4:idx+6] for k,a in fields.items()}
        row=features(base[target],data,solar[idx])
        x=np.array([row[k] for k in model['columns']],dtype=np.float32)
        if not np.isfinite(x).all():
            raise ValueError('Nonfinite HRRR forecast')
        launch=5*round(predict(model['launch'],x)/5)
        if weather is not None:
            try:
                from .route_knn import augment
                weather[target]={**row,**augment(base[target],data)}
            except Exception as exc:
                print('Private route inputs unavailable',type(exc).__name__)
        result[target]=dict(hrrrLaunch=launch)
        if lead==0:
            result[target]['xc60']=1/(1+exp(-predict(model['xc60'],x)))
    return result,bundle['reference']


def overlay(row,cache):
    init=datetime.fromisoformat(row['init'])
    lead=row['offset']
    if lead not in (0,1) or init.hour!=12 or init.date().isoformat()<='2026-12-28':
        return
    if 'result' not in cache:
        cache['result']=None
        cache['result']=forecast(init.date(),cache.setdefault('weather',{}))
    if cache['result'] is None:
        return
    results,reference=cache['result']
    values=results[row['target']]
    extra=dict(hrrrLaunch=values['hrrrLaunch'])
    if lead==0 and row.get('served',row['model'])==row['model']:
        wn=max(row['scores'][k] for k in ('triangle100','free100'))
        score=(wn+values['xc60'])/2
        if not 0<=score<=1:
            raise ValueError('Invalid blend')
        ref=np.asarray(reference)
        extra['hybrid']=round(50*((ref<score).mean()+(ref<=score).mean()))
    stamp=datetime.now(UTC)
    if stamp<datetime.fromisoformat(row['cutoff']):
        row['short']=dict(issued=stamp.isoformat(),fields=extra,raw=values)
