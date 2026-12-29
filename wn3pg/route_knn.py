"""Private route analogs. Requires only numpy at inference."""
import numpy as np


def progression(run):
    # Hours 08 through 17 PT. These are upper winds, never 3,000 ft.
    u,v,p=[np.asarray(run[k]) for k in ('u850','v850','pbl')]
    speed=np.hypot(u,v)
    light=speed<7*.44704
    return dict(early_light=light[1:4,0:2].mean(),
                outbound_light=light[3:6,2:5].mean(),
                turn_light=light[5:7,4:].mean(),
                return_light=light[7:9,2:4].mean(),
                return_west=u[7:9,3].mean(),
                late_depth=p[7:9,:4].min(),
                duration=light[1:9].all(axis=1).mean(),
                shift=float((u[1:3,0].mean()<0 or v[1:3,0].mean()<0)
                            and v[3:6,0].mean()>0 and light[1:6,0].all()))


def augment(run,data):
    from .expanded_features import TERRAIN
    x={'route_'+k:v for k,v in progression(run).items()}
    lapse=1000*(data['t2']-data['t850'])/(data['z850']-TERRAIN)
    # 08 to 17 Pacific. Lapse and heat are proxies, not observed lift.
    for name,hours,cells in [('launch',slice(1,4),slice(0,2)),
                             ('east',slice(4,7),slice(3,6)),
                             ('home',slice(7,9),slice(1,4))]:
        x['enh_'+name+'_lapse']=lapse[hours,cells].min()
        x['enh_'+name+'_heat']=data['heat'][hours,cells].mean()
    x['enh_weakest']=lapse[3:8].min(axis=1).mean()
    x['enh_late_change']=(lapse[8,:4]-lapse[5,:4]).mean()
    x['enh_late_cloud']=data['cloud'][7:9,:4].mean()
    return x


def weights(columns,variant):
    def value(k):
        if k.startswith('enh_'):
            return 3 if variant=='enhanced' else 0
        if k.startswith('route_'):
            return 3 if variant in ('route','enhanced') else 0
        return 3 if variant!='plain' and ('lapse' in k or 'light' in k) else 1
    return np.array([value(k) for k in columns])


def analogs(x,y,point,weights,counts):
    d=np.sqrt(((x-point)**2)@weights)
    order=np.argsort(d,kind='stable')[:max(counts)]
    if len(order)<max(counts) or not np.isfinite(d).all():
        raise ValueError('Invalid analog library')
    w=1/np.maximum(d[order],1e-12)
    if d[order[0]]==0:
        w=(d[order]==0).astype(float)
    return {k:float(np.average(y[order[:k]],weights=w[:k])) for k in counts}
