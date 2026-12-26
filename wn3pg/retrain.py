"""Private immutable KNN challenger. The incumbent's transforms never change."""
from collections import Counter
from datetime import datetime, timedelta
import hashlib
import io
import json
import numpy as np
from . import outlook
from .labels import PACIFIC
from .daily import rank, public_row

ROOT = "wn3pg/retrain/v1"
TARGETS = ("triangle100", "free100")


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def encode(data):
    return json.dumps(data, sort_keys=True, separators=(",",":"), allow_nan=False).encode()


def validate(m):
    leads = [k for k in m if k.isdigit()]
    if not leads or not set(leads) <= set("01234567"):
        raise ValueError("Unsupported lead")
    for k in leads:
        n = len(m[k])
        if n<16 or not np.isin(m[k],[0,1]).all():
            raise ValueError("Invalid training labels")
        shapes = {k:(n,), k+"_type":(n,), k+"_launch":(n,)}
        for target,size in zip(TARGETS,(39,57)):
            shapes[k+"_"+target] = (n,size)
            shapes[k+"_"+target+"_ref"] = (n,)
        if any(m[name].shape!=shape for name,shape in shapes.items()):
            raise ValueError("Wrong library dimensions")
        if not np.isin(m[k+"_type"],[-1,0,1]).all():
            raise ValueError("Invalid routes")
    if not all(np.isfinite(v).all() for v in m.values()):
        raise ValueError("Nonfinite model")


def unpack(raw, expected):
    if digest(raw)!=expected:
        raise ValueError("Wrong candidate checksum")
    with np.load(io.BytesIO(raw),allow_pickle=False) as data:
        m = dict(data)
    validate(m)
    return m


def predict(m, row):
    def score(o, part):
        x = part["inputs"]
        return dict(inputs=x,scores={t:rank(m,o,t,x[t]) for t in TARGETS})
    o = row["offset"]
    if "components" in row:
        new = dict(offset=o,components={k:score(int(k),v) for k,v in row["components"].items()})
    else:
        new = dict(offset=o,**score(o,row))
    return public_row(m,new)


def eligible(row, asof, incumbent, extension):
    init = datetime.fromisoformat(row["init"])
    issued = datetime.fromisoformat(row["issued_utc"])
    target = datetime.fromisoformat(row["target"]).date()
    if init.utcoffset()!=timedelta(0) or init.hour!=12 or init.minute or init.second:
        return "cycle"
    if issued<init or issued>=datetime.fromisoformat(row["cutoff"]) or issued>asof:
        return "issuance"
    if issued>=datetime.combine(target,datetime.min.time(),PACIFIC)+timedelta(hours=11):
        return "late"
    if target!=init.date()+timedelta(days=row["offset"]):
        return "alignment"
    if target<datetime(2026,12,22).date() or 6<=target.month<=9:
        return "outside_extension"
    if target>asof.astimezone(PACIFIC).date()-timedelta(days=2):
        return "pending"
    if row["model"]!=incumbent or row.get("extension")!=extension:
        return "version"
    return None


def build(base, rows, labels, asof, incumbent, extension):
    validate(base)
    chosen, exclusions = {}, Counter()
    for r in rows:
        reason = eligible(r,asof,incumbent,extension)
        if reason is None and "components" in r:
            reason = "blend"
        if reason is None and r["target"] not in labels:
            reason = "missing_label"
        if reason:
            exclusions[reason]+=1
            continue
        key = (r["offset"],r["target"])
        if key in chosen:
            raise ValueError("Duplicate issuance")
        if any(value!=r.get("base_public",r["public"])[k] for k,value in predict(base,r).items()):
            raise ValueError("Incumbent replay mismatch")
        chosen[key] = r
    model = dict(base)
    for o in sorted({key[0] for key in chosen}):
        k = str(o)
        group = [r for (lead,_),r in sorted(chosen.items()) if lead==o]
        outcomes = [labels[r["target"]] for r in group]
        for t in TARGETS:
            name = k+"_"+t
            model[name] = np.vstack([base[name],*[r["inputs"][t] for r in group]])
        model[k] = np.append(base[k],[y["xc60"] for y in outcomes])
        history = [({"xc60":y, "launch_minutes":[] if l<0 else [l],
                     "top_triangle":route},) for y,l,route in
                   zip(base[k],base[k+"_launch"],base[k+"_type"])]
        outlook.enrich(model,{k:history+[(y,) for y in outcomes]})
    metadata = dict(count=len(chosen), excluded=dict(exclusions),
                    dates=sorted({d for _,d in chosen}),
                    latest_training_flight=max((d for _,d in chosen if labels[d]["has_flight"]),default=None),
                    input_hash=digest(encode([(key,r["inputs"],labels[key[1]])
                                              for key,r in sorted(chosen.items())])))
    if not chosen:
        return None,metadata
    validate(model)
    stream = io.BytesIO()
    np.savez_compressed(stream,**{k:model[k] for k in sorted(model)})
    return stream.getvalue(),metadata


def save_once(bucket, key, raw):
    blob = bucket.blob(key)
    if not blob.exists():
        blob.upload_from_string(raw,if_generation_match=0)
    elif blob.download_as_bytes()!=raw:
        raise ValueError("Immutable object already exists")


def shadow(bucket, init, incumbent, extension):
    """Pin an already frozen candidate to the whole cycle. Never load it for serving."""
    if init.hour!=12:
        return None
    blob = bucket.blob(ROOT+"/shadow.json")
    if not blob.exists():
        return None
    meta = json.loads(blob.download_as_bytes())
    if (meta["model"]!=incumbent or meta["extension"]!=extension
            or datetime.fromisoformat(meta["frozen"])>=init):
        return None
    key = meta["candidate"]
    raw = bucket.blob(f"{ROOT}/models/{key}.npz").download_as_bytes()
    return key,unpack(raw,key)
