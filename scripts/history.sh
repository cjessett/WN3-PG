#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ "$(gcloud config get-value project 2>/dev/null)" != wn3-forecast-518402 ]]; then
  echo 'Select wn3-forecast-518402 in Cloud Shell before running.' >&2
  exit 1
fi
echo "Checking Python environment"
venv="$HOME/.cache/wn3pg-history"
if [[ ! -x "$venv/bin/python" ]]; then
  python3 -m venv "$venv"
fi
"$venv/bin/python" -m pip install --disable-pip-version-check -q -r requirements-history.txt
echo "Starting WeatherNext extractor"
if [[ "${1:-}" == pilot ]]; then
  shift
  umask 077
  exec "$venv/bin/python" -u -m wn3pg.pilot "$@"
fi
exec "$venv/bin/python" -u -m wn3pg.history "$@"
