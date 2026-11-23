# Test report v1.127–v1.128

## v1.127 integrated fg_de_smoke chain

- `ontoexec/scripts/fg_de_smoke.py` — `_probe_integrated_so1002_usage` when `FG_DE_SMOKE_INTEGRATED=1`.
- Local: `make fg-de-smoke-integrated` (needs `COGNARA_SERVICE_TOKEN`).
- CI: fg-validation step **F/G ↔ D/E integrated smoke**.

## v1.128 MySQL dev smoke in CI

- After full platform Go tests, `python3 scripts/outbox_mysql_dev_smoke.py` with prebuilt binaries on `cognara_validation`.
- Local: `make outbox-mysql-dev-smoke` (`COGNARA_MYSQL_DSN`).

## v1.129 runbook + R19

- `collect-runbook-smoke-summary.py` → `outbox_mysql_worker_tests` map.
- `test_fg_validation_fixtures.py` multi-material SO1002 rows @ 350.