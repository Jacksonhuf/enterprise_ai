# F/G Multi-step Plan Model Design

Status: Implemented in PR #398; acceptance tracked by Issue #392
Owner: F/G  
Execution boundary: F/G plans and orchestrates; D/E executes one logical step.

## 1. Goals

The plan model lets F3:

- represent a bounded multi-step analysis before any business execution;
- disambiguate dependencies between discovery, context, queries, metrics,
  rules, graph, and document steps;
- correlate model tool calls with D/E execution receipts and evidence;
- resume after process failure without replaying uncertain or completed work;
- stop remaining work when authorization, tenant, version, or an upstream
  dependency changes;
- explain a final answer using evidence from every contributing step.

The first target scenario is:

```text
query orders
  -> calculate on-time delivery rate
  -> inspect warehouse/order relationships
  -> evaluate a risk rule
  -> rank orders for action
```

At least three capability types and four executed steps are required in the
joint acceptance test.

## 2. Non-goals

- D/E does not plan, add, reorder, or reinterpret steps.
- The plan does not contain SQL, SPARQL, physical table/column names, JWTs,
  service tokens, or caller-supplied identity.
- The model cannot set tenant, principal, scope, asset version, ConfigRef,
  mapping ID, or revocation status.
- The plan is not a general workflow engine or an E fixed-service definition.
- A plan does not replace D/E `TaskEnvelope`; each executable step resolves to
  one TaskEnvelope.

## 3. Authority and persistence

The plan is a turn-scoped F/G object:

```text
tenant + application + release + session + turn + plan_id
```

F/G owns:

- plan structure and revision;
- step readiness and orchestration;
- model/tool correlation;
- cancellation and resumption decisions;
- evidence aggregation for the final answer.

D/E owns:

- `TaskEnvelope` validation;
- one-step execution;
- execution ID and authoritative evidence.

The plan checkpoint is persisted with the session before the next execution
tool is dispatched. It must survive process restart and be tenant/owner scoped.

## 4. Core model

### 4.1 ExecutionPlan

```json
{
  "version": 1,
  "plan_id": "plan_...",
  "revision": 2,
  "tenant_id": "3",
  "owner_id": "user-uuid",
  "application_id": "app_...",
  "application_release_id": "release_...",
  "turn_id": "turn_...",
  "query_digest": "sha256:...",
  "status": "RUNNING",
  "steps": [],
  "budget": {
    "max_steps": 8,
    "max_tool_calls": 8,
    "max_model_rounds": 5,
    "max_revisions": 3,
    "deadline_seconds": 180
  },
  "usage": {
    "steps_started": 2,
    "tool_calls": 3,
    "model_rounds": 2,
    "revisions": 1
  },
  "created_at": "2026-12-05T...",
  "updated_at": "2026-12-05T..."
}
```

`query_digest` binds plan reuse to the original user query. It is a digest, not
the query itself.

### 4.2 PlanStep

```json
{
  "step_id": "step_...",
  "title": "按仓库统计准时交付率",
  "capability_type": "BASIC_METRIC",
  "asset_ref": {
    "asset_id": "32-hex"
  },
  "depends_on": ["step_discover", "step_orders"],
  "input_refs": ["result_orders"],
  "logical_inputs": {
    "time_window": "30d",
    "group_by": "warehouse"
  },
  "status": "READY",
  "attempt": 0,
  "tool_call_id": null,
  "execution_id": null,
  "evidence_ref": null,
  "result_ref": null,
  "error": null
}
```

Allowed step statuses:

- `PENDING`: dependencies are not satisfied.
- `READY`: dependencies and authorization checks passed.
- `RUNNING`: dispatch has started; no durable outcome yet.
- `SUCCEEDED`: verified execution result exists.
- `EMPTY`: verified successful execution with no matching result.
- `PARTIAL`: verified result is incomplete or truncated.
- `WAITING_INPUT`: model or user clarification is required.
- `FAILED`: terminal step failure.
- `SKIPPED`: dependency failed or plan was canceled/replanned.
- `CANCELED`: cancellation acknowledged before execution started.

Plan statuses:

- `PLANNING`
- `READY`
- `RUNNING`
- `WAITING_INPUT`
- `PARTIAL`
- `FAILED`
- `CANCELED`
- `COMPLETED`

### 4.3 StepResultRef

Large results do not enter the model transcript in full:

