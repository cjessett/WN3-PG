"""Offline only. Compare 12Z forecasts on identical held-out local dates."""
import argparse
from datetime import date, datetime, timedelta, UTC
import json
from pathlib import Path

import numpy as np
from sklearn.ensemble import GradientBoostingClassifier
from sklearn.metrics import average_precision_score
from sklearn.neighbors import KNeighborsClassifier
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from .labels import iter_days
from .record_replay import fold, estimate

TARGETS=('xc60','triangle100','free100')


def wind(u,v,pbl):
    speed=np.hypot(u,v)
    return [u.mean(),v.mean(),speed.mean(),speed[-3:].mean()-speed[:3].mean(),
            (speed<4.4704).mean(),pbl.max(),pbl[4]-pbl[1]]


def components(x,level):
    a=np.deg2rad(x['wind_direction_'+level])
    return -x['wind_speed_'+level]*np.sin(a),-x['wind_speed_'+level]*np.cos(a)


def vectors(run,target):
    if 'days' in run:
        x=run['days'][target]
        return wind(*(np.asarray(x[k])[:,0] for k in ('u850','v850','pbl'))),[]
    points={k:{name:np.asarray(a) for name,a in r['days'][target].items()}
            for k,r in run['sites'].items()}
    ridge=points['ridge']
    core=wind(*components(ridge,'850hPa'),ridge['boundary_layer_height'])
    extra=[]
    for x in points.values():
        u,v=components(x,'10m')
        speed=np.hypot(u,v)
        height=x['geopotential_height_850hPa']
        extra.extend([u.mean(),v.mean(),((v>abs(u)) & (speed<4.4704)).mean(),
                      ((u>abs(v)) & (speed<2.68224)).mean(),
                      v[-3:].mean()-v[:3].mean(),x['cloud_cover_low'].mean(),
                      x['shortwave_radiation'].mean(),x['boundary_layer_height'].max(),
                      (x['temperature_2m']-x['dew_point_2m']).mean(),
                      (x['temperature_2m']-x['temperature_850hPa']).mean(),
                      height.mean()])
    return core,core+extra


def load(root,model,lead):
    rows={}
    for path in sorted((root/model).glob('*.json')):
        init=date.fromisoformat(path.stem)
        target=str(init+timedelta(days=lead))
        run=json.loads(path.read_text())
        if (run['model']!=model or datetime.fromisoformat(run['init'])!=
                datetime(init.year,init.month,init.day,12,tzinfo=UTC)):
            raise ValueError(str(path))
        if target in (run['days'] if 'days' in run else run['sites']['ridge']['days']):
            rows[target]=vectors(run,target)
    return rows


def fit(data,labels,train,test,target):
    y=np.array([labels[d][target] for d in train])
    if len(y)<15 or min(y.sum(),len(y)-y.sum())<2:
        return {}
    x=np.asarray([data[d] for d in train])
    z=np.asarray([data[d] for d in test])
    models={'knn':make_pipeline(StandardScaler(),KNeighborsClassifier(15,weights='distance')),
            'trees':GradientBoostingClassifier(n_estimators=35,max_depth=2,min_samples_leaf=5,
                                               learning_rate=.05,random_state=42)}
    return {k:m.fit(x,y).predict_proba(z)[:,1] for k,m in models.items()}


def replay(root,group,labels,lead,start,end):
    # Leave 16 days for claims before the first held-out initialization.
    cutoff=str(start-timedelta(days=16+lead))
    hr,rr,old=[load(root,m,lead) for m in ('hrrr','rrfs','hrrr-noaa')]
    paired=sorted(rr.keys() & labels.keys() & (hr.keys() if lead<2 else rr.keys()))
    dates=[r[0]['date'] for r in group]
    if dates!=sorted(set(dates)):
        raise ValueError('Expected chronological WN3 rows')
    test=[d for d in paired if str(start)<=d<=str(end) and (not dates or d in dates)]
    if not test:
        raise ValueError('No matched test days')
    train=[d for d in paired if d<cutoff]
    core={d:v[0] for d,v in {**old,**hr}.items()}
    historical=sorted(d for d in core if d<cutoff and d in labels)
    n=sum(d<cutoff for d in dates)
    if dates and n<15:
        raise ValueError('Insufficient WN3 training history')
    xs=fold(group,n) if group else {}
    y=np.array([labels[d]['xc60'] for d in dates[:n]])
    # Same two KNN libraries and leave-one-out percentile ranks as the WN3 replay.
    from .outlook import nearest
    ranks=[]
    raw_scores=[]
    for x in xs.values():
        ref=[]
        for i in range(n):
            ix,w=nearest(x[:n],x[i],i)
            ref.append(np.average(y[ix],weights=w))
        ref=np.array(ref)
        scores=[estimate(x[:n],y,x[dates.index(d)]) for d in test]
        raw_scores.append(scores)
        ranks.append([round(50*((ref<s).mean()+(ref<=s).mean())) for s in scores])

    result={'first':test[0],'last':test[-1],'test_days':len(test),'training_before':cutoff,
            'train_days':dict(wn3=n,paired=len(train),core=len(historical))}
    for target in TARGETS:
        actual=[labels[d][target] for d in test]
        candidates={}
        if ranks and target=='xc60':
            candidates['wn3_replay']=np.max(ranks,axis=0)/100
            candidates['wn3_raw']=np.max(raw_scores,axis=0)
        elif ranks:
            candidates['wn3_route_rank']=np.array(ranks[0 if target=='triangle100' else 1])/100
        experiments=[('rrfs',{d:rr[d][1] for d in paired},train)]
        if lead<2:
            experiments.extend([
                ('hrrr_core',core,historical),
                ('hrrr',{d:hr[d][1] for d in paired},train),
                ('both',{d:hr[d][1]+rr[d][1] for d in paired},train)])
        for name,features,days in experiments:
            for method,pred in fit(features,labels,days,test,target).items():
                candidates[name+'_'+method]=pred
                if target=='xc60' and ranks and name==('both' if lead<2 else 'rrfs'):
                    candidates["hybrid_"+method]=(pred+np.max(raw_scores,axis=0))/2
        result[target]=dict(events=sum(actual),ap={k:round(float(average_precision_score(actual,p)),4)
                            if 0<sum(actual)<len(test) else None for k,p in candidates.items()})
    return result


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('root',type=Path)
    p.add_argument('wn3',type=Path)
    p.add_argument('ridgecast')
    p.add_argument('start',type=date.fromisoformat)
    p.add_argument('end',type=date.fromisoformat)
    args=p.parse_args()
    groups=json.loads(args.wn3.read_text())
    labels={r['date']:r for r in iter_days(args.ridgecast)}
    print(json.dumps({lead:replay(args.root,groups.get(str(lead),[]),labels,lead,args.start,args.end)
                      for lead in range(4)},indent=2,allow_nan=False))
