"""Independent 12Z matched-date test. Never writes production artifacts."""
import argparse
from datetime import date, datetime, timedelta, UTC
import json
from pathlib import Path
from zipfile import ZipFile

import numpy as np

from .labels import iter_days
from .outlook import enrich, nearest, outlook
from .record_replay import fold
from .weekly_replay import measure

ROUTES = ('triangle100','free100')
SEASONS = [('2025-01-01','2025-05-31'),('2025-10-01','2026-05-31')]


def corridor(day):
    """Six eastbound samples, 08-17 Pacific. No 700 hPa wind."""
    u,v,pbl=(np.asarray(day[k],float) for k in ('u850','v850','pbl'))
    if any(x.shape!=(10,6) or not np.isfinite(x).all() for x in (u,v,pbl)):
        raise ValueError('Invalid HRRR matrix')
    speed=np.hypot(u,v)
    if speed.max()>=120 or pbl.min()<0 or pbl.max()>=15000:
        raise ValueError('Implausible forecast')
    south=(v>abs(u)) & (speed<4.4704)
    west=(u>abs(v)) & (speed<2.68224)
    light=speed<4.4704
    # AGL mixing height is a proxy, not an MSL lift ceiling.
    values=[]
    for cells in (slice(0,1),slice(1,4),slice(4,6)):
        for hours in (slice(1,4),slice(5,9)):
            values.extend(a[hours,cells].mean() for a in (u,v,pbl))
    return np.array(values+[speed[:,0].mean(),speed.max(),south.mean(),west.mean(),
                            light.all(axis=1).mean(),pbl[4:8].mean(axis=0).min(),
                            pbl[4,0]-pbl[1,0],speed[-3:].mean()-speed[:3].mean()])


def archive(root,lead):
    rows={}
    for path in sorted((root/'hrrr-noaa').glob('*.json')):
        run=json.loads(path.read_text())
        init=datetime.fromisoformat(path.stem+'T12:00:00+00:00')
        if run['model']!='hrrr-noaa' or run['init']!=init.isoformat():
            raise ValueError(path)
        target=str(init.date()+timedelta(days=lead))
        rows[target]=corridor(run['days'][target])
    return rows


def gap_group(path):
    """Read direct D+2 vectors. Never interpolate neighboring leads."""
    records={}
    with ZipFile(path) as z:
        for f in z.infolist():
            if not f.filename.endswith('-d2.json'):
                continue
            if f.file_size>200000:
                raise ValueError('Unexpected gap file size')
            r=json.loads(z.read(f))
            d=date.fromisoformat(r['date'])
            init=datetime.combine(d-timedelta(days=2),datetime.min.time(),UTC).replace(hour=12)
            if (r['format']!='wn3pg-gaps-v1' or r['offset']!=2 or r['init']!=init.isoformat()
                    or Path(f.filename).name!=f'{d}-d2.json' or d in records):
                raise ValueError(f.filename)
            tri,free=(r['raw'][k] for k in ROUTES)
            keys=r['syn_keys']
            if (len(tri)!=39 or len(free)!=57 or tri!=free[:23]+free[41:]
                    or len(keys)!=18 or keys!=sorted(set(keys)) or
                    not np.isfinite(np.array(free,float)).all()):
                raise ValueError('Invalid D+2 features')
            records[d]=[{'date':str(d)},tri,dict(zip(keys,free[23:41],strict=True))]
    if not records or len({tuple(row[2]) for row in records.values()})!=1:
        raise ValueError('Missing or inconsistent D+2 archive')
    return [records[d] for d in sorted(records)]


def library(x,days,labels):
    model={'0':np.array([labels[d]['xc60'] for d in days])}
    for key in ROUTES:
        model['0_'+key]=np.stack([x[d][key] for d in days])
    return enrich(model,{0:[(labels[d],) for d in days]})


def predict(model,values):
    scores={}
    for key in ROUTES:
        ix,w=nearest(model['0_'+key],values[key])
        scores[key]=float(np.average(model['0'][ix],weights=w))
    return outlook(model,0,values,scores),max(scores.values())


