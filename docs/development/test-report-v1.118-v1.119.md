# Test report v1.118–v1.119

## v1.118 MySQL lease

```bash
go test -C backend/platform -count=1 ./internal/platform/applications -run TestOutboxWorkerLeaseJSONStoreNoOp
COGNARA_REQUIRE_MYSQL_TESTS=1 go test -C backend/platform -count=1 \
  ./internal/platform/applications -run TestOutboxWorkerLeaseExclusive \
  ./internal/platform/api -run TestMySQLOutboxWorkerLease
```

## v1.119 async idempotent submit

```bash
make check-de   # includes test_fg_async_tasks_idempotent.py
```