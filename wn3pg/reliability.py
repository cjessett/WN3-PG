"""Replay frozen rankers by year with no same-year neighbors."""
import sys
import numpy as np
from .outlook import enrich,nearest,outlook
from .daily import rank
from .lower_replay import run


def replay(rows, model):
    for year in ('2025','2026'):
        for lead,rs in rows.items():
            o=str(lead)
            n=sum(r[0]['date']<year for r in rs)
            lib=enrich({k:model[k][:n] for k in (o,o+'_triangle100',o+'_free100')},{o:rs[:n]})
            km=np.array([r[0]['top_km'] or 0 for r in rs[:n]])
            for i,(r,*_) in enumerate(rs):
                if r['date'][:4]!=year:
                    continue
                x={k:model[o+'_'+k][i] for k in ['triangle100','free100']}
                scores={k:rank(lib,o,k,v) for k,v in x.items()}
                a=outlook(lib,o,x,scores)
                diff=a['triangle100']-a['free100']
                pref=('triangle' if diff>0 else 'free') if diff else a['route']
                distances=[]
                for k,v in x.items():
                    indices,_=nearest(lib[o+'_'+k][km>0],v)
                    distances.extend(km[km>0][indices])
                yield dict(year=year,km=r['top_km'],xc=r['xc60'],gap=abs(diff),
                           called=pref!='mixed',correct=(pref=='triangle')==r['top_triangle'],
                           score=max(a['triangle100'],a['free100']),
                           forecast=np.median(distances),baseline=np.median(km[km>0]))


def summarize(data):
    for lo,hi in [(0,50),(50,75),(75,90),(90,101)]:
        band=[r for r in data if lo<=r['score']<hi]
        print(lo,len(band),sum(r['xc'] for r in band),
              np.quantile([r['km'] for r in band if r['km'] is not None],[.25,.5,.75]))
    for year in ('2025','2026'):
        rows=[r for r in data if r['year']==year]
        for lo,hi in [(0,10),(10,25),(25,101)]:
            calls=[r['correct'] for r in rows if r['xc'] and r['called'] and lo<=r['gap']<hi]
            print(year,lo,sum(calls),len(calls))
        for k in ('forecast','baseline'):
            print(year,k,np.mean([abs(r[k]-r['km']) for r in rows if r['km']]))


if __name__=='__main__':
    summarize(list(replay(run(sys.argv[1],sys.argv[2],lambda rs:rs),
                          dict(np.load(sys.argv[3],allow_pickle=False)))))
