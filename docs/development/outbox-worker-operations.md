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

## D/E local event queue health (2026-11-26)

The Go mirror-worker controls above do not schedule the D/E JSONL queue. D/E uses its existing
request/completion-triggered delivery path by default; the optional interval below enables idle retries.
GET /healthz only observes it.

Check outbox_delivery_status together with outbox_total, outbox_pending, outbox_retry_ready,
outbox_retry_waiting and outbox_exhausted. Pending excludes exhausted rows. A live process can
report status=UP and outbox_pending=0 while delivery_status=EXHAUSTED. CLEAR means no local rows,
not proof that every downstream consumer completed its work. Counts are one read-only snapshot.

An unreadable/corrupt queue returns HTTP503 with delivery_status=UNAVAILABLE and omits counts;
it is never reported as empty. The response excludes event bodies, saved headers and raw errors.
The integrated smoke probe rejects missing, unavailable, exhausted or nonzero snapshots.

Investigate exhausted records through the controlled operational process and verify callback
connectivity/configuration and receipts. This batch does not add a reset/replay endpoint, a background
scheduler or production alert thresholds. Do not infer that health probing retries exhausted rows.
Keep the existing single-runtime directory constraint; production alert wiring, safe per-event
diagnostics/recovery and real MySQL/multi-instance validation remain separate acceptance tasks.


## D/E read-only per-event inspection (2026-11-26)

Run as an operator who already has local read access to the D/E data directory:

```sh
python ontoexec/scripts/fg_outbox_inspect.py --data-dir /path/to/de-data
python ontoexec/scripts/fg_outbox_inspect.py --data-dir /path/to/de-data --state ALL --limit 50 --offset 0
```

The default filter is EXHAUSTED; READY and WAITING are also available. Default page size is 50,
maximum 200. next_offset is null at the end. Each invocation is a fresh atomic-file snapshot, so
concurrent delivery may change the queue between pages. A zero exit code means the inspection
succeeded, not that failed records were delivered. Check summary and items explicitly.

Items allow only queue id (null for legacy records), event_id, kind, attempt count, state and retry
time. Use event_id to correlate with controlled G receipt records. Raw event bodies, saved headers
and arbitrary extra metadata are excluded. The command never flushes, edits, resets or migrates the
queue and does not create a missing directory. It adds no public diagnostic HTTP endpoint.

Unreadable/corrupt queues, including a directory at the queue-file path, fail with no JSON output,
a fixed non-sensitive stderr message and a nonzero exit. Preserve the original data for controlled
recovery; this command does not authorize or implement automatic replay, attempt reset or repair.


## Optional D/E idle retry worker (2026-11-26)

Set DE_FG_EVENT_OUTBOX_INTERVAL_SEC to an integer from 1 to 3600 to enable the in-process
event retry worker, then restart D/E. Default 0 disables it. Existing COGNARA_SERVICE_TOKEN
and DE_FG_URL configuration remains required. Invalid intervals reject startup.

The first tick waits one interval after initialization; each completed iteration waits again. It
only consumes the original audit/usage queue, honoring next_at and the eight-attempt cap. It
shares the foreground flusher lock; it does not reset exhausted rows or execute business work.
Health probes and the inspection CLI remain read-only even when idle delivery is enabled.

On shutdown the worker cancels its wait and stops starting further callbacks after the current
request. Completed receipts still merge atomically. The host waits up to six seconds; a draining
thread retains a duplicate runtime-lock descriptor until it actually exits. A new D/E runtime must
not take over that directory meanwhile. The wait bound is not a guarantee of forced network
cancellation. Actual drain time can be longer; existing queued-event crash/retry semantics apply.

Iteration failures emit fixed non-sensitive warnings and keep the worker retrying on later ticks.
Inspect queue health/metadata for pending or exhausted rows. Default deployment remains off;
production credentials/rotation, alert wiring, MySQL transactions and multi-instance readiness
are separate acceptance work. This supersedes the earlier statement that D/E has only
request/completion-triggered retries when the optional interval is explicitly enabled.


## D/E event service credential rotation (2026-11-26)

FGX-10/12 callbacks use ServiceAuth only. Set the current COGNARA_SERVICE_TOKEN consistently
on the G receiver and D/E sender, then restart the affected processes as required by deployment.
Each event attempt builds Authorization from current process configuration; saved request headers
are never a fallback. This does not add an environment hot-reload API or change delegated business
execution authorization.

New queue rows retain an empty headers object for format compatibility and do not store request
credentials. Normal enqueue rewrites and valid-config delivery preparation atomically remove
legacy headers before callbacks, without changing event bodies, IDs or retry accounting. Failed
migration preserves the original file and prevents that delivery. With missing URL/token, flushing
returns without delivery, attempt increments or migration. Read-only health/inspection stays read-only.

