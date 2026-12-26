#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
project=wn3-forecast-518402
region=us-east1
job=wn3pg-daily
account="ridgecast-wn3@$project.iam.gserviceaccount.com"
model=${1:-"$HOME/sb-xc-v2.npz"}
flags=(--project="$project" --region="$region")
digest=$(sed -n 's/^DIGEST = "\(.*\)"/\1/p' wn3pg/daily.py)
[[ -f "$model" && $(sha256sum "$model" | cut -d' ' -f1) == "$digest" ]] || {
  echo "Supply the frozen sb-xc-v2.npz path" >&2
  exit 1
}
bash scripts/cloud-pilot.sh daily
gcloud storage cp "$model" "gs://$project-ridgecast-wn3/wn3pg/daily/v2/sb-xc-v2.npz" --project="$project"
gcloud services enable cloudscheduler.googleapis.com --project="$project"
gcloud run jobs add-iam-policy-binding "$job" "${flags[@]}" --role=roles/run.invoker --member="serviceAccount:$account"
action=create
if gcloud scheduler jobs describe "$job" --project="$project" --location="$region" >/dev/null 2>&1; then
  action=update
fi
headers=--headers
if [[ "$action" == update ]]; then headers=--update-headers; fi
gcloud scheduler jobs "$action" http "$job" --project="$project" --location="$region" \
  --schedule='*/30 * * 1-5,10-12 *' --time-zone=America/Los_Angeles \
  --uri="https://run.googleapis.com/v2/projects/$project/locations/$region/jobs/$job:run" \
  --http-method=POST --oauth-service-account-email="$account" \
  "$headers"='Content-Type=application/json' --message-body='{}'
gcloud run jobs execute "$job" "${flags[@]}" --wait
bash scripts/cloud-pilot.sh daily-logs
