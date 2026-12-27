"""Development replay: python -m wn3pg.weekly_replay rawday.json RIDGECAST_DATA"""
from datetime import date, timedelta
from bisect import bisect_right
import json
import sys
import numpy as np
from .record_replay import fold
from .labels import iter_days
from .outlook import enrich, outlook, nearest
from .promotion import stats


def cutoff(target, lead):
    # Use only the last Sunday strictly before initialization, allowing job latency.
    init = target - timedelta(days=lead)
    return init - timedelta(days=init.weekday()+1+2)


def measure(rows, side):
    result = stats(rows, side)
    long = [dict(row, label=dict(row['label'], **{
        k+'100':row['label'][k+'120'] for k in ('triangle','free')})) for row in rows]
    audit = stats(long, side)
    for k in ('triangle','free'):
        result[k+'120'] = audit[k]
    return result


def blockers(scores):
    a,b = scores['all']['base'],scores['all']['weekly']
    reasons=[]
    if a['days']<300 or b['xc60_ap']<=a['xc60_ap']:
        reasons.append('coverage or XC60 average precision')
    for year in ('2025','2026'):
        s=scores[year]
        if s['weekly']['xc60_ap'] < s['base']['xc60_ap']-.01:
            reasons.append(year+' XC60 regression')
    for key in ('triangle','free','triangle120','free120'):
        if not a[key]['events'] or b[key]['hits']<a[key]['hits'] or b[key]['false_alerts']>a[key]['false_alerts']:
            reasons.append(key)
    if b['route_accuracy']<a['route_accuracy']-.02:
        reasons.append('route')
    if b['launch_mae']>a['launch_mae']+2 or b['launch_n']<a['launch_n']:
        reasons.append('launch')
    return reasons


def replay(group,lead,labels):
    days=[date.fromisoformat(r[0]['date']) for r in group]
    if days!=sorted(set(days)):
        raise ValueError('Require unique chronological dates')
    n=bisect_right(days,date(2024,12,31))
    xs=fold(group,n)
    outcomes=[labels[str(d)] for d in days]
    def build(size):
        model={'0':np.array([r['xc60'] for r in outcomes[:size]])}
        model.update({'0_'+k:x[:size] for k,x in xs.items()})
        enrich(model,{0:[(r,) for r in outcomes[:size]]})
        return model
    base=weekly=build(n)
    size=n
    rows=[]
    for i,d in enumerate(days):
        if d.year<2025:
            continue
        end=bisect_right(days,cutoff(d,lead))
        if end<n:
            continue
        if end!=size:
            weekly=build(end)
            size=end
        def predict(m):
            scores={}
            for k,x in xs.items():
                ix,w=nearest(m['0_'+k],x[i])
                scores[k]=np.average(m['0'][ix],weights=w)
            return outlook(m,0,{k:x[i] for k,x in xs.items()},scores)
        rows.append(dict(year=str(d.year),label=outcomes[i],base=predict(base),weekly=predict(weekly)))
    result={y:{side:measure([r for r in rows if y=='all' or r['year']==y],side)
               for side in ('base','weekly')} for y in ('all','2025','2026')}
    return dict(scores=result,blockers=blockers(result))


if __name__=='__main__':
    with open(sys.argv[1]) as f:
        groups=json.load(f)
    labels={r['date']:r for r in iter_days(sys.argv[2])}
    print(json.dumps({k:replay(v,int(k),labels) for k,v in groups.items()},allow_nan=False,indent=2))
