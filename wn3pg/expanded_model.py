"""Train the HRRR model without requiring WN3 or RRFS overlap."""
import argparse
from datetime import date, timedelta
import json
from pathlib import Path

import joblib
import numpy as np
from sklearn.ensemble import GradientBoostingClassifier, GradientBoostingRegressor
from sklearn.metrics import average_precision_score
from sklearn.neighbors import KNeighborsClassifier
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from .expanded_features import load
from .labels import iter_days
from .record_replay import fold
from .regional_compare import library, paired_interval, predict, SEASONS
from .regional_replay import load as load_runs

EVENTS=('xc60','triangle100','free100')
PARAMS=dict(n_estimators=100,max_depth=2,min_samples_leaf=15,learning_rate=.04,random_state=42)
PILOT=('2026-11-20','2026-12-19')


def train(features,labels,cutoff):
    days=sorted(d for d in features.keys() & labels.keys() if d<cutoff)
    if len(days)<30:
        raise ValueError('Insufficient regional training dates')
    columns=sorted(features[days[0]])
    x=np.array([[features[d][k] for k in columns] for d in days])
    result=dict(columns=columns,first=days[0],last=days[-1],days=len(days),cutoff=cutoff,
                events={},models={})
    for target in EVENTS:
        y=np.array([labels[d][target] for d in days])
        result['events'][target]=int(y.sum())
        if min(y.sum(),len(y)-y.sum())<3:
            continue
        result['models'][target]=GradientBoostingClassifier(**PARAMS).fit(x,y)
    if 'xc60' not in result['models']:
        raise ValueError('Insufficient positive training labels')
    result['models']['knn']=make_pipeline(StandardScaler(),KNeighborsClassifier(
        15,weights='distance')).fit(x,[labels[d]['xc60'] for d in days])
    launch=[i for i,d in enumerate(days) if labels[d]['launch_p10_min'] is not None]
    if len(launch)>=30:
        result['models']['launch']=GradientBoostingRegressor(loss='absolute_error',**PARAMS).fit(
            x[launch],[labels[days[i]]['launch_p10_min'] for i in launch])
    return result


def score(model,features,days):
    x=np.array([[features[d][k] for k in model['columns']] for d in days])
    return {k:(m.predict(x) if k=='launch' else m.predict_proba(x)[:,1])
            for k,m in model['models'].items()}


def train_rrfs(rrfs,labels,cutoff):
    days=sorted(d for d in rrfs.keys() & labels.keys() if '2026-10-01'<=d<cutoff)
    y=[labels[d]['xc60'] for d in days]
    if len(y)<15 or min(sum(y),len(y)-sum(y))<2:
        raise ValueError('Insufficient RRFS training data')
    model=make_pipeline(StandardScaler(),KNeighborsClassifier(15,weights='distance'))
    model.fit([rrfs[d][1] for d in days],y)
    return model,len(days)


def blend(hrrr,wn3,rrfs=None):
    scores={'blend_raw':(hrrr+wn3)/2}
    if rrfs is not None:
        scores.update(rrfs=rrfs,triple=(wn3+hrrr+rrfs)/3)
    return scores


def trial(group,features,labels,lead,start,end,rrfs=None):
    cutoff=str(date.fromisoformat(start)-timedelta(days=16+lead))
    model=train(features,labels,cutoff)
    dates=[r[0]['date'] for r in group]
    if dates!=sorted(set(dates)):
        raise ValueError('Expected chronological WN3 rows')
    n=sum(d<cutoff for d in dates)
    test=[d for d in dates if start<=d<=end and d in labels and d in features
          and (rrfs is None or d in rrfs)]
    if n<30 or not test:
        raise ValueError('Missing comparison data')
    # WN3 and HRRR retain their full, independent pre-cutoff training histories.
    xs=fold(group,n)
    wn={d:{k:x[i] for k,x in xs.items()} for i,d in enumerate(dates)}
    base=library(wn,dates[:n],labels)
    h=score(model,features,test)
    meta={k:v for k,v in model.items() if k not in ('models','columns')}
    meta.update(wn3_days=n,test_days=len(test),test_start=start,test_end=end)
    if rrfs is not None:
        rr_model,meta['rrfs_days']=train_rrfs(rrfs,labels,cutoff)
        r=rr_model.predict_proba([rrfs[d][1] for d in test])[:,1]
    rows=[]
    for i,d in enumerate(test):
        public,raw=predict(base,wn[d])
        scores=dict(wn3=max(public['triangle100'],public['free100'])/100,wn3_raw=raw,
                    hrrr=h['xc60'][i],hrrr_knn=h['knn'][i],
                    blend_knn=(raw+h['knn'][i])/2)
        scores.update(blend(h['xc60'][i],raw,r[i] if rrfs is not None else None))
        row=dict(date=d,label=labels[d],public=public,scores=scores,
                 h={k:v[i] for k,v in h.items()},wn3_raw=raw,blend_raw=scores['blend_raw'])
        rows.append(row)
    return rows,meta


