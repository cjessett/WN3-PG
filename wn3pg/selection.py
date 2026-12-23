"""Run python -m wn3pg.selection ZIP_FOLDER RIDGECAST_FOLDER PRIVATE_NPZ."""
import sys
import json
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score, average_precision_score
from .lower_replay import run
from .analogues import neighbours, standardize

GROUPS = dict(wind=[0,1,7,8], temperature=[2,9], humidity=[3,10],
              lapse=[4,11], inversion=[5,12], shear=[6,13], change=[14], persistence=[15])


def evaluate(rows, model):
    results = []
    for lead, rs in rows.items():
        labels, b, s, low, _ = zip(*rs)
        dates = np.array([r["date"] for r in labels])
        b = np.array(b)
        season = np.column_stack((np.ones(len(b)), b[:,-3:-1]))
        keys = sorted(s[0])
        syn = np.array([[r[k] for k in keys] for r in s])
        for j,k in enumerate(keys):
            if k.startswith("z500_"):
                fit = dates < "2025"
                beta = np.linalg.lstsq(season[fit],syn[fit,j],rcond=None)[0]
                syn[:,j] -= season @ beta
                model[f"{lead}_{k}"] = beta
        local = np.delete(b[:,:31],[18,19,20,22,26,27,28,30],axis=1)
        proxy = np.array([r["xc60"] for r in labels])
        for target in ("triangle100","free100"):
            y = np.array([r[target] for r in labels])
            ref = local if target=="triangle100" else np.c_[local,syn]
            original = b[:,:31] if target=="triangle100" else np.c_[b[:,:31],syn]
            full = np.c_[ref,low]
            model[f"{lead}_{target}"] = full
            model[str(lead)] = proxy
            for year in ("2025","2026"):
                train = dates < year
                test = np.char.startswith(dates,year)
                truth = y[test]
                candidates = {"original":original, "no925":ref, "full":full}
                candidates.update({k:np.c_[ref,np.delete(low,idx,axis=1)] for k,idx in GROUPS.items()})
                scores = {k:neighbours(standardize(x,train),train,test,proxy)[0]
                          for k,x in candidates.items()}
                z = standardize(full,train)
                scores["direct"] = neighbours(z,train,test,y)[0]
                scores["logit"] = LogisticRegression(C=.1,max_iter=1000).fit(
                    z[train],y[train]).predict_proba(z[test])[:,1]
                for name,p in scores.items():
                    ix = np.argsort(-p,kind="stable")
                    chosen = ix[:24]
                    row = dict(year=year,lead=int(lead),target=target,name=name,
                               n=int(test.sum()),events=int(truth.sum()),train_events=int(y[train].sum()),
                               auc=roc_auc_score(truth,p),ap=average_precision_score(truth,p),
                               hits=int(truth[chosen].sum()))
                    if name=="full":
                        row["audit"] = [dict(date=r["date"],rank=rank,event=r[target],
                            flights=r["flight_count"],xc=r["xc60"],km=r["top_km"],
                            lapse=low[i][4],wind=np.hypot(*low[i][:2]))
                            for rank,j in enumerate(ix,1) for i in [np.flatnonzero(test)[j]]
                            for r in [labels[i]] if rank<=24 or r[target]]
                    results.append(row)
    return results


if __name__ == "__main__":
    model = {}
    training = run(sys.argv[1],sys.argv[2],lambda rs:rs)
    report = evaluate(training,model)
    from .outlook import enrich
    enrich(model,training)
    np.savez_compressed(sys.argv[3],**model)
    print(json.dumps(report,allow_nan=False))
