#!/usr/bin/env bash
set -euo pipefail
project=wn3-forecast-518402
bucket="$project-ridgecast-wn3"
number=674737654808
pool=wn3pg-reports
root="projects/_/buckets/$bucket/objects/wn3pg/m23/v1/forecasts/"
gcloud storage buckets add-iam-policy-binding "gs://$bucket" --project="$project" \
  --member="principal://iam.googleapis.com/projects/$number/locations/global/workloadIdentityPools/$pool/subject/1506357507" \
  --role=roles/storage.objectViewer \
  --condition="title=m23ForecastRead,expression=resource.name.startsWith('$root')" >/dev/null
echo 'M23 forecast reader configured.'
