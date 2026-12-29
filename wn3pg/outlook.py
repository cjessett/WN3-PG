"""Derived public daily rows. Keep all training data and neighbors private."""
import hashlib
import hmac
import json
import time
from pathlib import Path
import numpy as np


def nearest(x, vector, exclude=None):
    sd=x.std(0)
    dist=np.linalg.norm((x-vector)/np.where(sd>1e-9,sd,1),axis=1)
    if exclude is not None:
        dist[exclude]=np.inf
    ix=np.argsort(dist,kind="stable")[:15]
    return ix,1/np.maximum(dist[ix],1e-6)


def enrich(model,rows):
    for lead,group in rows.items():
        lead=str(lead)
        labels=[r[0] for r in group]
        y=model[lead]
        np.testing.assert_array_equal(y,[r['xc60'] for r in labels])
        for target in ('triangle100','free100'):
            key=lead+'_'+target
            x=model[key]
            ref=[]
            for i,v in enumerate(x):
                ix,w=nearest(x,v,i)
                ref.append(np.average(y[ix],weights=w))
            model[key+'_ref']=np.sort(ref)
        # Give each flight day one vote regardless of turnout.
        model[lead+'_launch']=np.array([
            np.median(r['launch_minutes']) if r['launch_minutes']
            else -1 for r in labels])
        model[lead+'_type']=np.array([r['top_triangle'] if r['xc60'] else -1 for r in labels])
    return model


def outlook(model,o,vectors,scores):
    result={}
    for k,s in scores.items():
        ref=model[f'{o}_{k}_ref']
        result[k]=round(100*float(((ref<s).mean()+(ref<=s).mean())/2))
    x=model[f'{o}_triangle100']
    ix,w=nearest(x,vectors['triangle100'])
    windows=model[f'{o}_launch'][ix]
    windows=windows[windows>=0]
    result['launch']=None
    if len(windows)>=5:
        lo,hi=np.quantile(windows,[.1,.9])
        if hi-lo>=5:
            result['launch']=[5*int(lo//5),min(1439,5*int(np.ceil(hi/5)))]
    types=model[f'{o}_type'][ix]
    ok=types>=0
    result['route']='mixed'
    if ok.sum()>=5:
        p=np.average(types[ok],weights=w[ok])
        result['route']='triangle' if p>=.6 else 'free' if p<=.4 else 'mixed'
    return result


def publish(init,days):
    import requests
    body=json.dumps(dict(init=int(init.timestamp()*1000),days=days),allow_nan=False,separators=(',',':'))
    stamp=str(int(time.time()))
    key=Path('/secrets/publish/key').read_text().strip().encode()
    sig=hmac.new(key,(stamp+'.'+body).encode(),hashlib.sha256).hexdigest()
    r=requests.post('https://ridgecast-worker.cjessett.workers.dev/publish-xc',
        data=body,headers={'X-Time':stamp,'X-Signature':sig,'Content-Type':'application/json'},
        timeout=25,allow_redirects=False)
    if r.status_code==422:
        from datetime import timedelta
        tomorrow=str(init.date()+timedelta(days=1))
        if 'hybrid' in days.get(tomorrow,{}):
            print('Worker rejected D+1 blend, retrying with WN3 tomorrow')
            fallback={**days,tomorrow:{k:v for k,v in days[tomorrow].items() if k!='hybrid'}}
            return publish(init,fallback)
    if r.status_code==422 and any('hybrid' in row or 'hrrrLaunch' in row for row in days.values()):
        print('Worker rejected HRRR fields, publishing WN3 only')
        return publish(init,{day:{k:v for k,v in row.items() if k not in ('hybrid','hrrrLaunch')}
                             for day,row in days.items()})
    if r.status_code!=200 or r.json().get('init')!=int(init.timestamp()*1000):
        raise RuntimeError(f'XC publication failed {r.status_code}')
