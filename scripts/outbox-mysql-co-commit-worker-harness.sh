#!/usr/bin/env bash
# v1.124+: MySQL schema9 turn co-commit → outbox worker → peer mirror (+ optional reconcile).
# Requires COGNARA_TEST_MYSQL_DSN (CI: fg-validation service) and root permission to create cognara_test_* DBs.
set -euo pipefail
cd "$(dirname "$0")/../backend/platform"
: "${COGNARA_REQUIRE_MYSQL_TESTS:=1}"
export COGNARA_REQUIRE_MYSQL_TESTS
if [[ -z "${COGNARA_TEST_MYSQL_DSN:-}" ]]; then
  echo "COGNARA_TEST_MYSQL_DSN is required" >&2
  exit 1
fi
go test -p 1 -count=1 ./internal/platform/api/ \
  -run 'TestMySQLTurnCoCommitOutboxWorkerE2E$|TestMySQLTurnCoCommitOutboxWorkerReconcileE2E$|TestMySQLOutboxFlushPreservesFutureBackoff$|TestTurnPersistCreatesAuditOutboxMySQLSchema9$' \
  -timeout 8m
echo "outbox mysql co-commit worker harness OK"