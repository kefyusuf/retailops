#!/usr/bin/env bash
# Crash/restore drill (M5.3): pg_dump both databases, destroy the volume,
# restore into a fresh cluster, and verify row counts match.
# Usage (from repo root, stack up with data): bash evaluations/drill_restore.sh
set -euo pipefail

cd "$(dirname "$0")/.."
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

count_app() {
  docker compose exec -T postgres psql -U retailops -d retailops -tAc \
    "SELECT (SELECT count(*) FROM runs)||','||(SELECT count(*) FROM proposals)||','||(SELECT count(*) FROM chunks)||','||(SELECT count(*) FROM users)"
}

count_erp() {
  docker compose exec -T postgres psql -U retailops -d mock_erp -tAc \
    "SELECT (SELECT count(*) FROM transfer_requests)||','||(SELECT count(*) FROM inventory)"
}

BEFORE_APP="$(count_app)"
BEFORE_ERP="$(count_erp)"
echo "before app=$BEFORE_APP erp=$BEFORE_ERP"

docker compose exec -T postgres pg_dump -U retailops -d retailops > "$TMP/app.sql"
docker compose exec -T postgres pg_dump -U retailops -d mock_erp > "$TMP/mock_erp.sql"

docker compose down -v
docker compose up -d postgres
for _ in $(seq 1 30); do
  if [ "$(docker inspect --format '{{.State.Health.Status}}' retailops-postgres-1 2>/dev/null || true)" = "healthy" ]; then
    break
  fi
  sleep 2
done
# The entrypoint runs a temporary init server first; wait until the real
# server is stable so restore connections are not terminated by its shutdown.
sleep 5
docker compose exec -T postgres pg_isready -q

docker compose exec -T postgres psql -U retailops -d retailops -v ON_ERROR_STOP=1 < "$TMP/app.sql" > /dev/null
docker compose exec -T postgres psql -U retailops -d mock_erp -v ON_ERROR_STOP=1 < "$TMP/mock_erp.sql" > /dev/null

AFTER_APP="$(count_app)"
AFTER_ERP="$(count_erp)"
echo "after  app=$AFTER_APP erp=$AFTER_ERP"

mkdir -p evaluations/reports
if [ "$BEFORE_APP" = "$AFTER_APP" ] && [ "$BEFORE_ERP" = "$AFTER_ERP" ]; then
  printf '{"verified": true, "checks": ["runs/proposals/chunks/users", "transfer_requests/inventory"], "app_counts": "%s", "erp_counts": "%s"}\n' \
    "$BEFORE_APP" "$BEFORE_ERP" > evaluations/reports/restore-summary.json
  echo "PASS restore verified: counts match"
else
  printf '{"verified": false, "before_app": "%s", "after_app": "%s", "before_erp": "%s", "after_erp": "%s"}\n' \
    "$BEFORE_APP" "$AFTER_APP" "$BEFORE_ERP" "$AFTER_ERP" > evaluations/reports/restore-summary.json
  echo "FAIL restore counts mismatch" >&2
  exit 1
fi
