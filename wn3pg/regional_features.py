"""Shared feature order for the live regional trial and the offline replay."""
import numpy as np


def wind(u,v,pbl):
    speed=np.hypot(u,v)
    return [u.mean(),v.mean(),speed.mean(),speed[-3:].mean()-speed[:3].mean(),
            (speed<4.4704).mean(),pbl.max(),pbl[4]-pbl[1]]


def components(x,level):
    a=np.deg2rad(x['wind_direction_'+level])
    return -x['wind_speed_'+level]*np.sin(a),-x['wind_speed_'+level]*np.cos(a)


def vectors(run,target):
    if 'days' in run:
        x=run['days'][target]
        return wind(*(np.asarray(x[k])[:,0] for k in ('u850','v850','pbl'))),[]
    points={k:{name:np.asarray(a) for name,a in r['days'][target].items()}
            for k,r in run['sites'].items()}
    ridge=points['ridge']
    core=wind(*components(ridge,'850hPa'),ridge['boundary_layer_height'])
    extra=[]
    for site in ('ridge','foothills','ojai'):
        x=points[site]
        u,v=components(x,'10m')
        speed=np.hypot(u,v)
        height=x['geopotential_height_850hPa']
        extra.extend([u.mean(),v.mean(),((v>abs(u)) & (speed<4.4704)).mean(),
                      ((u>abs(v)) & (speed<2.68224)).mean(),
                      v[-3:].mean()-v[:3].mean(),x['cloud_cover_low'].mean(),
                      x['shortwave_radiation'].mean(),x['boundary_layer_height'].max(),
                      (x['temperature_2m']-x['dew_point_2m']).mean(),
                      (x['temperature_2m']-x['temperature_850hPa']).mean(),
                      height.mean()])
    return core,core+extra
