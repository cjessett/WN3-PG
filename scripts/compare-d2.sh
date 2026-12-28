#!/usr/bin/env bash
# Run after start-regional.sh. No upload of private features required.
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
python="$HOME/.cache/wn3pg-regional/bin/python"
if [[ ! -x "$python" || ! -d data/regional-seed/rrfs ]]; then
  echo 'Run bash scripts/start-regional.sh first.' >&2
  exit 1
fi
"$python" -m pip install -q numpy scikit-learn
archive="$HOME/wn3-d2.zip"
if [[ ! -s "$archive" ]] || ! "$python" - "$archive" <<'PYZIP'
import sys,zipfile
with zipfile.ZipFile(sys.argv[1]) as z:
    sys.exit(sum(name.endswith('-d2.json') for name in z.namelist())<650)
PYZIP
then
  mkdir -p data/regional-gaps
  gcloud storage cp --no-clobber 'gs://wn3-forecast-518402-ridgecast-wn3/wn3pg/gaps-v1/*-d2.json' data/regional-gaps/
  archive=data/regional-gaps/refreshed.zip
  (cd data/regional-gaps && zip -q refreshed.zip *-d2.json)
fi
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
git clone -q --depth=1 --single-branch --branch=data --no-tags https://github.com/cjessett/ridgecast.git "$tmp/flights"
git -C "$tmp/flights" rev-parse HEAD
OPENBLAS_NUM_THREADS=1 "$python" - "$tmp/flights" "$archive" <<'PY'
import json,sys
from datetime import date
from pathlib import Path
from wn3pg.labels import iter_days
from wn3pg.regional_compare import gap_group
from wn3pg.regional_replay import replay
labels={row['date']:row for row in iter_days(sys.argv[1])}
group=gap_group(Path(sys.argv[2]))
if len(group)<650:
    raise SystemExit('Incomplete D+2 archive. Verify gap files before comparing.')
out=replay(Path('data/regional-seed'),group,labels,2,date(2026,11,20),date(2026,12,19))
print('Direct D+2',json.dumps(out,allow_nan=False))
PY
