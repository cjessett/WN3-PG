"""One-day diagnostic of HRRR 12Z return winds just south of Casitas ridge."""
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC,date,datetime,time
import argparse
import numpy as np
import requests

from .regional import PT


def interpolate(terrain,z,u,v):
    target=3000*.3048
    if not terrain<z[0]<=target<=z[1] or z[0]>=z[1]:
        raise ValueError('No above-ground bracket for 3000 ft MSL')
    rot=np.sin(np.deg2rad(38.5))*np.deg2rad(-119.38795+97.5)
    return float((np.interp(target,z,u)*np.cos(rot)+np.interp(target,z,v)*np.sin(rot))/.44704)


def sample(day,hour):
    import eccodes as ec
    lead=int((datetime.combine(day,time(hour),PT)-datetime.combine(day,time(12),UTC)).total_seconds()/3600)
    url=(f'https://noaa-hrrr-bdp-pds.s3.amazonaws.com/hrrr.{day:%Y%m%d}/conus/'
         f'hrrr.t12z.wrfprsf{lead:02d}.grib2')
    idx=requests.get(url+'.idx',timeout=25)
    idx.raise_for_status()
    lines=idx.text.splitlines()

    def read(var):
        i=next(i for i,l in enumerate(lines) if ':'+var+':' in l)
        a,b=[int(lines[j].split(':')[1]) for j in (i,i+1)]
        with requests.get(url,headers={'Range':f'bytes={a}-{b-1}'},timeout=40,stream=True) as r:
            r.raise_for_status()
            if r.status_code!=206 or not r.headers.get('Content-Range','').startswith(f'bytes {a}-{b-1}/'):
                raise ValueError('Wrong GRIB range')
            g=ec.codes_new_from_message(r.content)
        try:
            expected=dict(Nx=1799,Ny=1059,scanningMode=64,dataDate=int(day.strftime('%Y%m%d')),
                          dataTime=1200,endStep=lead)
            if not var.startswith('HGT'):
                expected['uvRelativeToGrid']=1
            if any(ec.codes_get(g,k)!=v for k,v in expected.items()):
                raise ValueError('Unexpected field metadata')
            return float(ec.codes_get_elements(g,'values',[458*1799+235])[0])
        finally:
            ec.codes_release(g)

    def get(var):
        for attempt in range(3):
            try:
                return read(var)
            except requests.RequestException as exc:
                if attempt==2 or (exc.response is not None and exc.response.status_code<500):
                    raise
                from time import sleep
                sleep(2**attempt)

    names=['HGT:surface']+[f'{var}:{level} mb' for var in ('HGT','UGRD','VGRD') for level in (925,900)]
    with ThreadPoolExecutor(4) as pool:
        terrain,a,b,u,w,v,y=pool.map(get,names)
    return interpolate(terrain,[a,b],[u,w],[v,y])


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('day',type=date.fromisoformat)
    args=p.parse_args()
    for h in (15,16):
        print(h,'PT eastward mph',sample(args.day,h))