def compare(group,weather,labels,lead,start,end):
    cutoff=str(date.fromisoformat(start)-timedelta(days=16+lead))
    dates=[r[0]['date'] for r in group]
    if dates!=sorted(set(dates)):
        raise ValueError('Duplicate or unordered WN3 dates')
    n=sum(d<cutoff for d in dates)
    matched=sorted(weather.keys() & labels.keys() & set(dates))
    test=[d for d in matched if start<=d<=end]
    regional=sorted(d for d in weather.keys() & labels.keys() if d<cutoff and
                    (d[5:7]<='05' or d[5:7]>='10'))
    common=[d for d in matched if d<cutoff]
    if min(n,len(regional),len(common))<30 or not test:
        raise ValueError('Insufficient overlap')
    wx=fold(group,n)
    wn={d:{k:x[i] for k,x in wx.items()} for i,d in enumerate(dates)}
    hr={d:{k:x for k in ROUTES} for d,x in weather.items()}
    joint={d:{k:np.r_[wn[d][k],weather[d]] for k in ROUTES} for d in matched}
    sources={'wn3':(wn,dates[:n]),'regional':(hr,regional),'joint':(joint,common)}
    fits={key:library(x,days,labels) for key,(x,days) in sources.items()}
    rows=[]
    for day in test:
        row={'label':labels[day],'date':day}
        for key,(x,_) in sources.items():
            row[key],row[key+'_raw']=predict(fits[key],x[day])
        row['blend_raw']=(row['wn3_raw']+row['regional_raw'])/2
        rows.append(row)
    return rows,dict(start=start,end=end,train_before=cutoff,days=len(test),
                     eligible=sum(start<=d<=end for d in dates),
                     train={k:len(v[1]) for k,v in sources.items()})


def paired_interval(rows,iterations=1000,*,joint=False):
    """Resample calendar weeks together so neighboring flying days stay paired."""
    by_week={}
    for i,r in enumerate(rows):
        by_week.setdefault(date.fromisoformat(r['date']).isocalendar()[:2],[]).append(i)
    weeks=list(by_week.values())
    y=np.array([r['label']['xc60'] for r in rows])
    # Aggregate tied scores at their common precision threshold.
    def bins(scores):
        return np.unique(-np.asarray(scores),return_inverse=True)[1]
    if joint:
        base=bins([max(r['wn3'][k] for k in ROUTES) for r in rows])
        blend=bins([max(r['joint'][k] for k in ROUTES) for r in rows])
    else:
        base=bins([r['wn3_raw'] for r in rows])
        blend=bins([r['blend_raw'] for r in rows])
    def ap(idx,codes):
        counts=np.bincount(codes[idx])
        events=np.bincount(codes[idx],weights=y[idx])
        return np.dot(events,events.cumsum()/np.maximum(counts.cumsum(),1))/events.sum()
    rng=np.random.default_rng(42)
    deltas=[]
    for _ in range(iterations):
        idx=np.concatenate([weeks[i] for i in rng.integers(len(weeks),size=len(weeks))])
        if 0<y[idx].sum()<len(idx):
            deltas.append(ap(idx,blend)-ap(idx,base))
    return np.quantile(deltas,[.025,.975]).tolist() if deltas else None


def summary(rows):
    from sklearn.metrics import average_precision_score
    actual=[r['label']['xc60'] for r in rows]
    result={'days':len(rows),'xc60_events':sum(actual),'blend_minus_raw_95':paired_interval(rows)}
    result['joint_minus_wn3_95']=paired_interval(rows,joint=True)
    for key in ('wn3','regional','joint'):
        metrics=measure(rows,key)
        if not sum(actual):
            metrics['xc60_ap']=None
        result[key]=metrics
    result['raw_ap']={key:float(average_precision_score(actual,[r[key+'_raw'] for r in rows]))
                      if sum(actual) else None for key in ('wn3','regional','blend')}
    shared=[r for r in rows if r['label']['launch_p10_min'] is not None
            and all(r[k]['launch'] for k in ('wn3','regional','joint'))]
    result['common_launch']={'days':len(shared),**{k:float(np.mean([
        abs(r[k]['launch'][0]-r['label']['launch_p10_min']) for r in shared]))
        if shared else None for k in ('wn3','regional','joint')}}
    return result


def run(root,groups,labels):
    report={}
    for lead in (0,1):
        weather=archive(root,lead)
        pooled=[]
        seasons=[]
        for a,b in SEASONS:
            rows,meta=compare(groups[str(lead)],weather,labels,lead,a,b)
            pooled.extend(rows)
            seasons.append(dict(meta=meta,scores=summary(rows)))
        report[lead]=dict(seasons=seasons,overall=summary(pooled))
    return report


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('root',type=Path)
    p.add_argument('wn3',type=Path)
    p.add_argument('ridgecast')
    args=p.parse_args()
    labels={r['date']:r for r in iter_days(args.ridgecast)}
    print(json.dumps(run(args.root,json.loads(args.wn3.read_text()),labels),indent=2,allow_nan=False))
