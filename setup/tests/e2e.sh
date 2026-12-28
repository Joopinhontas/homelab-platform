#!/usr/bin/env bash
# Checks a finished installation from the outside: every app, every link.
# Usage, after ./install.sh: ARR_USERNAME=... ARR_PASSWORD=... setup/tests/e2e.sh
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.."

set -a
# shellcheck disable=SC1091
. ./.env
set +a

mode="$(stat -c %a .env 2>/dev/null || stat -f %Lp .env)"
[ "$mode" = 600 ] || { echo "FAIL .env is readable by others ($mode)"; exit 1; }
if grep -rqsF -- "$ARR_PASSWORD" .env config/recyclarr config/bazarr/config config/qbittorrent; then
  echo "FAIL the password is written in clear"
  exit 1
fi
[ ! -e .setup ] || { echo "FAIL .setup was left behind"; exit 1; }
[ -z "$(docker ps -aq --filter name=arr-setup)" ] || { echo "FAIL the assistant is still there"; exit 1; }
echo "ok   files: private .env, no clear password, assistant removed"

docker run --rm --network arr-stack_default -v "$PWD/setup:/app:ro" \
  -e PYTHONDONTWRITEBYTECODE=1 -e PYTHONPATH=/app \
  -e ARR_USERNAME -e ARR_PASSWORD -e RADARR_API_KEY -e SONARR_API_KEY -e PROWLARR_API_KEY \
  -e QBITTORRENT_PORT -e SETUP_AUDIO -e SETUP_QUALITY -e SETUP_LANG \
  python:3-alpine python /app/tests/e2e.py
