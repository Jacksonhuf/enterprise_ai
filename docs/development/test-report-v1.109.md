# Test report v1.109

## Scope

- Internal outbox metrics endpoint and isolated-peer producer-G mirror dedup (Go).
- FG lookup UNKNOWN + cancel intent hints (Python).

## Commands

```bash
make check-de
COGNARA_REQUIRE_FG_DE_TESTS=1 go test -C backend/platform -count=1 \
  -run 'TestOutboxMetrics|TestProducerGMirror|TestOutbox|TestGovernanceOutbox' ./internal/platform/api
```

## Results

- `make check-de`: 30 pytest files (adds `test_fg_cancel_intent_unknown.py`), matrix validator OK.
- Go: `TestOutboxMetricsAfterFlush`, `TestProducerGMirrorDedupOnIsolatedPeer` pass under `COGNARA_REQUIRE_FG_DE_TESTS=1`.