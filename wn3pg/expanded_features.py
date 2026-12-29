"""Turn compact HRRR 12 UTC tiles into one vector per local target day."""
from datetime import date, timedelta
import json

import numpy as np

from .expanded_archive import FIELDS
from .expanded_solar import noon
from .regional_hrrr import corridor
from .regional_hrrr import GRID

# Approximate model surface elevations from xc-forecaster/config/points.json.
# Use height differences only as a stability proxy over the model terrain.
TERRAIN=np.array([953,788,893,1123,951,444])
ANGLE=np.sin(np.deg2rad(38.5))*np.deg2rad([lon+97.5 for _,_,lon in GRID])
SITES={'ridge':slice(0,1),'central':slice(1,4),'east':slice(4,6)}
BOUNDS={'ug':(-120,120),'vg':(-120,120),'t2':(200,340),'td':(160,330),
        'cloud':(0,100),'t850':(190,330),'z850':(1150,1850),'heat':(-1800,1800)}


def surface_wind(ug,vg):
    return ug*np.cos(ANGLE)+vg*np.sin(ANGLE),vg*np.cos(ANGLE)-ug*np.sin(ANGLE)


def features(base,fields,solar):
    core=corridor(base)
    for k,(lo,hi) in BOUNDS.items():
        a=fields[k]
        if a.shape!=(10,6) or not ((a>=lo)&(a<=hi)).all():
            raise ValueError(f'Invalid {k}')
    if solar.shape!=(6,) or not ((solar>=0)&(solar<1600)).all():
        raise ValueError('Invalid noon solar')
    u,v=surface_wind(fields['ug'],fields['vg'])
    speed=np.hypot(u,v)
    south=(v>abs(u))&(speed<4.4704)
    west=(u>abs(v))&(speed<2.68224)
    t=fields['t2']
    dew_gap=np.maximum(t-fields['td'],0)
    lapse=1000*(t-fields['t850'])/(fields['z850']-TERRAIN)
    shear=np.hypot(u-base['u850'],v-base['v850'])
    row={f'core_{i}':x for i,x in enumerate(core)}
    for name,j in SITES.items():
        cols=dict(u_am=u[1:4,j].mean(),v_am=v[1:4,j].mean(),
                  u_pm=u[5:9,j].mean(),v_pm=v[5:9,j].mean(),
                  light_south=south[:,j].mean(),light_west=west[:,j].mean(),
                  wind_growth=speed[6:9,j].mean()-speed[:3,j].mean(),
                  shear=shear[2:8,j].mean(),morning_cloud=fields['cloud'][:4,j].mean(),
                  afternoon_cloud=fields['cloud'][5:9,j].mean(),
                  solar_noon=solar[j].mean(),sensible=fields['heat'][2:8,j].mean(),
                  dew_gap=dew_gap[2:8,j].mean(),temperature=t[4,j].mean(),
                  warming=(t[4,j]-t[0,j]).mean(),lapse=lapse[2:8,j].mean(),
                  lapse_growth=(lapse[5,j]-lapse[0,j]).mean())
        row.update({name+'_'+k:value for k,value in cols.items()})
    row.update(corridor_light=(speed<4.4704).all(axis=1).mean(),
               corridor_cloud=fields['cloud'][2:8].mean(axis=0).max(),
               corridor_heat=fields['heat'][2:8].mean(axis=0).min(),
               onshore_change=v[5:8,0].mean()-v[:3,0].mean())
    return {key:float(val) for key,val in row.items()}


def load(root,only=None,*,extend=None):
    rows={0:{},1:{}}
    skipped={}
    for path in sorted((root/'hrrr-noaa').glob('*.json')):
        day=date.fromisoformat(path.stem)
        if only is not None and day!=only:
            continue
        base=json.loads(path.read_text())
        if base['model']!='hrrr-noaa' or base['init']!=str(day)+'T12:00:00+00:00':
            raise ValueError(f'Unmatched HRRR cycle {path}')
        folder=root/'hrrr-extra-v1'/path.stem
        arrays={k:np.load(folder/(k+'.npy'),allow_pickle=False)
                for k in FIELDS if (folder/(k+'.npy')).exists()}
        if any(a.shape!=(48,6) for a in arrays.values()):
            raise ValueError(f'Unexpected matrix for {day}')
        for lead in (0,1):
            target=day+timedelta(days=lead)
            if 6<=target.month<=9:
                continue
            idx=noon(day,lead)-1  # tile starts at forecast hour one
            try:
                solar=(arrays['solar'][idx] if 'solar' in arrays else
                       np.load(folder/f'noon{lead}.npy',allow_pickle=False))
                data={k:arrays[k][idx-4:idx+6] for k in BOUNDS}
                run=base['days'][str(target)]
                row=features(run,data,solar)
                if extend:
                    row.update(extend(run,data))
                rows[lead][str(target)]=row
            except (KeyError,ValueError,FileNotFoundError) as exc:
                skipped[f'{day}/d{lead}']=str(exc)
    return rows,skipped
