#!/usr/bin/env bash
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
route=${1:-corridor}
[[ "$route" == corridor || "$route" == west || "$route" == synoptic || "$route" == members || "$route" == lowair || "$route" == gaps || "$route" == wn2 ]] || exit 2
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
version=v1
if [[ "$route" == members ]]; then version=v2; fi
gcloud storage rsync gs://wn3-forecast-518402-ridgecast-wn3/wn3pg/"$route"-$version "$tmp"
mkdir -p data
python3 - "$tmp" "$route" "$version" <<'PY'
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
import json,sys
root=Path(sys.argv[1])
files=sorted(root.glob('????-??-??-d?.json'))
gaps=list(root.glob('????-??-??-d?.json.missing'))
expected={"wn2":2414,"gaps":2142}.get(sys.argv[2],3573)
if len(files)+len(gaps)!=expected or not files:
    raise SystemExit(f"Archive incomplete. Saved {len(files)}, gaps {len(gaps)}")
with ZipFile(f'data/{sys.argv[2]}.zip','w',ZIP_DEFLATED) as z:
    for f in files:
        record=json.loads(f.read_text())
        if record["format"]!=f"wn3pg-{sys.argv[2]}-{sys.argv[3]}": raise ValueError(f)
        if sys.argv[2]=="members" and record["levels_hpa"]!=[850]: raise ValueError(f)
        if sys.argv[2]=="lowair" and record["levels_hpa"]!=[925]: raise ValueError(f)
        z.write(f,f.name)
print(f"Saved {len(files)} {sys.argv[2]} forecasts, {len(gaps)} gaps")
PY
cloudshell download "$PWD/data/$route.zip"
