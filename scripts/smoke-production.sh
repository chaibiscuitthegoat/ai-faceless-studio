#!/usr/bin/env bash
set -Eeuo pipefail

base_url="${BASE_URL:-}"
if [[ -z "$base_url" ]]; then
  echo "Set BASE_URL to the public HTTPS origin, for example https://studio.example.com" >&2
  exit 2
fi
if [[ ! "$base_url" =~ ^https://[A-Za-z0-9.-]+(:[0-9]{1,5})?$ ]]; then
  echo "BASE_URL must be an HTTPS origin only (no path, query, fragment or credentials)." >&2
  exit 2
fi
if ! command -v curl >/dev/null 2>&1; then
  echo "curl is required." >&2
  exit 2
fi

check_endpoint() {
  local path="$1"
  local label="$2"
  local status
  if ! status="$(curl --silent --show-error --output /dev/null --write-out '%{http_code}' --max-time 15 "$base_url$path")"; then
    echo "FAIL: $label request failed." >&2
    return 1
  fi
  if [[ ! "$status" =~ ^2[0-9][0-9]$ ]]; then
    echo "FAIL: $label returned HTTP $status (expected 2xx)." >&2
    return 1
  fi
  echo "PASS: $label (HTTP $status)"
}

check_endpoint "/" "Web application"
check_endpoint "/health/live" "API liveness"
check_endpoint "/health/ready" "API readiness"
check_endpoint "/api" "API routing"

echo "Production smoke checks passed."
