"""Chronological validation and private, frozen HRRR neighbor export."""
import json
import argparse
from pathlib import Path
from datetime import date,timedelta
import numpy as np
from .expanded_model import SEASONS,trial,iter_days,ap,load
from .regional_compare import paired_interval
from .route_knn import augment,weights,analogs

INNER=[('2024-04-01','2024-05-31'),('2024-10-01','2024-12-14')]
VARIANTS=('plain','weighted','route','enhanced')
COUNTS=(5,10,15,20,30,50)


def fit(data,labels,cut):
    days=sorted(d for d in data.keys() & labels.keys() if d<cut)
    cols=sorted(data[days[0]])
    a=np.array([[data[d][k] for k in cols] for d in days])
    mu=a.mean(0)
    sd=a.std(0)
    sd[sd<1e-10]=1
    y=np.array([labels[d]['xc60'] for d in days])
    return dict(x=(a-mu)/sd,y=y,mu=mu,sd=sd,cols=np.array(cols),last=days[-1])


def fold(group,data,labels,lead,a,b):
    # Match the reference tree fit exactly, without the experimental columns.
    base={d:{k:v for k,v in r.items() if not k.startswith(('route_','enh_'))} for d,r in data.items()}
    rows,meta=trial(group,base,labels,lead,a,b)
    m=fit(data,labels,meta['cutoff'])
    for r in rows:
        r['scores']['control']=r['blend_raw'] if lead==0 else r['wn3_raw']
        x=np.array([data[r['date']][k] for k in m['cols']])
        for variant in VARIANTS:
            vals=analogs(m['x'],m['y'],(x-m['mu'])/m['sd'],weights(m['cols'],variant),COUNTS)
            for n,v in vals.items():
                r['scores'][f'{variant}_{n}']=(v+r['wn3_raw'])/2
        assert np.isclose(r['scores']['plain_15'],r['scores']['blend_knn'])
    return rows


def metric(rows,key):
    y=[r['label']['xc60'] for r in rows]
    return ap(y,[r['scores'][key] for r in rows])


def stats(rows,key):
    alerts=[r for r in rows if r['pct'][key]>=90]
    out={'days':len(rows),'events':sum(r['label']['xc60'] for r in rows),
         'ap':metric(rows,key),'alerts':len(alerts)}
    for t in ['xc60','triangle100','triangle120']:
        hits=sum(r['label'][t] for r in alerts)
        out[t]=[hits,sum(r['label'][t] for r in rows),len(alerts)-hits]
        if t!='xc60':
            out[t+'_ap']=ap([r['label'][t] for r in rows],[r['scores'][key] for r in rows])
            out[t+'_missed']=[r['date'] for r in rows if r['label'][t] and r['pct'][key]<90]
    return out


def run(root,groups,labels,folder):
    data,missing=load(root,extend=augment)
    if missing:
        raise ValueError('Incomplete forecast archive')
    output={}
    arrays={}
    for lead in (0,1):
        previous=[]
        pooled=[]
        report={}
        output[lead]=report
        for a,b in INNER+SEASONS:
            rows=fold(groups[str(lead)],data[lead],labels,lead,a,b)
            if (a,b) in SEASONS:
                cut=str(date.fromisoformat(a)-timedelta(days=16+lead))
                inner=[r for r in previous if r['date']<cut]
                assert inner and max(r['date'] for r in inner)<cut
                choices=[f'{v}_{n}' for v in VARIANTS for n in COUNTS]
                best=max(choices,key=lambda k:metric(inner,k))
                keys=['control','route_30','plain_30','enhanced_30','nested']
                for r in rows:
                    r['scores']['nested']=r['scores'][best]
                    r['pct']={}
                    for k in keys:
                        ref=np.array([p['scores'][best if k=='nested' else k] for p in inner])
                        s=r['scores'][k]
                        r['pct'][k]=round(50*((ref<s).mean()+(ref<=s).mean()))
                for r in rows:
                    r['scores']['wn3_display']=r['scores']['wn3']
                    r['pct']['wn3_display']=round(100*r['scores']['wn3'])
                keys.append('wn3_display')
                report[a]=dict(selection=best,inner_days=len(inner),scores={k:stats(rows,k) for k in keys})
                pooled.extend(rows)
            previous.extend(rows)
        report['months']={month:{k:metric([r for r in pooled if r['date'].startswith(month)],k)
            for k in keys} for month in sorted({r['date'][:7] for r in pooled})}
        report['overall']={k:stats(pooled,k) for k in keys}
        for k in keys[1:]:
            report['overall'][k]['delta95']=paired_interval([
                dict(r,wn3_raw=r['scores']['control'],blend_raw=r['scores'][k]) for r in pooled])
        m=fit(data[lead],labels,'2026-12-13')
        for k in ('route_30','enhanced_30','plain_30'):
            m[k]=np.sort([r['scores'][k] for r in pooled])
        arrays.update({f'{lead}_{k}':v for k,v in m.items()})
        print(lead,report['overall'],flush=True)
    folder.mkdir(exist_ok=True,parents=True)
    np.savez_compressed(folder/'route-v1.npz',**arrays)
    (folder/'validation.json').write_text(json.dumps(output,indent=2,allow_nan=False))


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('root',type=Path)
    p.add_argument('wn3',type=Path)
    p.add_argument('ridgecast')
    p.add_argument('folder',type=Path)
    args=p.parse_args()
    run(args.root,json.loads(args.wn3.read_text()),{r['date']:r for r in iter_days(args.ridgecast)},args.folder)