def ap(y,scores):
    return float(average_precision_score(y,scores)) if 0<sum(y)<len(y) else None


def metrics(rows):
    y=[r['label']['xc60'] for r in rows]
    result=dict(days=len(y),events=sum(y),
                ap={k:ap(y,[r['scores'][k] for r in rows]) for k in rows[0]['scores']},
                blend_minus_raw_95=paired_interval(rows),
                hrrr_minus_raw_95=paired_interval([dict(r,blend_raw=r["scores"]["hrrr"]) for r in rows]))
    for target in EVENTS[1:]:
        actual=[r['label'][target] for r in rows]
        item=dict(events=sum(actual),wn3_rank_ap=ap(actual,[r['public'][target] for r in rows]))
        if all(target in r['h'] for r in rows):
            item['hrrr_ap']=ap(actual,[r['h'][target] for r in rows])
        result[target]=item
    same=[r for r in rows if r['public']['launch'] and 'launch' in r['h']
          and r['label']['launch_p10_min'] is not None]
    if same:
        result['launch']=dict(days=len(same),wn3_mae=float(np.mean([
            abs(r['public']['launch'][0]-r['label']['launch_p10_min']) for r in same])),
            hrrr_mae=float(np.mean([abs(r['h']['launch']-r['label']['launch_p10_min']) for r in same])))
    return result


def evaluate(root,groups,labels,features):
    report={}
    for lead in (0,1):
        group=groups[str(lead)]
        pooled=[]
        seasons=[]
        for a,b in SEASONS:
            rows,meta=trial(group,features[lead],labels,lead,a,b)
            pooled.extend(rows)
            seasons.append(dict(meta=meta,scores=metrics(rows)))
        pilot,meta=trial(group,features[lead],labels,lead,*PILOT,rrfs=load_runs(root,'rrfs',lead))
        report[str(lead)]=dict(seasons=seasons,overall=metrics(pooled),
                               pilot=dict(meta=meta,scores=metrics(pilot)))
    return report


def main():
    p=argparse.ArgumentParser()
    p.add_argument('root',type=Path)
    p.add_argument('wn3',type=Path)
    p.add_argument('ridgecast')
    p.add_argument('--fit-dir',type=Path)
    p.add_argument('--as-of',type=date.fromisoformat,required=True,help='Pacific calendar date')
    args=p.parse_args()
    labels={r['date']:r for r in iter_days(args.ridgecast)}
    features,skipped=load(args.root)
    if skipped:
        raise ValueError(f'{len(skipped)} incomplete forecast days, first: {next(iter(skipped.items()))}')
    report=evaluate(args.root,json.loads(args.wn3.read_text()),labels,features)
    if args.fit_dir:
        args.fit_dir.mkdir(parents=True,exist_ok=True)
        cutoff=str(args.as_of-timedelta(days=15))
        for lead,rows in features.items():
            model=train(rows,labels,cutoff)
            model.update(lead=lead,version='hrrr-expanded-v1',as_of=str(args.as_of))
            rr=load_runs(args.root,'rrfs',lead)
            model['rrfs'],model['rrfs_days']=train_rrfs(rr,labels,cutoff)
            report[str(lead)]['final_fit']={k:v for k,v in model.items() if k not in ('columns','models','rrfs')}
            path=args.fit_dir/f'hrrr-{args.as_of}-d{lead}.joblib'
            joblib.dump(model,path,compress=3)
            # Reload only the newly serialized, local model and check inference.
            check=[max(rows)]
            before=score(model,rows,check)
            saved=joblib.load(path)
            after=score(saved,rows,check)
            sample=[rr[max(rr)][1]]
            np.testing.assert_array_equal(model['rrfs'].predict_proba(sample),saved['rrfs'].predict_proba(sample))
            for k in before:
                np.testing.assert_array_equal(before[k],after[k])
    print(json.dumps(report,allow_nan=False,indent=2))


if __name__=='__main__':
    main()
