#!/usr/bin/env bash
# P5.1 W4 — Real Redis 7 Container Integration & Multi-Worker Verification Script
# Requires Docker engine running locally or REDIS_INTEGRATION_URL pointing to a live Redis 7 instance.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
REDIS_PASS="${REDIS_PASS:-agropulse-w4-redis7-test-pass}"
CONTAINER_NAME="agropulse-redis7-w4-verify"
REDIS_PORT="${REDIS_PORT:-16379}"
STARTED_CONTAINER="false"

cleanup() {
  if [[ "${STARTED_CONTAINER}" == "true" ]]; then
    docker rm -f "${CONTAINER_NAME}" >/dev/null 2>&1 || true
  fi
}
trap cleanup EXIT

if [[ -z "${REDIS_INTEGRATION_URL:-}" ]]; then
  if ! docker info >/dev/null 2>&1; then
    echo "BLOCKED: Docker daemon is not running and REDIS_INTEGRATION_URL is unset." >&2
    exit 2
  fi
  docker rm -f "${CONTAINER_NAME}" >/dev/null 2>&1 || true
  docker run -d --name "${CONTAINER_NAME}" -p "127.0.0.1:${REDIS_PORT}:6379" redis:7-alpine \
    redis-server --appendonly yes --requirepass "${REDIS_PASS}" >/dev/null
  STARTED_CONTAINER="true"
  for _ in $(seq 1 20); do
    if docker exec "${CONTAINER_NAME}" redis-cli -a "${REDIS_PASS}" ping 2>/dev/null | grep -q PONG; then
      break
    fi
    sleep 0.5
  done
  export REDIS_INTEGRATION_URL="redis://:${REDIS_PASS}@127.0.0.1:${REDIS_PORT}/0"
fi

echo "Running real Redis 7 multi-worker integration test against ${REDIS_INTEGRATION_URL%%@*}@..."
cd "${REPO_ROOT}/backend"
python3 -m unittest tests.test_p51_load_and_backup_w4 -v