After configuration recovery, pending events retry with their original IDs. Exhausted rows remain
exhausted; rotation does not reset attempts or authorize replay. Use the existing metadata inspector
and receiver receipts to confirm progress. Migration concerns the active queue file; historical
backups and production secret-management/identity rotation systems remain separate operations.


## D/E bounded event batches (2026-11-26)

Set `DE_FG_EVENT_OUTBOX_BATCH_SIZE` on D/E: default `20`, integer range `1`–`200`.
Invalid configuration rejects startup before data-plane initialization. Restart after changes.
Both foreground flushes and optional background ticks share this attempt limit; successful
and failed HTTP attempts consume it. Future retries and exhausted rows are skipped.
Unselected records retain IDs and retry state, including completion-event pairs already
durable behind older backlog. Later flushes/ticks continue delivery; receipts and retry
limits remain unchanged. The flush return value counts successes, not queue completion.

Example: interval `1` and batch `1` process at most one eligible event per completed tick,
then wait another second. With interval unset/`0`, retries still require a later foreground
trigger. Observe health counters for remaining backlog; inspection does not drain it.

This bounds attempts per flush, not queue-file parsing/memory, individual HTTP duration,
end-to-end latency or production capacity SLO. Large files still load in full. No exhausted
record reset, model/business replay or multi-instance support is added. See
[test report](test-report-r13-r20-r21-event-batches-20261126.md).


## G service credentials fail closed (2026-11-26)

Configure a nonempty, non-whitespace service token on G and its peers. Internal ingress and
trusted request-ID propagation reject missing/incorrect credentials and multiple Authorization
values. Missing G service credentials prevent mirror delivery and receipt probes before HTTP;
a configured peer remains a failing delivery target, never local delivery success. Retain and
inspect the original queue, repair the configuration and retry under existing policy.

D/E calls made by the Go cognitive client additionally require a nonempty delegation signing
key. The existing HMAC signer/verifier reject an empty key. G audit/usage ingress still requires
only service identity: it does not require online user delegation. This is configuration safety,
not SSO/JWT, secret rotation, production key-strength or multi-instance acceptance.
See [test report](test-report-r09-service-auth-default-deny-20261126.md).


## Browser demo identity is opt-in (2026-11-26)

The Go API Server now defaults AllowDemoIdentities to false. A nonempty service token
and signing key do not enable browser demo accounts. Only the explicit cognara-dev --demo
host (or a deliberate test fixture) enables them. Embedded validation hosts that previously
relied on the implicit demo behavior must update their assembly explicitly. Never use this
option as a substitute for production SSO/JWT integration.

Disabling browser demo identity does not disable authenticated service ingress or event
receipts. Keep service credentials configured for workers and callbacks. Health/ready retain
their existing scope and do not assert that production identity is connected.
See [test report](test-report-r09-demo-identity-opt-in-20261126.md).


## G peer HTTP request deadlines (2026-11-27)

Each mirror delivery and peer-receipt probe now has a ten-second child context. Earlier
caller deadlines and cancellation still take priority. The child context is released on
return; the caller context is not canceled. This protects the normal default HTTP client
path, whose overall Timeout is otherwise unset. Existing reconcile-wide deadlines remain.

Standard net/http transport and response-body reads follow the request context. An
incomplete or timed-out receipt is not delivery success; the peer may already have accepted
the event, so retries must retain the original identity and receiver deduplication. This
does not bound the whole flush/backlog or forcibly stop a custom Transport that ignores
context. It is not a production latency/capacity SLO acceptance. See
[test record](test-plan-r13-r20-r21-peer-http-deadline-20261126.md).


## G mirror receipts bind the original event (2026-11-27)

Mirror delivery now requires HTTP200 and the frozen EventReceipt: exactly event_id and
receipt_status, matching the original audit ID, with ACCEPTED or DUPLICATE. Missing,
foreign, malformed, ambiguous or oversized receipts remain failed attempts under existing
backoff. Responses over 1MiB are rejected rather than accepting a truncated JSON prefix.

Configure the final peer URL. Redirects are not followed and do not forward service requests;
201/202 are not accepted as delivery receipts. Errors do not echo peer response content.
A peer may already have accepted an event when its acknowledgement fails, so retain the
original ID for retry and receiver deduplication. No counter-reset/replay endpoint is added.
See [test report](test-report-r13-g-mirror-receipt-20261127.md). Receipt confirmation does
not assert all downstream consumers completed or production delivery SLOs were met.


## G reconcile receipt validation and recurring gaps (2026-11-27)

Receipt lookup uses its existing three-field response (event_id, PRESENT, producer G),
not the ACCEPTED/DUPLICATE write receipt. Only a complete HTTP200 response bound to
the requested ID counts as matched. HTTP404 is missing; invalid/unexpected/oversized
responses or other status codes are unreachable. Redirects are not followed, and response
content is not echoed in errors. A false PRESENT cannot clear a reconcile alert.

