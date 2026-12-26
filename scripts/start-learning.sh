#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
export AUTO_LEARN=1
bash scripts/update-cycles.sh
bash scripts/start-monthly.sh
project=wn3-forecast-518402
region=us-east1
for job in wn3pg-daily wn3pg-monthly; do
  gcloud scheduler jobs describe "$job" --location="$region" --project="$project" \
    --format='value(name,schedule,state)'
  gcloud run jobs describe "$job" --region="$region" --project="$project" --format=json |
    python3 -c 'import json,sys
container=json.load(sys.stdin)["spec"]["template"]["spec"]["template"]["spec"]["containers"][0]
if not any(e["name"]=="AUTO_LEARN" and e.get("value")=="1" for e in container["env"]):
    sys.exit("AUTO_LEARN is missing from deployed job")'
done
gcloud storage cat "gs://$project-ridgecast-wn3/wn3pg/retrain/v1/automatic/state.json" |
  python3 -c 'import json,sys
state=json.load(sys.stdin)
print("Biweekly decision",state["receipt"]["decision"])
print("New training rows",state["receipt"]["count"])
print("Comparing leads",sorted(k for k,v in state["leads"].items() if v.get("candidate")))
print("Promoted leads",sorted(k for k,v in state["leads"].items() if v.get("active")))'
