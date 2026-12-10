#!/usr/bin/env bash
# Post-deploy smoke test. Exits non-zero (and fails the pipeline) if the app is unhealthy.
# Usage: healthcheck.sh [base_url] [retries]
set -Euo pipefail

BASE_URL="${1:-http://localhost}"
RETRIES="${2:-10}"

for endpoint in /healthz /readyz /api/assets; do
  for ((i = 1; i <= RETRIES; i++)); do
    code=$(curl -s -o /dev/null -w '%{http_code}' --max-time 5 "${BASE_URL}${endpoint}")
    if [[ "${code}" == "200" ]]; then
      echo "OK   ${endpoint}"
      continue 2
    fi
    echo "wait ${endpoint} (HTTP ${code}) attempt ${i}/${RETRIES}"
    sleep 3
  done
  echo "FAIL ${endpoint}" >&2
  exit 1
done
echo "all checks passed for ${BASE_URL}"
