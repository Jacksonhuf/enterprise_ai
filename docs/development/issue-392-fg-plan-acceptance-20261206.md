# Issue #392 F/G Plan Acceptance

Date: 2026-12-06

Branch: `feat/issue-392-fg-plan-runtime`

Base: `4cfe98cbbd7178702e98f41fb8261deca3ed2de9`

## Implemented scope

- bounded plan state and dependency DAG;
- append-only revision history and execution-after-outcome replanning;
- immutable completed-step results and propagated invalidation for changed
  upstream dependencies;
- recovery and `UNCERTAIN` reconciliation without automatic replay;
- cancellation and tenant/owner-scoped plan reads;
- plan evidence aggregation across revisions;
- structured F/G execution for relational query, metric, graph, rule and
  document capabilities through one-step D/E TaskEnvelopes.

## F/G four-step runtime acceptance

The runtime integration test executes:

```text
RELATIONAL_SEMANTIC_QUERY
  -> BASIC_METRIC
  -> GRAPH_QUERY
  -> BASIC_RULE
```

Result:

```text
4/4 steps SUCCEEDED
4/4 execution IDs present
4/4 evidence refs present
4/4 result digests present
plan evidence aggregate complete=true
```

Test:

```text
go test -race -tags=nomsgpack ./internal/platform/adapters/runtime \
  -run TestFourStepPlanExecutesAcrossCapabilitiesAndAggregatesEvidence
```

## D/E live-process rehearsal

The current D/E source was started against a temporary demo SQLite data plane;
the existing 8033 service and production processes were not replaced.

```text
plan_step_key: plan_d1379a94

query_orders  RELATIONAL_SEMANTIC_QUERY  SUCCESS  4 rows
metric        BASIC_METRIC               SUCCESS  value=20
order_chain   GRAPH_QUERY                SUCCESS  4 nodes
risk_rule     BASIC_RULE                 SUCCESS  value=false

all SUCCESS: true
plan_step_key echoed: 4/4
evidence digest verification: 4/4 true
```

The local demo dataset has no usable actual-delivery rows for the projected
OTD metric, so this rehearsal used `metric.inventory.available` for the metric
step. The integrated A/B/C dataset can keep `metric.order.projected_otd_rate`
without changing F/G plan semantics.

## Remaining environment-required acceptance

The following still require the deployed A/B/C + D/E + C2/Ontop environment:

- real F3 model planning the four-step turn;
- real ACTIVE ConfigRef and Ontop execution;
- asset revocation, upstream fault and restart under the deployed host;
- two-tenant evidence-read denial against the deployed stores.

These are pre-production acceptance checks, not code paths missing from this
branch.
