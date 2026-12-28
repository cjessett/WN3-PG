"""Private NOAA HRRR forecast backfill, one tile per variable per 12Z cycle."""
import argparse
from datetime import date, timedelta, time, datetime, UTC
import json
import os
from pathlib import Path

import numpy as np
import requests
from numcodecs import blosc

from .regional import PT

# HRRR CONUS indices from xc-forecaster/config/points.json, tile y=3 x=1.
GRID = [(226,462,-119.70265),(228,461,-119.62544),(231,460,-119.52255),
        (235,459,-119.38795),(239,459,-119.261),(247,454,-118.96908)]
FIELDS = ['850mb/UGRD','850mb/VGRD','surface/HPBL']


def tile(day,field):
    key=day.strftime('%Y%m%d')
    url=f'https://hrrrzarr.s3.amazonaws.com/sfc/{key}/{key}_12z_fcst.zarr/{field}/{field}/0.3.1'
    r=requests.get(url,timeout=45)
    r.raise_for_status()
    raw=blosc.decompress(r.content)
    dtype={48*150*150*2:'<f2',48*150*150*4:'<f4'}.get(len(raw))
    if not dtype:
        raise ValueError('Unexpected HRRR tile')
    cube=np.frombuffer(raw,dtype).reshape(48,150,150)
    return np.stack([cube[:,y-450,x-150] for x,y,_ in GRID],axis=1).astype(float)


def extract(day):
    init=datetime.combine(day,time(12),UTC)
    u,v,depth=[tile(day,k) for k in FIELDS]
    if not (np.all(np.hypot(u,v)<120) and np.all((depth>=0)&(depth<15000))):
        raise ValueError('Invalid HRRR forecast values')
    angle=np.sin(np.deg2rad(38.5))*np.deg2rad([lon+97.5 for _,_,lon in GRID])
    east=u*np.cos(angle)+v*np.sin(angle)
    north=v*np.cos(angle)-u*np.sin(angle)
    days={}
    for offset in (0,1):
        target=day+timedelta(days=offset)
        first=datetime.combine(target,time(8),PT).astimezone(UTC)
        index=int((first-init).total_seconds()/3600)-1
        days[str(target)]={k:np.round(a[index:index+10],3).tolist()
                           for k,a in [('u850',east),('v850',north),('pbl',depth)]}
    return dict(init=init.isoformat(),model='hrrr-noaa',days=days)


def save(root,day):
    path=Path(root)/'hrrr-noaa'/f'{day}.json'
    if path.exists():
        return 'cached'
    path.parent.mkdir(parents=True,exist_ok=True)
    temp=path.with_suffix(f'.{os.getpid()}.tmp')
    temp.write_text(json.dumps(extract(day),allow_nan=False))
    temp.replace(path)
    return 'saved'


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('root')
    p.add_argument('start',type=date.fromisoformat)
    p.add_argument('end',type=date.fromisoformat)
    p.add_argument('--limit',type=int,default=10)
    args=p.parse_args()
    attempted=failed=0
    for i in range((args.end-args.start).days+1):
        day=args.start+timedelta(days=i)
        if (6<=day.month<=9 and (day.month,day.day)!=(9,30)) or attempted>=args.limit:
            continue
        try:
            if save(args.root,day)=='saved':
                attempted+=1
                print(day,'saved',flush=True)
        except (ValueError,requests.RequestException,RuntimeError) as exc:
            failed+=1
            attempted+=1
            print(day,type(exc).__name__,flush=True)
            if failed>=3:
                break
    if failed:
        raise SystemExit(f'{failed} missing cycles')
