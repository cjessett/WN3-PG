#!/usr/bin/env bash
# Local Mac terminal with browser sign-in for Cloudflare and existing Google CLI access.
set -euo pipefail
cd "$(dirname "$0")/.."
for cmd in git node npx gcloud python3; do
  command -v "$cmd" >/dev/null || { echo "Missing $cmd"; exit 1; }
done
project=wn3-forecast-518402
expected=$(sed -n "s/^DIGEST='\(.*\)'/\1/p" wn3pg/route_shadow.py)
actual=$(gcloud storage cat "gs://$project-ridgecast-wn3/wn3pg/regional/route-v1.npz" --project="$project" |
  python3 -c 'import sys,hashlib;print(hashlib.sha256(sys.stdin.buffer.read()).hexdigest())')
[[ -n "$expected" && "$actual" == "$expected" ]] || { echo 'Trial artifact mismatch'; exit 1; }
temp=$(mktemp -d)
trap 'rm -rf "$temp"' EXIT
git clone -q --depth=1 --single-branch --branch main https://github.com/cjessett/ridgecast.git "$temp/ridgecast"
grep -q 'hybrid!==undefined&&(lead>1' "$temp/ridgecast/automation/cloudflare/worker.mjs"
bash "$temp/ridgecast/automation/cloudflare/deploy-weather.sh"
ROUTE_LIVE=1 bash scripts/start-route-trial.sh
for job in wn3pg-monthly wn3pg-daily; do
  gcloud run jobs describe "$job" --project="$project" --region=us-east1 --format=json |
    python3 -c 'import sys,json
c=json.load(sys.stdin)["spec"]["template"]["spec"]["template"]["spec"]["containers"][0]
env={e["name"]:e.get("value") for e in c["env"]}
if any(env.get(k)!="1" for k in ("ROUTE_SHADOW","ROUTE_LIVE","AUTO_LEARN")):
    sys.exit("Missing deployment flags")
print("Verified live KNN configuration for",sys.argv[1])' "$job"
done
