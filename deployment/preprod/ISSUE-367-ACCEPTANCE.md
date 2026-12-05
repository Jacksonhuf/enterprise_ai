# Issue #367 Pre-production Acceptance

This record covers the isolated pre-production chain only. It does not switch
the production F/G service or replace the temporary WeKnora identity source.

## Scope and topology

- Base: `47bb06a8b6de22b7b503ef9e435842281f3bda1a` on `origin/main`
- A/B/C: `127.0.0.1:18082`
- Ontop: `127.0.0.1:18730/sparql`
- D/E stage: `127.0.0.1:8034`
- F/G stage: `127.0.0.1:18085` (internal `18086`)
- Production F/G bridge retained: `127.0.0.1:18080`

The acceptance scripts use short-lived tokens inserted into the isolated
`weknora.db` files and remove them in a `finally` block. No token is printed in
the output.

## Results

### A/B/C and D/E contract

- A4 `EXECUTION_CONTEXT` returns the selected asset's exact ConfigRef.
- D/E rejects a missing, malformed, wrong-asset, or mismatched ConfigRef.
- The A/B/C contract/unit set completed with `89 passed`.
- The D/E A4 resolver and real-TCP C2 adapter set completed with `36 passed`.

### Real Ontop and evidence chain

The direct D/E acceptance returned the expected `COUNT=4`.

```text
execution=exe_fe37f7af737b40289436291fe4f2af2e
status=SUCCESS
evidence_status=200
evidence_execution_id=exe_fe37f7af737b40289436291fe4f2af2e
cross_tenant_execution=403
cross_tenant_evidence=403
```

### F/G stage

The isolated F/G service selected the A4 asset, saved an application draft,
passed release checks, published it, invoked DeepSeek, executed only the bound
`RELATIONAL_SEMANTIC_QUERY`, persisted the assistant answer, and read evidence.

```text
release_id=release_64df3745934f4a5dfc6cc4ca
execution_id=exe_c362e3292997421da688e0313aea2541
evidence_execution_id=exe_c362e3292997421da688e0313aea2541
result_present=true
```

The controlled tool accepts only the selected asset ID plus structured
`object_item`, `operation`, filtering, and paging fields. It rejects SQL,
SPARQL, URLs, identity, version, and ConfigRef supplied by the model.

The tool uses a bounded 12-second execution budget. D/E forwards a validated
request-level timeout to C2, so an Ontop cold query is not cut off by the
adapter's previous fixed 8-second limit.

### Tenant, revocation, and fault checks

```text
asset visibility: tenant_1=true, tenant_2=false, tenant_3=true
edit grant revoked: HTTP 403
revoked bearer: fail-closed HTTP 503
Ontop stopped at F/G: HTTP 503
Ontop restarted: A/B/C ready, F/G execution recovered
```

The F/G answer is not persisted when a controlled tool fails or authorization
changes. The recovery envelope always contains one verified
`step_executions[].execution_id`.

## Reproduce

On the isolated stage host:

```bash
cd /opt/cognara/preprod-tools
python3 accept_c2_execution.py --exercise-fault
python3 accept_fg_stage_e2e.py --exercise-fault
```

## Remaining production gates

- Formal IdP issuer/audience/JWKS and tenant-source configuration
- Trusted HTTPS for A/B/C and D/E
- Production F/G cutover with the existing bridge rollback path
