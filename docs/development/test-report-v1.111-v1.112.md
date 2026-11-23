# Test report v1.111–v1.112

## v1.111 async abort

```bash
make check-de   # includes test_fg_async_abort.py
```

- Unit: abort signal stops `optional_validate_delay`.
- HTTP: in-flight cancel → `CANCEL_ACCEPTED` + `downstream_abort_signaled`.

## v1.112 Prometheus text

```bash
COGNARA_REQUIRE_FG_DE_TESTS=1 go test -C backend/platform -count=1 -run TestOutboxMetrics ./internal/platform/api
```

- JSON metrics unchanged; `?format=prometheus` returns `text/plain` exposition.