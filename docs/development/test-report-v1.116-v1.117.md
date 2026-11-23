# Test report v1.116–v1.117

## v1.116 outbox worker leader

```bash
go test -C backend/platform -count=1 -run TestRunOutboxFlushAsLeader ./internal/platform/api
COGNARA_REQUIRE_FG_DE_TESTS=1 go test -C backend/platform -count=1 -run TestOutboxWorker ./internal/platform/api
```

## v1.117 async e2e

```bash
make check-de   # includes test_fg_async_tasks_e2e.py when data/platform.db exists
```