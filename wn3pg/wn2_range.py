"""Read one small WN2 temperature block per year, with no whole-chunk fallback."""
import json
import struct
import subprocess
from urllib.parse import quote
from urllib.request import Request, urlopen
from urllib.error import HTTPError

import numpy as np
from numcodecs import get_codec

from .wn2_probe import ROOT, API, PERIODS

CAP = 2**20


def fetch(token, path, start=0, length=CAP, small=False):
    if not path.startswith(ROOT) or not 0 < length <= CAP:
        raise ValueError("Unexpected path or byte count")
    headers = {"Authorization": "Bearer " + token}
    if not small:
        headers["Range"] = f"bytes={start}-{start+length-1}"
    req = Request(API + "/" + quote(path, safe="") + "?alt=media", headers=headers)
    with urlopen(req, timeout=45) as response:
        if not small and (response.status != 206 or not response.headers.get(
            "Content-Range", "").startswith(f"bytes {start}-{start+length-1}/")):
            raise ValueError("Range unsupported, stopped before reading body")
        data = response.read(length+1)
    if len(data)>length or (not small and len(data)!=length):
        raise ValueError("Unexpected response size")
    return data


def scalar(read, meta, index):
    """Return one item and stored chunk size. Blosc offsets may be unordered."""
    dtype=np.dtype(meta["dtype"])
    if dtype.kind!="f" or meta.get("filters") or meta.get("order")!="C":
        raise ValueError("Unsupported array layout")
    raw=int(np.prod(meta["chunks"]))*dtype.itemsize
    offset=index*dtype.itemsize
    if not 0<=offset<raw:
        raise ValueError("Outside chunk")
    codec=meta["compressor"]
    if codec is None:
        return np.frombuffer(read(offset,dtype.itemsize),dtype)[0],raw
    if codec["id"]!="blosc":
        raise ValueError("Not independently addressable Blosc blocks")
    header=read(0,16)
    version,_,flags,_,size,block,stored=struct.unpack("<4B3I",header)
    if version!=2 or size!=raw or not block or block%dtype.itemsize:
        raise ValueError(f"Unexpected header version={version} size={size} block={block}")
    if flags&2:
        return np.frombuffer(read(16+offset,dtype.itemsize),dtype)[0],stored
    n=(size+block-1)//block
    if block>CAP or 4*n>CAP:
        raise ValueError(f"Above pilot bound, block={block} count={n}")
    starts=struct.unpack(f"<{n}I",read(16,4*n))
    b,within=divmod(offset,block)
    start=starts[b]
    end=min((v for v in starts if v>start),default=stored)
    if not 16+4*n<=start<end<=stored:
        raise ValueError("Bad block bounds")
    chunk=read(start,end-start)
    length=min(block,size-b*block)
    if length<block:
        # A partial final block uses a single stream even in split frames.
        header=header[:2]+bytes([flags|16])+header[3:]
    frame=header[:4]+struct.pack("<4I",length,length,20+len(chunk),20)+chunk
    buf=get_codec(codec).decode(frame)
    return np.frombuffer(buf,dtype,1,within)[0],stored


def probe(period, token):
    root=ROOT+period+"/predictions.zarr/"
    m=json.loads(fetch(token,root+".zmetadata",small=True))["metadata"]
    meta=m["temperature/.zarray"]
    print(period, {k:meta.get(k) for k in ("dtype","order","compressor","filters","dimension_separator","chunks")},flush=True)
    def coordinate(key):
        a=m[key+"/.zarray"]
        if a.get("filters") or a["chunks"]!=a["shape"]:
            raise ValueError("Unexpected coordinate layout "+key)
        buf=fetch(token,root+key+"/0",small=True)
        if a["compressor"]:
            buf=get_codec(a["compressor"]).decode(buf)
        return np.frombuffer(buf,np.dtype(a["dtype"]))
    dims=m["temperature/.zattrs"]["_ARRAY_DIMENSIONS"]
    if dims!=["time","sample","prediction_timedelta","level","lat","lon"]:
        raise ValueError("Unexpected dimensions")
    axes={key:coordinate(key) for key in dims}
    print("first coordinates", {k:v[:4].tolist() for k,v in axes.items()},"levels",axes["level"].tolist(),flush=True)
    targets=[12,axes["sample"][0],6,850,34.5,-119.75]
    indices=[]
    for key,value in zip(dims,targets):
        axis=axes[key]
        if key=="lon":axis=(axis+180)%360-180
        indices.append(int(np.flatnonzero(np.isclose(axis,value))[0]))
    parts,inside=np.divmod(indices,meta["chunks"])
    path=root+"temperature/"+meta.get("dimension_separator",".").join(map(str,parts))
    count=0
    def read(start,length):
        nonlocal count
        count+=length
        return fetch(token,path,start,length)
    val,stored=scalar(read,meta,int(np.ravel_multi_index(inside,meta["chunks"])))
    print("Jan 1 12Z +6h 850 hPa first member",float(val),"bytes read",count,"stored chunk",stored,flush=True)


if __name__=="__main__":
    token=subprocess.check_output(["gcloud","auth","print-access-token","--quiet"],text=True,timeout=30).strip()
    for p in PERIODS:
        try:
            probe(p,token)
        except (HTTPError,ValueError,IndexError,KeyError,RuntimeError) as error:
            print(p,"probe stopped",str(error))
            raise SystemExit(1) from None
