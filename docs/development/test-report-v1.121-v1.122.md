# Test report v1.121–v1.122

## v1.121 dual-host worker soak (MySQL)

```bash
COGNARA_REQUIRE_MYSQL_TESTS=1 COGNARA_TEST_MYSQL_DSN='...' go test -C backend/platform -count=1 \
  -run TestMySQLDualHostOutboxWorkerLeaseSoak ./internal/platform/api
```

## v1.122 async idempotency lookup

```bash
make check-de   # includes test_fg_async_task_idempotency_lookup.py
```