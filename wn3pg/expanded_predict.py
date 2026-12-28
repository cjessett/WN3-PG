"""Private scoring of one archived 12 UTC forecast. No publication call."""
import argparse
from datetime import date, timedelta
import json
from pathlib import Path

import joblib
import numpy as np

from .expanded_features import load
from .expanded_model import blend, score
from .regional_features import vectors


def estimate(model,day,x,wn3=None,rrfs=None):
    lead=model['lead']
    if model['version']!='hrrr-expanded-v1' or lead not in (0,1):
        raise ValueError('Wrong HRRR model')
    if day<=date.fromisoformat(model['as_of']):
        raise ValueError('Choose a cycle after the model fitting date')
    target=str(day+timedelta(days=lead))
    init=str(day)+'T12:00:00+00:00'
    out={k:float(v[0]) for k,v in score(model,{target:x},[target]).items()}
    if rrfs is not None:
        if rrfs['init']!=init or rrfs['model']!='rrfs':
            raise ValueError('Wrong RRFS cycle')
        z=vectors(rrfs,target)[1]
        out['rrfs']=float(model['rrfs'].predict_proba([z])[0,1])
    if wn3 is not None:
        if (wn3['init']!=init or wn3['target']!=target or wn3['offset']!=lead
                or 'components' in wn3):
            raise ValueError('Expected a matching direct WN3 cycle')
        raw=[wn3['scores'][k] for k in ('triangle100','free100')]
        if not all(np.isfinite(v) and 0<=v<=1 for v in raw):
            raise ValueError('Invalid WN3 scores')
        out['wn3_raw']=max(raw)
        out.update(blend(out['xc60'],out['wn3_raw'],out.get('rrfs')))
    return dict(init=init,target=target,lead=lead,experimental=True,scores=out)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('root',type=Path)
    p.add_argument('model',type=Path,help='Trusted local training output only')
    p.add_argument('day',type=date.fromisoformat,help='12 UTC initialization date')
    p.add_argument('--wn3',type=Path,help='Private WN3 daily row for the same lead')
    p.add_argument('--rrfs',type=Path,help='Regional RRFS single-run file for this cycle')
    args=p.parse_args()
    model=joblib.load(args.model)
    lead=model['lead']
    data,missing=load(args.root,only=args.day)
    target=str(args.day+timedelta(days=lead))
    if target not in data[lead]:
        raise SystemExit(f'No complete HRRR row for {target}: {missing}')
    result=estimate(model,args.day,data[lead][target],
                    json.loads(args.wn3.read_text()) if args.wn3 else None,
                    json.loads(args.rrfs.read_text()) if args.rrfs else None)
    print(json.dumps(result,allow_nan=False))
