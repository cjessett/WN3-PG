"""Sample 925 hPa and surface pressure. Mask underground levels before use."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path
import os
import numpy as np
import requests
from .regional_hrrr import GRID,tile

POINTS=GRID+[(235,458,-119.38795)]
FIELDS={'UGRD':'925mb/UGRD','VGRD':'925mb/VGRD','TMP':'925mb/TMP','PRES':'surface/PRES'}


def collect(root,day):
    folder=root/'casitas925'/str(day)
    folder.mkdir(exist_ok=True,parents=True)
    for key,field in FIELDS.items():
        path=folder/(key+'.npy')
        if path.exists():
            continue
        try:
            a=tile(day,field,POINTS)
            tmp=path.with_suffix(f'.{os.getpid()}.tmp')
            with tmp.open('wb') as f:
                np.save(f,a,allow_pickle=False)
            tmp.replace(path)
        except requests.RequestException as exc:
            if exc.response is not None and exc.response.status_code in (403,429):
                raise
            print(day,key,type(exc).__name__,flush=True)
            return False
    return True


def above_ground(fields):
    u,v,t,p=[fields[k] for k in FIELDS]
    if any(a.shape!=(48,len(POINTS)) or not np.isfinite(a).all() for a in (u,v,t,p)):
        raise ValueError('Invalid pressure tile')
    return (p>92500)&(p<110000)&(t>200)&(t<340)&(np.hypot(u,v)<120)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('root',type=Path)
    p.add_argument('--workers',type=int,default=6)
    args=p.parse_args()
    days=sorted(date.fromisoformat(f.stem) for f in (args.root/'hrrr-noaa').glob('*.json'))
    if not days:
        raise SystemExit('No HRRR archive')
    with ThreadPoolExecutor(args.workers) as pool:
        print('Complete',sum(pool.map(lambda d:collect(args.root,d),days)),len(days))
