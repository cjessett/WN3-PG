"""Export fitted trees without executable serialization or training rows."""
import json
from pathlib import Path
import joblib
import numpy as np
from .expanded_model import trial, load, iter_days, SEASONS

def trees(m):
    return dict(initial=float(m.init_.constant_.item()) if hasattr(m.init_,'constant_')
                else float(np.log(m.init_.class_prior_[1]/m.init_.class_prior_[0])),
                rate=m.learning_rate,trees=[
                  list(zip(t.feature.tolist(),t.threshold.tolist(),t.children_left.tolist(),
                           t.children_right.tolist(),t.value.ravel().tolist()))
                  for t in (e.tree_ for e in m.estimators_[:,0])])

if __name__=='__main__':
    import sys
    root,raw,ridge,folder=sys.argv[1:]
    labels={r['date']:r for r in iter_days(ridge)}
    features,missing=load(Path(root))
    if missing:
        raise ValueError('Incomplete archive')
    ref=[]
    for a,b in SEASONS:
        rows,_=trial(json.loads(Path(raw).read_text())['0'],features[0],labels,0,a,b)
        ref.extend(r['blend_raw'] for r in rows)
    assert len(ref)==380
    out=dict(reference=sorted(ref))
    for lead in (0,1):
        m=joblib.load(Path(folder)/f'hrrr-2026-12-28-d{lead}.joblib')
        out[str(lead)]={'columns':m['columns'],'launch':trees(m['models']['launch'])}
        if lead==0:
            out['0']['xc60']=trees(m['models']['xc60'])
    Path('wn3pg/short.json').write_text(json.dumps(out,allow_nan=False,separators=(',',':'))+'\n')
