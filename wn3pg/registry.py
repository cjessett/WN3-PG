"""Version the private comparison pointer. No write access to the public model path."""
import argparse
import json
from datetime import UTC,datetime
from .retrain import ROOT, encode, save_once, unpack


def switch(bucket, expected, candidate=None):
    pointer = bucket.blob(ROOT+"/shadow.json")
    if pointer.exists():
        pointer.reload()
        generation = int(pointer.generation)
        old = json.loads(pointer.download_as_bytes(if_generation_match=generation))
    else:
        generation, old = 0, {}
    if generation != expected:
        raise ValueError("Stale shadow pointer")
    if candidate is None:
        candidate = old.get("previous")
        if not candidate:
            raise ValueError("No previous challenger")
    key = candidate["candidate"]
    raw = bucket.blob(f"{ROOT}/models/{key}.npz").download_as_bytes()
    unpack(raw,key)
    meta = {k:candidate[k] for k in ("candidate","model","extension","revision","run","code")}
    meta["frozen"] = datetime.now(UTC).isoformat()
    if old:
        meta["previous"] = {k:v for k,v in old.items() if k!="previous"}
        save_once(bucket,f"{ROOT}/history/{generation}.json",encode(old))
    pointer.upload_from_string(encode(meta),if_generation_match=generation)
    return meta


if __name__=="__main__":
    from .cloud_cache import bucket
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--generation",type=int,required=True)
    parser.add_argument("--run",help="YYYY-MM to select, omit to restore previous")
    args=parser.parse_args()
    store=bucket()
    selected=None
    if args.run:
        selected=json.loads(store.blob(f"{ROOT}/runs/{args.run}.json").download_as_bytes())
    print(switch(store,args.generation,selected)["candidate"])
