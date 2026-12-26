#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
project=wn3-forecast-518402
region=us-east1
job=wn3pg-monthly
account="ridgecast-wn3@$project.iam.gserviceaccount.com"
flags=(--project="$project" --region="$region")
STAGE_PRIVATE=1 bash scripts/cloud-pilot.sh monthly
gcloud run jobs add-iam-policy-binding "$job" "${flags[@]}" --role=roles/run.invoker --member="serviceAccount:$account"
action=create
if gcloud scheduler jobs describe "$job" --project="$project" --location="$region" >/dev/null 2>&1; then
  action=update
fi
headers=--headers
if [[ "$action" == update ]]; then headers=--update-headers; fi
gcloud scheduler jobs "$action" http "$job" --project="$project" --location="$region" \
  --schedule='17 4 * * 0' --time-zone=America/Los_Angeles \
  --uri="https://run.googleapis.com/v2/projects/$project/locations/$region/jobs/$job:run" \
  --http-method=POST --oauth-service-account-email="$account" \
  "$headers"='Content-Type=application/json' --message-body='{}'
gcloud run jobs execute "$job" "${flags[@]}" --wait
gcloud logging read 'resource.type="cloud_run_job" AND resource.labels.job_name="wn3pg-monthly"' --project="$project" --limit=10 --format="value(textPayload)"
