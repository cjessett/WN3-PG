"""Archive single 12 UTC forecasts, never analyses or stitched forecasts."""
import argparse
import json
import math
import os
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import requests

PT = ZoneInfo('America/Los_Angeles')
POINTS = {'ridge': (34.4944,-119.7125), 'foothills': (34.45,-119.714),
          'ojai': (34.486,-119.291)}
FIELDS = ['wind_speed_10m','wind_direction_10m','wind_speed_850hPa','wind_direction_850hPa',
          'temperature_2m','dew_point_2m','temperature_850hPa','geopotential_height_850hPa',
          'shortwave_radiation','cloud_cover_low','boundary_layer_height']
LIMIT = {'hrrr':48,'rrfs':84}
URL = 'https://single-runs-api.open-meteo.com/v1/forecast'


def parse(data, model, day):
    init = datetime.combine(day,time(12),UTC)
    if len(data)!=len(POINTS):
        raise ValueError('Incomplete transect')
    sites={}
    for (site,(lat,lon)),r in zip(POINTS.items(),data,strict=True):
        if (r['utc_offset_seconds'] or abs(r['latitude']-lat)>.05 or abs(r['longitude']-lon)>.05
                or r['hourly_units']['wind_speed_10m']!='m/s'
                or r['hourly_units']['wind_speed_850hPa']!='m/s'):
            raise ValueError('Unexpected location, timezone or wind units')
        h=r['hourly']
        by_hour={t:i for i,t in enumerate(h['time'])}
        if len(by_hour)!=len(h['time']) or h['time'][0]!=day.isoformat()+'T12:00':
            raise ValueError('Unexpected initialization')
        sites[site]={'grid':[r['latitude'],r['longitude'],r['elevation']],'days':{}}
        for lead in range(4):
            target=day+timedelta(days=lead)
            hours=[datetime.combine(target,time(hour),PT).astimezone(UTC) for hour in range(8,17 if lead==3 else 18)]
            if hours[-1]>init+timedelta(hours=LIMIT[model]):
                break
            indices=[by_hour[t.strftime('%Y-%m-%dT%H:00')] for t in hours]
            values={k:[h[k][i] for i in indices] for k in FIELDS}
            if any(v is None or not math.isfinite(v) for col in values.values() for v in col):
                raise ValueError(f'Incomplete {site} D+{lead}')
            sites[site]['days'][str(target)]=values
    return dict(model=model,init=init.isoformat(),sites=sites)


def fetch(model,day):
    params=dict(latitude=','.join(str(p[0]) for p in POINTS.values()),
                longitude=','.join(str(p[1]) for p in POINTS.values()),
                models=f'ncep_{model}_conus',run=f'{day}T12:00',wind_speed_unit='ms',
                hourly=','.join(FIELDS))
    r=requests.get(URL,params=params,timeout=30)
    r.raise_for_status()
    return parse(r.json(),model,day)


def collect(day,model,root=None,bucket=None):
    key=f'{model}/{day}.json'
    if bucket is not None:
        blob=bucket.blob('wn3pg/regional/v1/'+key)
        if blob.exists():
            return 'cached'
    else:
        path=Path(root)/key
        if path.exists():
            return 'cached'
    payload=json.dumps(fetch(model,day),allow_nan=False,separators=(',',':'))
    if bucket is not None:
        blob.upload_from_string(payload,if_generation_match=0,content_type='application/json')
    else:
        path.parent.mkdir(exist_ok=True,parents=True)
        tmp=path.with_suffix(f'.{os.getpid()}.tmp')
        tmp.write_text(payload)
        tmp.replace(path)
    return 'saved'


def archive_recent(bucket,now):
    # Allow publication latency, then retry missing runs on future executions.
    delay=15 if os.getenv('REGIONAL_SHADOW')=='1' else 16
    end=(now.astimezone(UTC)-timedelta(hours=delay)).date()
    for age in (0,1):
        day=end-timedelta(days=age)
        for model in LIMIT:
            try:
                print('Regional',day,model,collect(day,model,bucket=bucket))
            except Exception as exc:
                print('Regional missing',day,model,type(exc).__name__)
                if getattr(getattr(exc,'response',None),'status_code',None)==429:
                    return


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('root')
    p.add_argument('start',type=date.fromisoformat)
    p.add_argument('end',type=date.fromisoformat)
    p.add_argument('models',nargs='+',choices=list(LIMIT))
    args=p.parse_args()
    failed=0
    for i in range((args.end-args.start).days+1):
        day=args.start+timedelta(days=i)
        for model in args.models:
            try:
                print(day,model,collect(day,model,args.root),flush=True)
            except Exception as exc:
                print(day,model,str(exc)[:80],flush=True)
                failed+=1
                if getattr(getattr(exc,'response',None),'status_code',None)==429:
                    raise
    if failed:
        raise SystemExit(f'{failed} missing runs')
