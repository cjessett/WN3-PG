"""Audit terrain and the directional wind component on the return leg."""
import argparse
from datetime import date,timedelta
from pathlib import Path
import numpy as np

from .expanded_solar import noon
from .labels import iter_days
from .route_levels import FIELDS,POINTS,above_ground


def audit(root,labels,lead):
    samples=[]
    by_site=[]
    for path in sorted((root/'hrrr-noaa').glob('*.json')):
        day=date.fromisoformat(path.stem)
        target=day+timedelta(days=lead)
        if 6<=target.month<=9:
            continue
        folder=root/'casitas925'/path.stem
        data={k:np.load(folder/(k+'.npy'),allow_pickle=False) for k in FIELDS}
        h=noon(day,lead)+2
        ok=above_ground(data)[h:h+2].all(0)
        by_site.append(ok)
        label=labels.get(str(target))
        if not ok[-1] or not label or not label['has_flight']:
            continue
        ang=np.sin(np.deg2rad(38.5))*np.deg2rad(POINTS[-1][2]+97.5)
        east=(data['UGRD'][:, -1]*np.cos(ang)+data['VGRD'][:, -1]*np.sin(ang))/.44704
        samples.append((label,float(east[h:h+2].mean())))
    print('Lead',lead,'eligible forecasts',len(by_site),'above ground at 15 and 16 PT',np.sum(by_site,axis=0))
    for group in ['has_flight','xc60','triangle100','triangle120','free100']:
        v=np.array([u for label,u in samples if label[group]])
        if len(v):
            print(group,len(v),'median eastward mph',round(float(np.median(v)),2),
                  'above 8 mph',int((v>8).sum()))


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('root',type=Path)
    p.add_argument('ridgecast')
    args=p.parse_args()
    labels={r['date']:r for r in iter_days(args.ridgecast)}
    for lead in (0,1):
        audit(args.root,labels,lead)