```json
{
  "result_ref": "result_...",
  "summary": "华东区域准时交付率为 82%",
  "digest": "sha256:...",
  "row_count": 12,
  "truncated": false,
  "execution_id": "exe_..."
}
```

The full result remains in the session/evidence store. F/G puts only the
summary, digest, row count, truncation state, and evidence reference into model
context.

## 5. Step lifecycle

```text
PENDING
  -> READY
  -> RUNNING
  -> SUCCEEDED | EMPTY | PARTIAL | FAILED | WAITING_INPUT

PENDING/READY
  -> SKIPPED

READY
  -> CANCELED

WAITING_INPUT
  -> READY | SKIPPED
```

Rules:

- A step can execute only when all `depends_on` steps are terminal and allowed
  by the dependency policy.
- `EMPTY` and `PARTIAL` are terminal for that step but may cause the model to
  revise the plan.
- `RUNNING` with no recorded response becomes `UNCERTAIN` at recovery and
  blocks automatic replay of the same step.
- Existing terminal results are immutable. A changed input creates a new plan
  revision and a new step ID.

## 6. Plan revision

The model may revise the plan after:

- discovery returns multiple candidates;
- context is incomplete;
- a query returns `EMPTY` or `PARTIAL`;
- a rule/metric result changes the next analysis path;
- the user clarifies an ambiguity.

Revision rules:

- Increment `revision` monotonically.
- Never rewrite completed step results.
- New or changed steps receive new `step_id` values.
- Preserve previous revisions and their reason in the checkpoint.
- Exceeding `max_revisions` stops the turn with `REFERENCE_NOT_READY` or
  `PARTIAL`; it must not silently continue.

Implementation:

- `ExecutionPlan.revisions` stores immutable snapshots of superseded revisions.
- A revision is rejected while a step is `RUNNING` or `UNCERTAIN`; those
  receipts must be reconciled first.
- Successful terminal steps with an unchanged definition keep their
  `step_id` and result/evidence references. New or changed steps receive a new
  `step_id`.
- Failed, skipped, uncertain, and superseded non-terminal steps are not copied
  into the new revision.

## 7. Tool protocol

Add a plan checkpoint tool:

### `cognitive_update_plan`

Input:

```json
{
  "expected_revision": 1,
  "reason": "CONTEXT_PARTIAL",
  "steps": []
}
```

The tool validates:

- plan is bound to the current turn/release;
- capability names are enabled by the release;
- referenced assets are A4-visible and G1-readable;
- dependency graph is acyclic;
- step and revision budgets are not exceeded;
- no identity, version, ConfigRef, SQL, URL, or mapping fields are supplied.

It records a plan revision and returns compact step IDs/status. It does not
execute a business step.

Existing execution tools then receive server-bound plan correlation rather
than accepting it from the model:

```text
plan_id + plan_revision + step_id + tool_call_id
```

The idempotency key is derived by F/G from tenant, session, turn, plan, step,
and request digest. The model cannot provide or alter it.

## 8. Recovery model

Extend the existing `PendingToolTurn` checkpoint with an optional
`PlanCheckpoint`:

```json
{
  "plan": {},
  "current_step_id": "step_...",
  "last_model_boundary_digest": "sha256:...",
  "reconciliation_required": false
}
```

Recovery order:

1. Re-authorize the application, principal, release, and every recorded
   resource.
2. Rebuild the plan from the durable checkpoint.
3. Reconcile execution receipts in tool-call order.
4. Mark a started call with no response as `UNCERTAIN` and stop replay.
5. If a response exists but the step result was not recorded, persist the
   authoritative D/E result idempotently.
6. Continue only from the first non-terminal step allowed by the DAG.

Restart cannot:

- remove evidence;
- convert `UNCERTAIN` into success;
- reuse an idempotency key for different content;
- execute a completed step again.

## 9. Cancellation

Local cancellation:

- immediately prevents new tool dispatches;
- marks pending steps canceled/skipped;
- preserves running and uncertain step receipts.

Remote cancellation is best effort and recorded separately. If remote
cancellation is uncertain, the plan becomes `PARTIAL` or requires
reconciliation; F/G must not claim that the remote work stopped.

## 10. Evidence aggregation

Final evidence contains:

```json
{
  "plan_id": "plan_...",
  "plan_revision": 2,
  "status": "COMPLETED",
  "steps": [
    {
      "step_id": "step_...",
      "capability_type": "RELATIONAL_SEMANTIC_QUERY",
      "asset_id": "32-hex",
      "execution_id": "exe_...",
      "evidence_ref": {"execution_id": "exe_..."},
      "result_digest": "sha256:...",
      "status": "SUCCESS"
    }
  ],
  "resources": []
}
```

