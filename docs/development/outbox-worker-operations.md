# Outbox worker operations (validation seed)

## Purpose

The platform can flush `audit.mirror` outbox rows to a peer F/G instance over HTTP, then auto-reconcile delivery receipts.

## Enable worker

Set on the **primary** F/G process (`cognara-dev` or production host):

| Variable | Meaning |
|---|---|
| `COGNARA_PLATFORM_URL` | Peer base URL for HTTP mirror delivery |
| `COGNARA_PEER_DELIVERY_URL` | Optional override for reconcile probes only |
| `COGNARA_OUTBOX_FLUSH_INTERVAL_SEC` | Background flush period; `0` or unset disables worker |
| `COGNARA_OUTBOX_WORKER_INSTANCE_ID` | Stable instance id (auto-generated if unset) |
| `COGNARA_OUTBOX_WORKER_LEADER_ID` | When set, only matching instance runs worker ticks |
| `COGNARA_OUTBOX_WORKER_MYSQL_LEASE=1` | MySQL `GET_LOCK(cognara_outbox_worker)` per tick (dialect mysql) |
| `COGNARA_SERVICE_TOKEN` | Bearer used for internal delivery and peer probes |

`cmd/cognara-dev` calls `StartOutboxWorker` when interval &gt; 0 and `COGNARA_PLATFORM_URL` is set.

## Observability

| Surface | Fields |
|---|---|
| `GET /api/v1/cognitive/runtime-status` → `observability` | Metric paths, `outbox_worker` last tick |
| `GET /internal/v1/outbox-metrics` | JSON counters |
| `GET /internal/v1/outbox-metrics?format=prometheus` | OpenMetrics text |
| `GET /api/v1/cognitive/governance/outbox` | Pending rows + `delivery_reconcile` |
| `GET /ready` | `outbox_pending`; optional DEGRADED via `COGNARA_OUTBOX_RECONCILE_FAIL_READY` |

## Manual operations

- **Flush now:** `POST /api/v1/cognitive/governance/outbox/flush` (admin)
- **Reconcile:** `POST /api/v1/cognitive/governance/outbox/reconcile` with optional `peer_base_url`
- **Receipt lookup:** `GET /internal/v1/delivery-receipts/{event_id}` (service Bearer)

Reconcile gaps open governance exception `gov-outbox-delivery-reconcile` (`DELIVERY_RECEIPT_GAP`); recovery auto-resolves.

## MySQL notes

When `storage=mysql` and schema9 co-commit is enabled, outbox rows are written in the same transaction as audit/turn. The worker uses the same JSON flush path today; production should:

1. Run one worker per tenant/region with exclusive flush leadership (not implemented here).
2. Keep `COGNARA_OUTBOX_PENDING_MAX` aligned with SLO; breach marks `/ready` DEGRADED.
3. Use isolated peer store in DR drills; verify `matched` via governance reconcile.

## Local dual-instance drill

```bash
# Terminal A — peer
COGNARA_SERVICE_TOKEN=... go run ./cmd/cognara-dev --demo --port=8082

# Terminal B — primary
COGNARA_SERVICE_TOKEN=... \
COGNARA_PLATFORM_URL=http://127.0.0.1:8082 \
COGNARA_OUTBOX_FLUSH_INTERVAL_SEC=5 \
go run ./cmd/cognara-dev --demo --cognitive-url=http://127.0.0.1:8033
```

Trigger a chat turn, then inspect governance outbox and `outbox-metrics`.

Production leader patterns (Kubernetes / StatefulSet): see [outbox-worker-production-leader.md](outbox-worker-production-leader.md).

## MySQL schema9 co-commit acceptance (v1.124+)

With an isolated test DSN (`COGNARA_TEST_MYSQL_DSN`), run:

```bash
make check-mysql-outbox-e2e
# or
bash scripts/outbox-mysql-co-commit-worker-harness.sh
```

This gates `TestTurnPersistCreatesAuditOutboxMySQLSchema9`, `TestMySQLTurnCoCommitOutboxWorkerE2E`, and `TestMySQLTurnCoCommitOutboxWorkerReconcileE2E` (HTTP turn → co-commit → worker → peer mirror + reconcile).