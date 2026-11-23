# Test report v1.124–v1.125

## v1.124 MySQL co-commit + worker E2E

- `TestMySQLTurnCoCommitOutboxWorkerE2E` — agent-chat turn on schema9 MySQL → pending `audit.mirror` outbox → `StartOutboxWorker` → peer `DELIVERED` + audit ingest.
- `scripts/outbox-mysql-co-commit-worker-harness.sh` / `make check-mysql-outbox-e2e`.

```bash
export COGNARA_TEST_MYSQL_DSN='...' COGNARA_REQUIRE_MYSQL_TESTS=1
make check-mysql-outbox-e2e
```

## v1.125 reconcile gate on worker path

- `TestMySQLTurnCoCommitOutboxWorkerReconcileE2E` — after worker delivery, `POST .../governance/outbox/reconcile` reports `matched>=1` without receipt gaps.

## Local default CI path

MySQL tests run in `.github/workflows/fg-validation.yml` when `COGNARA_REQUIRE_MYSQL_TESTS=1` (includes the new `-run` targets via full `api` package).

## v1.126 cognara-dev smoke

- `cmd/cognara-prepare-schema9 --demo`
- `make outbox-mysql-dev-smoke` / `scripts/outbox_mysql_dev_smoke.py` (needs `COGNARA_MYSQL_DSN`)