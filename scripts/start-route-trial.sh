#!/usr/bin/env bash
# Run from an authenticated terminal with the private trial snapshot.
set -euo pipefail
cd "$(dirname "$0")/.."
project=wn3-forecast-518402
file=${1:-}
if [[ -z "$file" && ${ROUTE_LIVE:-0} != 1 ]]; then echo "Pass the local route-v1.npz path"; exit 1; fi
dest=gs://$project-ridgecast-wn3/wn3pg/regional/route-v1.npz
expected=$(sed -n "s/^DIGEST='\(.*\)'/\1/p" wn3pg/route_shadow.py)
digest() { python3 -c 'import hashlib,sys;print(hashlib.sha256(sys.stdin.buffer.read()).hexdigest())'; }
[[ -z "$file" ]] || [[ $(digest <"$file") == "$expected" ]] || { echo 'Unexpected trial file'; exit 1; }
for job in wn3pg-daily wn3pg-monthly; do
  gcloud run jobs describe "$job" --region=us-east1 --project="$project" >/dev/null
done
bucket="gs://$project-ridgecast-wn3"
number=$(gcloud projects describe "$project" --format='value(projectNumber)')
gcloud storage buckets describe "$bucket" --raw --format=json | python3 -c '
import json,sys
b=json.load(sys.stdin)
if not (str(b["projectNumber"])==sys.argv[1] and b["location"].lower()=="us-east1"
        and b["iamConfiguration"]["publicAccessPrevention"]=="enforced"
        and b["iamConfiguration"]["uniformBucketLevelAccess"]["enabled"]):
    sys.exit("Expected the original private Ridgecast bucket")' "$number"
if [[ -n "$file" ]]; then gcloud storage cp --no-clobber --project="$project" "$file" "$dest"; fi
[[ $(gcloud storage cat "$dest" --project="$project" | digest) == "$expected" ]] || { echo 'Unexpected remote trial file'; exit 1; }
export AUTO_LEARN=1 REGIONAL_SHADOW=1 SHORT_HRRR=1 ROUTE_SHADOW=1 STAGE_PRIVATE=1
bash scripts/cloud-pilot.sh monthly
bash scripts/cloud-pilot.sh daily
if [[ ${ROUTE_LIVE:-0} == 1 ]]; then
  echo 'Live KNN enabled for the next eligible 12 UTC forecasts.'
  exit 0
fi
echo 'Private comparison enabled. First eligible cycle is the next 12 UTC initialization after upload.'
