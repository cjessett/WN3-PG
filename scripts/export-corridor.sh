#!/usr/bin/env bash
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
gcloud storage rsync gs://wn3-forecast-518402-ridgecast-wn3/wn3pg/corridor-v1 "$tmp"
mkdir -p data
python3 - "$tmp" <<'PY'
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
import json,sys
root=Path(sys.argv[1])
files=sorted(root.glob('????-??-??-d?.json'))
gaps=list(root.glob('????-??-??-d?.json.missing'))
if len(files)+len(gaps)!=3573 or not files:
    raise SystemExit(f"Archive incomplete. Saved {len(files)}, gaps {len(gaps)}")
with ZipFile('data/corridor.zip','w',ZIP_DEFLATED) as z:
    for f in files:
        if json.loads(f.read_text())['format']!='wn3pg-corridor-v1': raise ValueError(f)
        z.write(f,f.name)
print(f"Saved {len(files)} corridor forecasts, {len(gaps)} gaps")
PY
cloudshell download "$PWD/data/corridor.zip"