When a previously RESOLVED gap recurs, the same exception reopens with a new revision
and occurrence time. Manual ACKNOWLEDGED state is preserved; tenant boundaries remain.
With COGNARA_OUTBOX_RECONCILE_FAIL_READY enabled, invalid/missing receipts keep the
existing readiness state DEGRADED until valid receipts recover. No events are replayed by
reconciliation. See [test report](test-report-r13-r21-peer-reconcile-20261127.md).


## Reconcile summary and items share observations (2026-11-27)

Public reconciliation now reads one local Outbox snapshot and probes each eligible row
once, deriving summary, alert and item status from the same result. Arrivals during a probe
wait for the next request. Pending/missing-reference rows remain SKIPPED; other tenants
and kinds are excluded. Response fields and background summary entry point are unchanged.

This avoids contradictory summary/items and duplicate foreground probes. It does not
provide an atomic snapshot across remote systems, cross-request cursor stability or a
production latency/capacity SLO. See
[test record](test-plan-r13-r21-reconcile-snapshot-20261127.md).


## Cancellation preserves known delivery progress (2026-11-27)

G HTTP flush stops starting new attempts after caller cancellation. Known outcomes are
merged using a separate five-second persistence context; unattempted/orphan rows and
concurrent arrivals are preserved. Successful durable confirmations may be nonzero even
when the call returns cancellation. Commit errors return zero confirmations and an error.
For worker observations, last_tick_error=true does not imply no progress: inspect
last_tick_delivered and pending rows together. Retry with original IDs and receiver deduplication.

Automatic post-flush reconciliation skips an already-canceled parent and does not publish
a snapshot/alter exceptions if its parent is canceled during sampling. Its own ten-second
probe deadline retains existing failure semantics. The persistence deadline depends on
storage/lock/filesystem support; it does not force-stop fsync or guarantee confirmation
after process exit/store closure. No shutdown join, business replay or reset endpoint is added.
See [test report](test-report-r13-r21-outbox-cancel-progress-20261127.md).


## G worker shutdown ownership (2026-11-27)

Keep the completion channel returned by StartOutboxWorker. On graceful shutdown,
stop/cancel the worker, stop HTTP admission, wait for the worker channel to close,
then close its Store. cognara-dev implements this ordering for SIGINT/SIGTERM;
its deferred worker join runs before the previously registered Store.Close defer.
Existing test hosts now join workers before releasing their stores/peers as well.

The channel closes after the current tick exits, including its acknowledgement
persistence attempt, tick status update and automatic reconcile call. It closes
immediately for disabled, missing-PlatformURL or pre-canceled invocations. It is
per invocation, not a shared global scheduler or a delivery-success signal.
Cancellation is still recorded as a tick error even when partial progress commits.

This drains the in-flight tick, not all pending rows. Unattempted events retain their
original IDs/state for later retry. HTTP shutdown's existing five-second context
and acknowledgement persistence's five-second context do not impose a hard process
exit bound: a storage/transport implementation may fail to honor cancellation.
Wait for actual completion before closing the Store; do not release storage merely
because a shutdown timer expired. SIGKILL, startup log.Fatal, active HTTP handlers
past their own timeout and formal production host integration are outside this
worker-only guarantee. Production grace/SLO and MySQL multi-instance tests remain open.

Evidence: test-report-r13-r21-worker-drain-20261127.md (JSON/SQLite, actual G HTTP
receiver, owned dev-host SIGTERM). No production MySQL acceptance is claimed.


## MySQL session-lock cleanup and fault classification (2026-11-27)

The optional G worker lease still uses GET_LOCK with the existing lock name and a
zero acquisition wait. Only a confirmed result of 0 means ordinary contention
(mysql_lease_busy). Connection/query failures, NULL and unexpected acquisition
results are errors, not healthy skips; uncertain acquisition sessions are discarded.

After acquiring the lock, cleanup queries RELEASE_LOCK on the same sql.Conn using
an independent five-second context retaining context values. Cancellation or panic
in the tick cannot reuse its canceled context for cleanup. Only a confirmed result
of 1 permits pooling the session. On release errors/NULL/other values, database/sql
is instructed with driver.ErrBadConn to discard the physical connection. Cleanup
errors join the callback error; an already committed delivered count is retained.
This does not roll back a successful flush or rerun business execution.

Monitor last_tick_error separately from skipped_ticks/last_skip_reason. Acquisition
faults now reach the tick error path; old busy skips may remain historical counters.
The five seconds depend on driver cancellation support, not a hard shutdown SLO.
The existing worker completion wait includes this cleanup before Store.Close.
No new tables, lock namespace, lease expiry, fencing or multi-instance guarantee is
introduced. SQL-driver fixtures exercise pooling/discard behavior; real MySQL
cancellation, cross-instance contention and production shutdown still need dedicated
integration acceptance. Evidence: test-report-r20-r21-mysql-lease-cleanup-20261127.md.
