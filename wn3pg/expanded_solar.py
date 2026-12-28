"""Fill missing noon shortwave with the same 12Z HRRR forecast in GRIB2."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, time, timedelta, UTC
import os
from pathlib import Path
from time import sleep

import numpy as np
import requests

from .regional import PT
from .regional_hrrr import GRID


def noon(day,offset):
    valid=datetime.combine(day+timedelta(days=offset),time(12),PT)
    return int((valid-datetime.combine(day,time(12),UTC)).total_seconds()/3600)


def decode(body,day,lead):
    import eccodes as ec
    g=ec.codes_new_from_message(body)
    try:
        expected=dict(shortName='sdswrf',units='W m**-2',dataDate=int(day.strftime('%Y%m%d')),
                      dataTime=1200,stepType='instant',endStep=lead,Nx=1799,Ny=1059,scanningMode=64)
        if any(ec.codes_get(g,k)!=v for k,v in expected.items()):
            raise ValueError('Unexpected solar field')
        a=np.array(ec.codes_get_elements(g,'values',[y*1799+x for x,y,_ in GRID]))
        if not ((a>=0)&(a<1600)).all():
            raise ValueError('Invalid solar flux')
        return a
    finally:
        ec.codes_release(g)


def fetch(day,lead):
    url=(f'https://noaa-hrrr-bdp-pds.s3.amazonaws.com/hrrr.{day:%Y%m%d}/conus/'
         f'hrrr.t12z.wrfsfcf{lead:02d}.grib2')
    idx=requests.get(url+'.idx',timeout=50)
    idx.raise_for_status()
    lines=idx.text.splitlines()
    [(start,end)]=[(int(a.split(':')[1]),int(b.split(':')[1])-1)
                   for a,b in zip(lines,lines[1:]) if ':DSWRF:surface:' in a]
    if not 0<end-start<10_000_000:
        raise ValueError('Invalid solar interval')
    with requests.get(url,headers={'Range':f'bytes={start}-{end}'},stream=True,timeout=60) as r:
        r.raise_for_status()
        if r.status_code!=206 or not r.headers.get('Content-Range','').startswith(f'bytes {start}-{end}/'):
            raise ValueError('Wrong range')
        return decode(r.content,day,lead)


def collect(root,day):
    dest=root/'hrrr-extra-v1'/str(day)
    dest.mkdir(parents=True,exist_ok=True)
    if (dest/'solar.npy').exists():
        return True
    missing=[]
    for offset in (0,1):
        path=dest/f'noon{offset}.npy'
        if path.exists():
            continue
        for attempt in range(3):
            try:
                a=fetch(day,noon(day,offset))
                tmp=path.with_suffix(f'.{os.getpid()}.tmp')
                with tmp.open('wb') as f:
                    np.save(f,a,allow_pickle=False)
                tmp.replace(path)
                break
            except (requests.RequestException,ValueError,RuntimeError) as e:
                status=getattr(getattr(e,'response',None),'status_code',None)
                if status in (403,429):
                    raise
                if status==404 or attempt==2:
                    missing.append((offset,status or str(e)[:80]))
                    break
                sleep(2**attempt)
    print(day,missing or 'complete',flush=True)
    return not missing


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('root',type=Path)
    p.add_argument('--workers',type=int,default=4)
    p.add_argument('--through',type=date.fromisoformat,default=date.max)
    args=p.parse_args()
    days=sorted(date.fromisoformat(f.stem) for f in (args.root/'hrrr-noaa').glob('*.json'))
    days.sort(key=lambda d:(d.day,d.month,d.year))
    with ThreadPoolExecutor(args.workers) as pool:
        list(pool.map(lambda d:collect(args.root,d),[d for d in days if d<=args.through]))