F/G may expose a plan-evidence read endpoint backed by its own step/evidence
references. It proxies each authoritative D/E evidence record; it does not
invent or duplicate D3 evidence.

Implemented read-only endpoint:

```text
GET /api/v1/sessions/{session_id}/plans/{plan_id}/evidence
```

The response contains compact steps across the current and superseded
revisions, execution/evidence references, result digests, revision history,
and `complete`/`missing_evidence` summary fields. Superseded non-terminal
steps are omitted; superseded terminal evidence is retained. The endpoint is
tenant/owner scoped and fails closed for cross-tenant access.

## 11. Security invariants

- Plan and step fields are tenant/owner/release scoped.
- Every execution rechecks authorization; earlier approval is not reusable.
- Revocation of any started resource stops subsequent steps.
- Untrusted context/document/tool content cannot add steps or capabilities.
- Only release-enabled capability names are valid.
- A model cannot make a plan terminal by assertion; status is derived from
  durable receipts and results.
- Cross-tenant plan and evidence reads fail closed.

## 12. Persistence and API surface

F/G session state stores the plan checkpoint. Optional client API:

```text
GET /api/v1/sessions/{session_id}/plans/{plan_id}
GET /api/v1/sessions/{session_id}/plans/{plan_id}/evidence
```

Response omits credentials and raw internal model reasoning. It exposes:

- plan status/revision;
- compact steps;
- per-step status and public failure code;
- execution/evidence references visible to the caller;
- remaining budget.

The final assistant message gets `plan_id` and `plan_revision` in addition to
existing execution/evidence IDs.

## 13. Budget defaults

Initial defaults, all hard-bounded:

- 8 plan steps;
- 8 tool calls;
- 5 model rounds;
- 3 plan revisions;
- 180 seconds total turn deadline;
- per-step limits remain D/E-owned.

Target scenario needs at least 4 steps and 3 capability types. Larger limits
require a separate capacity/security decision.

## 14. Compatibility

- Existing single-step turns are represented as an internal one-step plan.
- Existing tool call/continuation receipts remain authoritative.
- No existing API response field is removed.
- `plan_id`/`plan_revision` are optional additions while #392 is in progress.
- The bridge catalog path remains unchanged.

## 15. Acceptance matrix

1. Create and publish a tool-only dynamic A4 application.
2. Discover and disambiguate the required asset.
3. Retrieve standard/context/EXECUTION_CONTEXT as needed.
4. Create a 4-step plan across at least 3 capability types.
5. Verify dependency gating and compact result references.
6. Kill/restart F/G after a checkpoint.
7. Verify completed steps are not replayed.
8. Verify an uncertain step blocks replay and requires reconciliation.
9. Revoke an asset after step 1 and verify steps 2+ stop.
10. Inject Ontop/D/E failure and verify no fabricated answer.
11. Read plan evidence and reconcile every execution/evidence ID.
12. Verify cross-tenant plan/evidence access returns 404/403.
13. Verify a second tenant cannot consume the same plan/session.

## 16. Implementation split

This design supports implementation in separate PRs:

1. F/G state model and plan persistence.
2. F/G `cognitive_update_plan` and orchestration correlation.
3. F/G plan recovery/cancel integration.
4. F/G compact plan-evidence API and message projection.
5. D/E plan/step correlation fields on existing single-step execution.
6. Joint 4-step acceptance and fault matrix.

D/E must continue to reject plans or instructions that attempt to execute
more than one business step in a single TaskEnvelope.

## 17. Implementation status

Implemented in PR #398:

- bounded plan state, step DAG, budgets and append-only revision history;
- `cognitive_update_plan`, server-bound plan/step/tool correlation and
  execution-after-outcome revision;
- recovery, `UNCERTAIN` protection, cancellation and cross-tenant plan reads;
- plan-level evidence aggregation with digest/reference completeness checks;
- `cognitive_execute_task` for structured `BASIC_METRIC`, `BASIC_RULE`,
  `GRAPH_QUERY` and `DOCUMENT_RETRIEVAL` single-step envelopes;
- focused four-step runtime acceptance across relational query, metric, graph
  and rule capabilities, including four execution/evidence references and
  digest verification.

Production/pre-production joint acceptance still requires the deployed A/B/C,
D/E and C2/Ontop environment from the Issue acceptance matrix.
