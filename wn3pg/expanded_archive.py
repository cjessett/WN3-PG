"""Resumable HRRR 12Z features for the six sites in regional_hrrr.GRID."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import date
import os
from pathlib import Path
from time import sleep

import numpy as np
import requests

from .regional_hrrr import tile

FIELDS = {'ug':'10m_above_ground/UGRD','vg':'10m_above_ground/VGRD',
          't2':'2m_above_ground/TMP','td':'2m_above_ground/DPT',
          'solar':'surface/DSWRF','cloud':'low_cloud_layer/LCDC',
          't850':'850mb/TMP','z850':'850mb/HGT','heat':'surface/SHTFL'}


def collect(root,day):
    dest=root/'hrrr-extra-v1'/str(day)
    dest.mkdir(parents=True,exist_ok=True)
    missing=[]
    for key,field in FIELDS.items():
        file=dest/(key+'.npy')
        if file.exists() or (key=='solar' and all((dest/f'noon{i}.npy').exists() for i in (0,1))):
            continue
        for attempt in range(3):
            try:
                a=tile(day,field)
                break
            except (ValueError,RuntimeError,requests.RequestException) as e:
                status=getattr(getattr(e,'response',None),'status_code',None)
                if status in (403,429):
                    raise
                if status==404 or attempt==2:
                    missing.append((key,status or type(e).__name__))
                    a=None
                    break
                sleep(2**attempt)
        if a is not None:
            tmp=file.with_suffix(f'.{os.getpid()}.tmp')
            with tmp.open('wb') as f:
                np.save(f,a,allow_pickle=False)
            tmp.replace(file)
    print(day,missing or 'complete',flush=True)
    return not missing


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('root',type=Path)
    p.add_argument('--workers',type=int,default=6)
    args=p.parse_args()
    days=sorted(date.fromisoformat(f.stem) for f in (args.root/'hrrr-noaa').glob('*.json'))
    if not days:
        raise SystemExit('Run regional_hrrr first')
    # Interleave seasons so partial runs cover all six years.
    days.sort(key=lambda d:(d.day,d.month,d.year))
    with ThreadPoolExecutor(args.workers) as pool:
        results=list(pool.map(lambda d:collect(args.root,d),days))
    print('Complete',sum(results),'of',len(days))
