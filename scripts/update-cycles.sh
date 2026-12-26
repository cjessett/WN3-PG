#!/usr/bin/env bash
# Upgrade an existing daily installation without re-uploading the frozen model.
set -euo pipefail
cd "$(dirname "$0")/.."
project=wn3-forecast-518402
region=us-east1
job=wn3pg-daily
gcloud scheduler jobs describe "$job" --location="$region" --project="$project" >/dev/null
digest=$(sed -n 's/^DIGEST = "\(.*\)"/\1/p' wn3pg/daily.py)
actual=$(gcloud storage cat "gs://$project-ridgecast-wn3/wn3pg/daily/v2/sb-xc-v2.npz" --project="$project" | sha256sum | cut -d' ' -f1)
[[ "$actual" == "$digest" ]] || { echo "Unexpected private model" >&2; exit 1; }
bash scripts/cloud-pilot.sh daily
gcloud scheduler jobs update http "$job" --project="$project" --location="$region" \
  --schedule='*/30 * * 1-5,10-12 *' --time-zone=America/Los_Angeles
gcloud run jobs execute "$job" --region="$region" --project="$project" --wait
bash scripts/cloud-pilot.sh daily-logs
