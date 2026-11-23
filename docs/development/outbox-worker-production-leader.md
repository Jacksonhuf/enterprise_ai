# Outbox worker leader in production (seed)

## Goals

Only **one** instance should apply background outbox flushes per MySQL cluster. Validation supports two complementary mechanisms:

1. **Static leader** — `COGNARA_OUTBOX_WORKER_LEADER_ID` matches `COGNARA_OUTBOX_WORKER_INSTANCE_ID`
2. **MySQL advisory lock** — `COGNARA_OUTBOX_WORKER_MYSQL_LEASE=1` wraps each tick with `GET_LOCK('cognara_outbox_worker', 0)`

Manual admin flush (`POST .../governance/outbox/flush`) is **not** gated by the worker leader (operators may force delivery).

## Instance identity

| Deployment | Suggested `COGNARA_OUTBOX_WORKER_INSTANCE_ID` |
|---|---|
| Bare VM | Stable host name or configured UUID |
| Kubernetes Deployment | `metadata.name` (pod name) via downward API |
| Kubernetes StatefulSet | `metadata.name` (`fg-0`, `fg-1`, …) |

Example pod env:

```yaml
env:
  - name: COGNARA_OUTBOX_WORKER_INSTANCE_ID
    valueFrom:
      fieldRef:
        fieldPath: metadata.name
  - name: COGNARA_OUTBOX_WORKER_MYSQL_LEASE
    value: "1"
```

## Single replica (dev / pilot)

```yaml
replicas: 1
env:
  - name: COGNARA_OUTBOX_WORKER_LEADER_ID
    valueFrom:
      fieldRef:
        fieldPath: metadata.name
```

Optional: omit `MYSQL_LEASE` when exactly one pod runs the worker.

## Multiple replicas (API horizontal scale)

- Run background worker on **all** pods that set `COGNARA_PLATFORM_URL`, **with** `COGNARA_OUTBOX_WORKER_MYSQL_LEASE=1`
- Do **not** set `COGNARA_OUTBOX_WORKER_LEADER_ID` unless pinning to one pod deliberately
- Observe contention via `GET /api/v1/cognitive/runtime-status` → `observability.outbox_worker.skipped_ticks`

## StatefulSet pinned leader (optional)

Pin flush to pod `fg-0` only:

```yaml
# fg-0
- name: COGNARA_OUTBOX_WORKER_LEADER_ID
  value: "fg-0"
- name: COGNARA_OUTBOX_WORKER_INSTANCE_ID
  valueFrom:
    fieldRef:
      fieldPath: metadata.name
```

Other replicas should set `COGNARA_OUTBOX_FLUSH_INTERVAL_SEC=0` or omit `COGNARA_PLATFORM_URL` so they do not start a worker.

## Failure modes

| Symptom | Check |
|---|---|
| No background delivery | `PlatformURL` unset, interval `0`, or not leader |
| High `skipped_ticks` | Expected under lease; verify one peer shows `last_tick_delivered` |
| Split flush after failover | New leader may flush pending rows; reconcile via governance outbox |

## Tests

```bash
go test -C backend/platform -count=1 ./internal/platform/applications -run TestOutboxWorkerLease
COGNARA_REQUIRE_MYSQL_TESTS=1 go test -C backend/platform -count=1 ./internal/platform/applications ./internal/platform/api -run OutboxWorkerLease
```