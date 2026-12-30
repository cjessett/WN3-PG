"""Offline only. Measure flight behavior conditional on observed airtime."""
from collections import defaultdict
from datetime import datetime
from io import TextIOWrapper
from math import cos, hypot, radians
from statistics import mean
from zipfile import ZipFile

from . import igc
from .dataset import TRACK_RADIUS_KM, launch_distance_km
from .thermal import _airborne_turn


def windows(lines, start):
    """Non-overlapping continuous moving windows, in Pacific seconds."""
    offset = start.astimezone(igc._LOCAL).utcoffset().total_seconds()
    first = start.hour*3600+start.minute*60+start.second
    group = []
    scale = 111195*cos(radians(34.5))
    for line in lines:
        if not line.startswith('B'):
            continue
        fix = igc._fix(line)
        if not fix:
            group = []
            continue
        t, lat, lon, alt = fix
        t += offset + (86400 if t < first-43200 else 0)
        if group:
            gap = t-group[-1][0]
            if not 0 < gap <= 5 or abs(alt-group[-1][3]) > 15*gap:
                group = []
        group.append((t,lon*scale,lat*111195,alt))
        if t-group[0][0] < 30:
            continue
        turn = _airborne_turn(group)
        a,x,_,z = group[0]
        if turn is not None and min(z,alt)>=610:
            yield a,t,lat,lon,(x-lon*scale),turn>=270 and (alt-z)/(t-a)>=.5
        group = group[-1:]


def summarize(samples):
    blocks = defaultdict(list)
    for a,b,lat,lon,west,climb in samples:
        if not (34.32<=lat<=34.66 and -120.3<=lon<=-118.9):
            continue
        key = int(a//600)
        if 9*3600<=a and b<=10.5*3600 and -119.9<=lon<=-119.6:
            blocks['early',key].append((b-a,climb))
        if 14*3600<=a and b<=17*3600:
            blocks['late',key].append((b-a,climb))
        if 14.5*3600<=a and b<=16*3600 and -119.55<=lon<=-119.28:
            blocks['west',key].append((b-a,west))
    values = defaultdict(list)
    for (kind,_),rows in blocks.items():
        duration = sum(t for t,_ in rows)
        if duration < 300:
            continue
        total = sum(v for _,v in rows)
        if kind=='west':
            if total>=500:
                values[kind].append(3.6*total/duration)
        else:
            values[kind].append(int(total>=2))
    return {k:mean(v) for k,v in values.items() if k!='late' or len(v)>=2}


def extract(path):
    days = defaultdict(list)
    tracks = 0
    with ZipFile(path) as archive:
        for item in archive.infolist():
            if not item.filename.lower().endswith('.igc'):
                continue
            with TextIOWrapper(archive.open(item),encoding='latin1') as stream:
                track = igc._summarize(stream,item.filename)
            if not track or launch_distance_km(track['launch_lat'],track['launch_lon']) > TRACK_RADIUS_KM:
                continue
            tracks += 1
            with TextIOWrapper(archive.open(item),encoding='latin1') as stream:
                days[track['date']].extend(windows(stream,datetime.fromisoformat(track['start_utc'])))
    return tracks,{k:summarize(v) for k,v in days.items()}


FEATURES = {
    'late': ['route_late_depth','enh_late_change','enh_late_cloud','corridor_heat','corridor_light'],
    'early': ['ridge_morning_cloud','ridge_warming','ridge_lapse','route_early_light'],
    'west': ['route_return_light','route_return_west','central_u_pm','central_shear'],
}


def replay(data, groups, labels, days):
    from datetime import date, timedelta
    import numpy as np
    from sklearn.linear_model import Ridge
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    from .validate_route import fold, SEASONS, metric

    def ranking(rows,key):
        top=sorted(rows,key=lambda r:-r['scores'][key])[:round(.1*len(rows))]
        return [round(metric(rows,key),5)]+[sum(r['label'][k] for r in top)
                for k in ('xc60','triangle100','triangle120','free100','free120')]

    results={}
    for lead,key in enumerate(('route_30','plain_30')):
        weather=data[lead]
        pooled=[]
        report={}
        for start,end in SEASONS:
            cut=str(date.fromisoformat(start)-timedelta(days=16+lead))
            rows=fold(groups[str(lead)],weather,labels,lead,start,end)
            sizes={}
            for kind,cols in FEATURES.items():
                train=sorted(d for d in days if d<cut and d in weather and kind in days[d])
                sizes[kind]=len(train)
                if len(train)<15:
                    continue
                def x(d):
                    return [weather[d][c] for c in cols]
                y=[days[d][kind] for d in train]
                model=make_pipeline(StandardScaler(),Ridge(alpha=10)).fit([x(d) for d in train],y)
                # Rank using earlier forecasts only. No track is required on a test day.
                ref=np.sort(model.predict([x(d) for d in weather if d<cut]))
                errors=[]
                for r,p in zip(rows,model.predict([x(r['date']) for r in rows])):
                    r['scores'][kind]=.95*r['scores'][key]+.05*float(ref.searchsorted(p)/len(ref))
                    actual=days.get(r['date'],{}).get(kind)
                    if actual is not None:
                        errors.append([abs(actual-np.median(y)),abs(actual-p)])
                report[start+kind]=dict(train=len(train),test=len(errors),
                    mae=np.mean(errors,axis=0).tolist() if errors else None,
                    base=ranking(rows,key),trial=ranking(rows,kind))
            report[start]=dict(days=len(rows),train=sizes)
            pooled.extend(rows)
        report['pooled']={k:ranking(pooled,k) for k in (key,*FEATURES)
                          if all(k in r['scores'] for r in pooled)}
        results[lead]=report
    return results


if __name__=='__main__':
    import argparse
    import json
    from pathlib import Path
    from .validate_route import load, augment, iter_days
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('regional',type=Path)
    parser.add_argument('wn3',type=Path)
    parser.add_argument('ridgecast')
    args=parser.parse_args()
    n,days=extract('igc.cjessett.santa_barbara.zip')
    data,missing=load(args.regional,extend=augment)
    if missing:
        raise ValueError('Incomplete weather archive')
    labels={r['date']:r for r in iter_days(args.ridgecast)}
    print(json.dumps(dict(tracks=n,dates=len(days),coverage={k:sum(k in row for row in days.values())
        for k in FEATURES},results=replay(data,json.loads(args.wn3.read_text()),labels,days)),indent=2))
