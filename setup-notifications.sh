#!/usr/bin/env bash
set -euo pipefail
project=wn3-forecast-518402
pool=wn3pg-reports
number=$(gcloud projects describe "$project" --format='value(projectNumber)')
[[ "$number" == 674737654808 ]]
gcloud services enable iam.googleapis.com sts.googleapis.com --project="$project"
flags=(--location=global --project="$project")
gcloud iam workload-identity-pools describe "$pool" "${flags[@]}" >/dev/null 2>&1 ||
  gcloud iam workload-identity-pools create "$pool" "${flags[@]}"
flags+=(--workload-identity-pool="$pool")
gcloud iam workload-identity-pools providers describe github "${flags[@]}" >/dev/null 2>&1 ||
  gcloud iam workload-identity-pools providers create-oidc github "${flags[@]}" \
    --issuer-uri=https://token.actions.githubusercontent.com \
    --attribute-mapping='google.subject=assertion.repository_id' \
    --attribute-condition="assertion.repository_id=='1506357507' && assertion.repository_owner_id=='16843421' && assertion.workflow_ref=='cjessett/WN3-PG/.github/workflows/training.yml@refs/heads/main' && assertion.ref=='refs/heads/main' && (assertion.event_name=='schedule' || assertion.event_name=='workflow_dispatch')"
bucket=wn3-forecast-518402-ridgecast-wn3
root="projects/_/buckets/$bucket/objects/wn3pg"
gcloud storage buckets add-iam-policy-binding "gs://$bucket" --project="$project" \
  --member="principal://iam.googleapis.com/projects/$number/locations/global/workloadIdentityPools/$pool/subject/1506357507" \
  --role=roles/storage.objectViewer \
  --condition="title=trainingReportRead,expression=resource.name=='$root/retrain/v1/automatic/state.json' || resource.name.startsWith('$root/daily/v2/2')"
echo 'Access configured. Run XC training reports on main after IAM propagation.'
