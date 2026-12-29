#!/usr/bin/env bash
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
project=wn3-forecast-518402
region=us-east1
job=wn3pg-pilot
worker="ridgecast-wn3@$project.iam.gserviceaccount.com"
bucket="gs://$project-ridgecast-wn3"
cache="$bucket/wn3pg/pilot-v1"
registry="$region-docker.pkg.dev"
flags=(--project="$project" --region="$region")
mode=${1:-run}
args=()
timeout=3600
finish=no
prefix=""
if [[ "$mode" == backfill || "$mode" == backfill-status || "$mode" == backfill-logs ]]; then
  job=wn3pg-backfill
  prefix=backfill-
  mode=${mode#backfill-}
fi
if [[ "$mode" == corridor || "$mode" == corridor-status || "$mode" == corridor-logs ]]; then
  job=wn3pg-corridor
  prefix=corridor-
  mode=${mode#corridor-}
fi
if [[ "$mode" == west || "$mode" == west-status || "$mode" == west-logs ]]; then
  job=wn3pg-west
  prefix=west-
  mode=${mode#west-}
fi
if [[ "$mode" == synoptic || "$mode" == synoptic-status || "$mode" == synoptic-logs ]]; then
  job=wn3pg-synoptic
  prefix=synoptic-
  mode=${mode#synoptic-}
fi
if [[ "$mode" == wn2 || "$mode" == wn2-status || "$mode" == wn2-logs ]]; then
  job=wn3pg-wn2
  prefix=wn2-
  mode=${mode#wn2-}
fi
if [[ "$mode" == members || "$mode" == members-status || "$mode" == members-logs ]]; then
  job=wn3pg-members
  prefix=members-
  mode=${mode#members-}
fi
if [[ "$mode" == lower || "$mode" == lower-status || "$mode" == lower-logs ]]; then
  job=wn3pg-lower
  prefix=lower-
  mode=${mode#lower-}
fi
if [[ "$mode" == lowair || "$mode" == lowair-status || "$mode" == lowair-logs ]]; then
  job=wn3pg-lowair
  prefix=lowair-
  mode=${mode#lowair-}
fi
if [[ "$mode" == daily || "$mode" == daily-status || "$mode" == daily-logs ]]; then
  job=wn3pg-daily
  prefix=daily-
  mode=${mode#daily-}
fi
if [[ "$mode" == gaps || "$mode" == gaps-status || "$mode" == gaps-logs ]]; then
  job=wn3pg-gaps
  prefix=gaps-
  mode=${mode#gaps-}
fi
if [[ "$mode" == d2 || "$mode" == d2-status || "$mode" == d2-logs ]]; then
  job=wn3pg-d2
  prefix=d2-
  mode=${mode#d2-}
fi
case "$mode" in
  d2)
    [[ $# == 1 ]] || exit 2
    mode=cloud-build
    finish=yes
    limit=3600
    timeout=43200
    args=(--command=python --args=-m,wn3pg.regional_d2)
    ;;
  monthly)
    [[ $# == 1 ]] || exit 2
    job=wn3pg-monthly
    limit=1
    mode=cloud-build
    timeout=1800
    args=(--command=python --args=-m,wn3pg.monthly)
    ;;
  daily)
    [[ $# == 1 ]] || exit 2
    limit=8
    mode=cloud-build
    args=(--command=python --args=-m,wn3pg.daily)
    ;;
  lower)
    [[ $# == 1 ]] || exit 2
    limit=2
    mode=cloud-build
    args=(--command=python --args=-m,wn3pg.lower)
    ;;
  corridor|west|synoptic|wn2|members|lowair|gaps)
    limit=20
    if [[ $# == 2 && "$2" == finish ]]; then
      limit=3600
      finish=yes
      timeout=43200
    elif (( $# != 1 )); then
      echo "Use $mode or $mode finish" >&2
      exit 2
    fi
    mode=cloud-build
    args=(--command=python --args=-m,wn3pg.backfill)
    if [[ "$job" == wn3pg-wn2 ]]; then args=(--command=python --args=-m,wn3pg.wn2); fi
    ;;
  backfill)
    limit=${2-20}
    if [[ "$limit" == finish && $# == 2 ]]; then
      finish=yes
      timeout=18000
      limit=3200
    elif (( $# > 2 )) || [[ ! "$limit" =~ ^(20|200|500)$ ]]; then
      echo "Choose a single batch size of 20, 200, 500 or finish" >&2
      exit 2
    fi
    echo "One batch of up to $limit pending forecasts"
    mode=cloud-build
    args=(--command=python --args=-m,wn3pg.backfill)
    ;;
  logs) exec gcloud logging read 'resource.type="cloud_run_job" AND resource.labels.job_name="'"$job"'"' --project="$project" --limit=35 --format='value(timestamp,textPayload)' ;;
  status) exec gcloud run jobs executions list --job="$job" "${flags[@]}" --limit=5 ;;
  run|cloud-build|results) ;;
  *) echo 'Usage: bash scripts/cloud-pilot.sh [run|cloud-build|status|logs|results|backfill|backfill-status|backfill-logs|corridor [finish]|corridor-status|corridor-logs|west [finish]|west-status|west-logs|synoptic [finish]|synoptic-status|synoptic-logs|wn2 [finish]|wn2-status|wn2-logs|members [finish]|members-status|members-logs|lower|lower-status|lower-logs|lowair [finish]|lowair-status|lowair-logs|monthly|daily|daily-status|daily-logs|gaps [finish]|gaps-status|gaps-logs]' >&2; exit 2 ;;
esac
if [[ "$finish" == yes ]]; then
  if [[ "$job" == wn3pg-d2 ]]; then
    # The first deployment has no executions list yet. Check existing jobs,
    # including the original gaps job which writes the same immutable inputs.
    jobs=$(gcloud run jobs list "${flags[@]}" --format='value(metadata.name)')
    for existing in wn3pg-gaps wn3pg-d2; do
      if grep -Fxq "$existing" <<<"$jobs"; then
        running=$(gcloud run jobs executions list --job="$existing" "${flags[@]}" --format=json --limit=5 |
          python3 -c 'import sys,json; print(sum(not x.get("status",x).get("completionTime") for x in json.load(sys.stdin)))')
        if ((running)); then echo "$existing already running" >&2; exit 2; fi
      fi
    done
  else
  gcloud run jobs executions list --job="$job" "${flags[@]}" --format=json | python3 -c '
import json,sys
for run in json.load(sys.stdin):
    status = run.get("status", run)
    if not status.get("completionTime"):
        sys.exit("Job may already be running. Check execution status first.")'
  fi
fi
echo "Checking $project and private storage in $region"
number=$(gcloud projects describe "$project" --format='value(projectNumber)')
gcloud storage buckets describe "$bucket" --raw --format=json | python3 -c '
import json,sys
b=json.load(sys.stdin)
if not (str(b["projectNumber"])==sys.argv[1] and b["location"].lower()=="us-east1"
        and b["iamConfiguration"]["publicAccessPrevention"]=="enforced"
        and b["iamConfiguration"]["uniformBucketLevelAccess"]["enabled"]):
    sys.exit("Expected the original private Ridgecast bucket")' "$number"
results() {
  mkdir -p data/wn3
  gcloud storage rsync --recursive --no-clobber "$cache" data/wn3
  bash scripts/history.sh pilot
}
if [[ "$mode" == results ]]; then results; exit; fi
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
# Copy only the known pilot files. No local secrets, tracks or weather enter the build.
mkdir -p "$tmp/build/wn3pg/reference" "$tmp/seed"
cp cloud/Dockerfile requirements-history.txt "$tmp/build/"
cp wn3pg/{__init__,history,lower,short_learning,route_knn,route_shadow,regional,regional_shadow,regional_features,daily,monthly,learning,promotion,registry,retrain,record_shadow,outlook,operations,labels,hrrr,wn3,pilot,backfill,corridor,synoptic,wn2,wn2_range,wn2_probe,ensemble,field_cache,cloud_cache,compare,harmonize}.py "$tmp/build/wn3pg/"
if [[ "$job" == wn3pg-daily ]]; then
  cp wn3pg/{short.py,short.json,regional_hrrr.py,expanded_features.py,expanded_archive.py,expanded_solar.py} "$tmp/build/wn3pg/"
  printf '\nnumcodecs>=0.14,<1\n' >> "$tmp/build/requirements-history.txt"
fi
if [[ "$job" == wn3pg-monthly ]]; then
  cp wn3pg/short.json "$tmp/build/wn3pg/"
  printf '\nscikit-learn==1.8.0\n' >> "$tmp/build/requirements-history.txt"
fi
if [[ "$job" == wn3pg-d2 ]]; then
  cp wn3pg/{regional_d2,regional_compare,regional_replay,record_replay,record_features,record_labels,weekly_replay}.py "$tmp/build/wn3pg/"
  printf '\nscikit-learn==1.8.0\n' >> "$tmp/build/requirements-history.txt"
fi
cp wn3pg/reference/*.json "$tmp/build/wn3pg/reference/"
chmod -R a+rX "$tmp/build"
personal=$(gcloud run jobs describe ridgecast-wn3 "${flags[@]}" --format=json | python3 -c '
import json,sys
spec=json.load(sys.stdin)["spec"]["template"]["spec"]["template"]["spec"]
if spec["serviceAccountName"] != sys.argv[1]: sys.exit("Unexpected Ridgecast worker")
print("yes" if any(e["name"]=="WN_USER_GRANT" for e in spec["containers"][0].get("env",[])) else "no")' "$worker")
secret=(--clear-secrets)
env="OPENBLAS_NUM_THREADS=1"
if [[ "$personal" == yes ]]; then
  echo 'Using the existing WeatherNext reader grant through Secret Manager'
  secret=(--set-secrets=/secrets/reader/grant.json=ridgecast-weather-reader:latest)
  env+=",WN_USER_GRANT=/secrets/reader/grant.json"
else
  echo 'Using the existing Ridgecast service account for WeatherNext'
fi
if [[ "$job" == wn3pg-daily ]]; then
  publisher=/secrets/publish/key=ridgecast-cloudflare:latest
  if [[ "$personal" == yes ]]; then
    secret=(--set-secrets="/secrets/reader/grant.json=ridgecast-weather-reader:latest,$publisher")
  else
    secret=(--set-secrets="$publisher")
  fi
fi
if [[ "$job" == wn3pg-monthly ]]; then
  secret=(--clear-secrets)
  env="OPENBLAS_NUM_THREADS=1,CODE_REV=$(git rev-parse HEAD),STAGE_PRIVATE=${STAGE_PRIVATE:-0}"
fi
if [[ "$job" == wn3pg-daily || "$job" == wn3pg-monthly ]]; then
  env+=",AUTO_LEARN=${AUTO_LEARN:-0},REGIONAL_SHADOW=${REGIONAL_SHADOW:-0},ROUTE_SHADOW=${ROUTE_SHADOW:-0},ROUTE_LIVE=${ROUTE_LIVE:-0}"
fi
if [[ "$job" == wn3pg-daily ]]; then env+=",REGIONAL_ARCHIVE=1,SHORT_HRRR=${SHORT_HRRR:-1}"; fi
tag=$(python3 - "$tmp/build" <<'PYTHON'
import hashlib,sys
from pathlib import Path
h=hashlib.sha256()
for path in sorted(Path(sys.argv[1]).rglob('*')):
    if path.is_file():
        h.update(path.read_bytes())
print(h.hexdigest()[:16])
PYTHON
)
image="$registry/$project/ridgecast-wn3/wn3pg-pilot:$tag"
if ! gcloud artifacts docker images describe "$image" --project="$project" >/dev/null 2>&1; then
  if [[ "$mode" == cloud-build ]]; then
    echo "Using Cloud Build in $region for the pilot image"
    gcloud services enable cloudbuild.googleapis.com --project="$project"
    gcloud builds submit "$tmp/build" "${flags[@]}" --tag="$image" --timeout=600s
  else
    echo "Building the pilot image in Cloud Shell"
    docker info >/dev/null
    mkdir "$tmp/docker"
    export DOCKER_CONFIG="$tmp/docker"
    gcloud auth configure-docker "$registry" --quiet
    docker build --platform linux/amd64 -t "$image" "$tmp/build"
    if ! docker push "$image"; then
      echo "Push failed. To build remotely, run bash scripts/cloud-pilot.sh cloud-build" >&2
      exit 1
    fi
  fi
else
  echo "Reusing the existing pilot image"
fi
if [[ "$job" != wn3pg-pilot ]]; then
  batch=$(python3 -c 'import uuid; print(uuid.uuid4().hex)')
  env+=",BATCH_ID=$batch,BATCH_LIMIT=$limit"
else
  for day in 2026-{01-15,03-15,05-15,10-15,12-06}; do
    for lead in 0 1 3 7; do
      stem="$day-d$lead"
      if [[ -f "data/wn3/$stem.json" && ! -L "data/wn3/$stem.json" ]]; then
        cp "data/wn3/$stem.json" "$tmp/seed/"
      elif [[ -d "data/wn3/$stem.fields" && ! -L "data/wn3/$stem.fields" ]]; then
        mkdir -p "$tmp/seed/$stem.fields"
        for f in "data/wn3/$stem.fields/"*.npz; do
          if [[ -f "$f" && ! -L "$f" ]]; then cp "$f" "$tmp/seed/$stem.fields/"; fi
        done
      fi
    done
  done
  if [[ -n "$(find "$tmp/seed" -type f -print -quit)" ]]; then
    gcloud storage rsync --recursive --no-clobber "$tmp/seed" "$cache"
  fi
fi
gcloud run jobs deploy "$job" "${flags[@]}" --image="$image" "${args[@]}" --service-account="$worker" \
  --set-env-vars="$env" "${secret[@]}" --cpu=1 --memory=2Gi --tasks=1 \
  --parallelism=1 --task-timeout="${timeout}s" --max-retries=0 --quiet
if [[ "$job" == wn3pg-daily || "$job" == wn3pg-monthly ]]; then exit 0; fi
echo "Starting one $job execution. If disconnected, use bash scripts/cloud-pilot.sh ${prefix}status"
if [[ "$finish" == yes ]]; then
  gcloud run jobs execute "$job" "${flags[@]}" --async
  echo "After completion, run gcloud storage cat $bucket/wn3pg/reports/$batch.json"
  exit 0
fi
gcloud run jobs execute "$job" "${flags[@]}" --wait || {
  echo "Check bash scripts/cloud-pilot.sh ${prefix}status and bash scripts/cloud-pilot.sh ${prefix}logs" >&2
  exit 1
}
if [[ "$job" != wn3pg-pilot ]]; then
  gcloud storage cat "$bucket/wn3pg/reports/$batch.json"
else
  results
fi
