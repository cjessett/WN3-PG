#!/usr/bin/env bash
# Add the private trial to the existing jobs. No publication or scheduler changes.
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
project=wn3-forecast-518402
prefix="gs://$project-ridgecast-wn3/wn3pg/regional/v1"
export REGIONAL_SHADOW=1 AUTO_LEARN=1 STAGE_PRIVATE=1
for job in wn3pg-daily wn3pg-monthly; do
  gcloud run jobs describe "$job" --project="$project" --region=us-east1 >/dev/null
done
bash scripts/cloud-pilot.sh daily
bash scripts/cloud-pilot.sh monthly

# Seed the same public forecast archive used in the local pilot. Only write
# previously absent objects. No labels, credentials or tracks enter the seed.
python3 -m venv "$HOME/.cache/wn3pg-regional"
python="$HOME/.cache/wn3pg-regional/bin/python"
"$python" -m pip install -q 'requests>=2.32,<3'
root=data/regional-seed
status=0
"$python" -m wn3pg.regional "$root" 2026-10-21 2026-12-19 hrrr rrfs || status=$?
if ((status==0)); then
  "$python" -m wn3pg.regional "$root" 2026-09-29 2026-10-14 hrrr rrfs || status=$?
fi
for model in hrrr rrfs; do
  if compgen -G "$root/$model/????-??-??.json" >/dev/null; then
    gcloud storage cp --project="$project" --no-clobber "$root/$model/"????-??-??.json "$prefix/$model/"
  fi
done
if ((status)); then
  echo "Jobs updated. Some seed dates were unavailable. Successful files were retained." >&2
  exit "$status"
fi
echo "Private regional forecasts seeded. The next scheduled weekly build will use them."
