# F3 → A4 → D/E Runtime Task Breakdown

This document freezes the ownership and delivery boundaries for the complete
dynamic-analysis runtime requested in [#388](https://github.com/Jacksonhuf/enterprise_ai/issues/388).
It is a planning contract, not a replacement for the public API schemas.

## Target flow

```text
user question
  -> F3 understands intent and extracts business clues
  -> A4 discovers ranked, authorized candidates and ambiguity evidence
  -> F3 selects one asset or asks the user to disambiguate
  -> A4 returns a scoped consumer Context Bundle
  -> F3 creates a bounded multi-step plan
  -> D/E validates and executes one logical step at a time
  -> A5/C2 resolves trusted mapping/configuration and accesses data
  -> D3 records per-step evidence
  -> F3 chooses the next step and explains the final result
```

## Non-negotiable boundaries

- F3 owns understanding, disambiguation, planning, orchestration, and final
  explanation.
- A4 owns authorized discovery, candidate evidence, Exact references, and
  consumer context projection. It does not execute data queries.
- D/E owns validation and deterministic execution of a single structured
  `TaskEnvelope`. It does not perform natural-language planning or asset
  discovery.
- A5/C2 remains authoritative for Mapping, ConfigRef, Scope, and data access.
- E remains the fixed, published, versioned service-composition path.
- Identity/governance validates principal, tenant, scope, revocation, and
  audit at every boundary.
- The LLM never receives SQL, physical table/column details, callers'
  credentials, or the authority to override identity, version, or ConfigRef.

## Workstreams

| Workstream | Owner | Issue | Delivery |
|---|---|---|---|
| F3 direct A4 discovery and context consumption | Jacksonhuf | [#389](https://github.com/Jacksonhuf/enterprise_ai/issues/389) | One F/G PR |
| Authorized consumer Context Bundle API | rasuhj | [#390](https://github.com/Jacksonhuf/enterprise_ai/issues/390) | One A/B/C PR |
| Generic logical TaskEnvelope and capability dispatch | qinhuangdaoStation | [#391](https://github.com/Jacksonhuf/enterprise_ai/issues/391) | One D/E PR |
| Multi-step plan, recovery, and evidence aggregation | Jacksonhuf + qinhuangdaoStation | [#392](https://github.com/Jacksonhuf/enterprise_ai/issues/392) | One F/G PR and one D/E PR |
| Formal identity, revocation, HTTPS, and production gate | IdP/ops + Jacksonhuf | [#393](https://github.com/Jacksonhuf/enterprise_ai/issues/393) | Integration PR plus external configuration |

## Dependency order

1. A/B/C freezes the consumer Bundle request/response contract and error
   semantics in #390.
2. F/G can immediately replace runtime discovery with the existing A4
   discovery endpoint; full Bundle consumption follows #390.
3. D/E freezes `TaskEnvelope vNext` against the F/G/A4 contracts and removes
   silent local/Mock fallback in production modes.
4. F/G adds bounded plan state and orchestrates multiple D/E steps. D/E keeps
   single-step execution semantics.
5. The joint acceptance test uses one user, application, tenant, plan, and
   evidence chain across at least three capability types.
6. Production F/G changes only after #393 supplies formal identity and HTTPS
   inputs and the complete matrix passes.

## First minimum contracts

### A4 discovery

F/G consumes the existing A4 discovery contract. The response must preserve
candidate ranking/reasons, match status, ambiguity, Exact references,
authorized relationships, cursor semantics, and a stable contract revision.

### Consumer Context Bundle

The Bundle is complete relative to a declared query and budget, not an
unbounded dump. It must support asset references, Exact references, levels,
depth, requested sections, and byte/token limits. It returns business content,
relationships, constraints, provenance, versions, and logical execution
references while redacting physical Mapping details.

### Logical TaskEnvelope

At minimum:

```json
{
  "plan_id": "plan_...",
  "step_id": "step_...",
  "capability_type": "RELATIONAL_SEMANTIC_QUERY",
  "target": {
    "asset_id": "..."
  },
  "exact_reference": {
    "version": "..."
  },
  "inputs": {},
  "preconditions": {
    "context_receipt": "ctx_..."
  },
  "dependency_refs": [],
  "expected_output": {},
  "limits": {
    "max_rows": 100,
    "timeout_ms": 12000,
    "max_bytes": 1048576
  }
}
```

Principal, tenant, Scope, ConfigRef, mapping identity, and revocation state are
server-bound and are not accepted from the model.

### Plan and evidence

F3 records `plan_id`, plan revision, step dependencies, status, budgets, and
intermediate-result references. D/E returns one execution ID per step. D3
evidence must make it possible to reconstruct every business conclusion from
the exact asset, ConfigRef, provider, authorization, query digest, and result.

## Joint acceptance scenario

The first full acceptance must not preconfigure an asset ID in the user prompt.

```text
user asks an open business question
  -> F3 discovers multiple A4 candidates
  -> F3 disambiguates
  -> F3 retrieves the required Bundle
  -> F3 plans and executes at least 4 steps across at least 3 capabilities
  -> D/E executes each step with a distinct execution ID
  -> F3 explains the result using evidence from every step
```

The matrix runs with two tenants, revocation before a later step, an upstream
fault, model continuation/recovery, and evidence readback. Any failure must
stop later steps and must not produce a fabricated business conclusion.

## PR sequence

This documentation PR only freezes the split. Implementation PRs reference
their own Issue and must not combine unrelated module ownership:

1. `A/B/C`: consumer Bundle projection.
2. `F/G`: direct A4 discovery/context.
3. `D/E`: generic TaskEnvelope and capability dispatch.
4. `F/G`: bounded plan orchestration.
5. `D/E`: per-step evidence and recovery support.
6. `F/G + ops`: formal identity/HTTPS and production cutover.
