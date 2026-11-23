# Test report v1.114–v1.115

## v1.114 async task queue

```bash
make check-de
```

- `test_fg_async_tasks.py`: submit → poll `SUCCEEDED`; cancel in-flight.

## v1.115 outbox worker ops

```bash
COGNARA_REQUIRE_FG_DE_TESTS=1 go test -C backend/platform -count=1 \
  -run 'TestOutboxWorkerUpdatesReconcileSnapshot|TestRuntimeStatusObservabilityHints' ./internal/platform/api
```