#!/usr/bin/env bash
# Exercise the public deployment entry point without Google credentials or Docker.
set -euo pipefail
cd "$(dirname "$0")/.."
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
mkdir -p "$tmp/bin" "$tmp/repo"
cp -r scripts cloud requirements-history.txt wn3pg "$tmp/repo/"
cd "$tmp/repo"
echo 'echo results' >scripts/history.sh
export LOG="$tmp/log" PATH="$tmp/bin:$PATH"
cat >"$tmp/bin/docker" <<'EOF'
#!/bin/bash
echo docker >>"$LOG"
exit 99
EOF
cat >"$tmp/bin/gcloud" <<'EOF'
#!/bin/bash
set -eu
echo "$*" >>"$LOG"
case "$*" in
  'run jobs executions list '*) echo "${EXECUTIONS:-[]}" ;;
  'projects describe'*) echo 123 ;;
  'storage buckets describe'*) echo '{"projectNumber":"123","location":"US-EAST1","iamConfiguration":{"publicAccessPrevention":"enforced","uniformBucketLevelAccess":{"enabled":true}}}' ;;
  'run jobs describe'*) echo '{"spec":{"template":{"spec":{"template":{"spec":{"serviceAccountName":"ridgecast-wn3@wn3-forecast-518402.iam.gserviceaccount.com","containers":[{"env":[{"name":"WN_USER_GRANT"}]}]}}}}}}' ;;
  'artifacts docker images describe'*) exit "$IMAGE_MISSING" ;;
  'services enable cloudbuild.googleapis.com'*) ;;
  'builds submit '*)
    test -f "$3/Dockerfile" && test -f "$3/wn3pg/pilot.py" || exit 3
    test ! -e "$3/data"
    exit "$BUILD_CODE" ;;
  'run jobs deploy wn3pg-pilot '*|'run jobs execute wn3pg-pilot '*|'storage rsync '*) ;;
  'run jobs deploy wn3pg-wn2 '*|'run jobs execute wn3pg-wn2 '*) ;;
  'run jobs deploy wn3pg-synoptic '*|'run jobs execute wn3pg-synoptic '*) ;;
  'run jobs deploy wn3pg-west '*|'run jobs execute wn3pg-west '*) ;;
  'run jobs deploy wn3pg-corridor '*|'run jobs execute wn3pg-corridor '*) ;;
  'run jobs deploy wn3pg-backfill '*|'run jobs execute wn3pg-backfill '*|'storage cat '*'/wn3pg/reports/'*.json) ;;
  *) exit 4 ;;
esac
EOF
chmod +x "$tmp/bin/"*
export IMAGE_MISSING=1 BUILD_CODE=0
bash scripts/cloud-pilot.sh cloud-build
grep -q '^builds submit .*--region=us-east1 .*--tag=us-east1-docker.pkg.dev/.*--timeout=600s' "$LOG"
grep -q '^run jobs execute wn3pg-pilot ' "$LOG"
if grep -q '^docker' "$LOG"; then exit 1; fi
: > "$LOG"
BUILD_CODE=2
if bash scripts/cloud-pilot.sh cloud-build; then exit 1; fi
if grep -Eq '^run jobs (deploy|execute)' "$LOG"; then exit 1; fi
: > "$LOG"
IMAGE_MISSING=0
bash scripts/cloud-pilot.sh cloud-build
if grep -Eq '^(services enable|builds submit|docker)' "$LOG"; then exit 1; fi
grep -q '^run jobs execute wn3pg-pilot ' "$LOG"
echo "Cloud Build success, failure and cache-hit paths passed."
: > "$LOG"
IMAGE_MISSING=1
BUILD_CODE=0
bash scripts/cloud-pilot.sh backfill
grep -q '^builds submit ' "$LOG"
grep -q '^run jobs deploy wn3pg-backfill .*--command=python --args=-m,wn3pg.backfill .*BATCH_ID=.*--tasks=1 .*--max-retries=0' "$LOG"
grep -q '^run jobs execute wn3pg-backfill ' "$LOG"
grep -q '^storage cat .*reports/' "$LOG"
if grep -Eq '^(storage rsync|docker)' "$LOG"; then exit 1; fi
grep -q 'BATCH_LIMIT=20 ' "$LOG"
: > "$LOG"
if bash scripts/cloud-pilot.sh backfill 501; then exit 1; fi
test ! -s "$LOG"
bash scripts/cloud-pilot.sh backfill 200
grep -q 'BATCH_LIMIT=200 ' "$LOG"
test "$(grep -c '^run jobs execute ' "$LOG")" = 1
: > "$LOG"
if EXECUTIONS='[{"status":{"runningCount":1}}]' bash scripts/cloud-pilot.sh backfill finish; then exit 1; fi
if grep -q '^run jobs deploy' "$LOG"; then exit 1; fi
EXECUTIONS='[{"status":{"completionTime":"2026-12-22T08:00:00Z"}}]' bash scripts/cloud-pilot.sh backfill finish
grep -q '^run jobs deploy wn3pg-backfill .*BATCH_LIMIT=3200 .*--task-timeout=18000s .*--max-retries=0' "$LOG"
grep -q '^run jobs execute wn3pg-backfill .*--async' "$LOG"
if grep -q '^storage cat' "$LOG"; then exit 1; fi
: > "$LOG"
bash scripts/cloud-pilot.sh corridor
grep -q '^run jobs deploy wn3pg-corridor .*BATCH_LIMIT=20 ' "$LOG"
grep -q '^run jobs execute wn3pg-corridor .*--wait' "$LOG"
if grep -Eq '^storage rsync' "$LOG"; then exit 1; fi
bash scripts/cloud-pilot.sh corridor finish
grep -q '^run jobs deploy wn3pg-corridor .*BATCH_LIMIT=3600 .*--task-timeout=43200s' "$LOG"
grep -q '^run jobs execute wn3pg-corridor .*--async' "$LOG"
: > "$LOG"
bash scripts/cloud-pilot.sh west
bash scripts/cloud-pilot.sh west finish
grep -q '^run jobs deploy wn3pg-west .*BATCH_LIMIT=20 ' "$LOG"
grep -q '^run jobs execute wn3pg-west .*--async' "$LOG"
if grep -Eq 'wn3pg-corridor|storage rsync' "$LOG"; then exit 1; fi
: > "$LOG"
bash scripts/cloud-pilot.sh synoptic
bash scripts/cloud-pilot.sh synoptic finish
grep -q '^run jobs deploy wn3pg-synoptic .*BATCH_LIMIT=20 ' "$LOG"
grep -q '^run jobs execute wn3pg-synoptic .*--async' "$LOG"
: > "$LOG"
bash scripts/cloud-pilot.sh wn2
grep -q '^run jobs deploy wn3pg-wn2 .*--args=-m,wn3pg.wn2 .*BATCH_LIMIT=20 ' "$LOG"
grep -q '^run jobs execute wn3pg-wn2 .*--wait' "$LOG"
