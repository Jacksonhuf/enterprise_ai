# Pre-production C2 execution runtime

This path provides one exact A/B/C asset with an `ACTIVE` C2 configuration and
real Ontop execution. It is an integration stage, not a production identity or
TLS deployment.

## Control flow

1. `scripts/seeds/c2_minimum.py prepare` resolves the effective A6 asset,
   registers C1 resources, creates and publishes the A5 relational mapping,
   prepares one C2 candidate and writes an immutable Ontop bundle.
2. An operator validates and starts the private Ontop endpoint. The endpoint is
   loopback-only and uses a dedicated read-only MySQL account.
3. `c2_minimum.py activate` verifies the real Ontop binding and bounded scope,
   commits the active runtime pointer, executes an authorized `COUNT`, and
   writes a non-secret deployment manifest.
4. The trusted A/B/C host loads the manifest. A4 derives
   `execution_readiness=COMPATIBLE`; D/E obtains the exact `ConfigRef`, forwards
   the F/G delegation, and executes through Ontop.
5. D/E persists the execution result, C2 configuration digest, duration and a
   durable evidence record. Evidence readback uses the normal F/G delegation.

## Permission and interface boundary

| Layer | Required evidence or action | Interface impact |
|---|---|---|
| A/B/C execution context | Verified user plus Application/Agent delegation; `a4.context.execution_context` for the exact asset | Existing A4 route and envelope; C2 readiness is projected from the stored `ACTIVE` runtime |
| C2 runtime | Exact asset/mapping scope with `c2.read`, `c2.query`, and the delegated dual identity | New loopback-only `POST /c2/v1/semantic-query`; no caller-supplied SQL, SPARQL, scope, URL or version |
| D/E dispatch | F/G `execution.invoke` for the same asset; C2 forwards only the verified request headers | Existing `/internal/v1/executions` request/response remains compatible; `RELATIONAL_SEMANTIC_QUERY` joins the current direct-execution subset |
| Evidence readback | Principal-bound execution plus existing `evidence.read` | Existing `/internal/v1/executions/{id}/evidence`; response records C2 configuration, duration and result digest |

The C2 policy is independent of F/G application permissions. A caller that can
view an A4 catalog entry must still receive the execution grant and delegated
identity before C2 resolves a scope. A manifest for another asset, a stale
ConfigRef, a foreign tenant/application subject, or an unbounded query fails
closed rather than falling back to the legacy scenario catalog.

## Required runtime files

- `ABC_C2_MANIFEST_FILE`: exact C2 deployment manifest.
- `ABC_C2_MYSQL_USER` / `ABC_C2_MYSQL_PASSWORD`: account limited to
  `c2_runtime_slot` and `c2_runtime_config`.
- `ONTOP_DB_PASSWORD`: Ontop-only read account secret, never placed in the
  manifest.
- `deployment/preprod/cognara-ontop-loopback-firewall.sh`: idempotent IPv4/IPv6
  reject rules for non-loopback traffic to port 18730.
- `deployment/preprod/cognara-abc-ontop.service.d/loopback-only.conf`: runs the
  firewall gate before Ontop starts.

The general A/B/C account remains read-only. The C2 runtime account exists
because query execution takes the guarded runtime-slot transaction and may
persist a dependency invalidation.

## Deployment invariants

- The manifest binds asset ID, mapping ID, `ConfigRef`, Ontop binding,
  connection digest and bounded subject IRIs.
- A4 uses the stored active runtime projection for fast readiness. Every D/E
  query re-observes B1/A5/A6/C1 dependencies and fails closed on drift.
- The C2 HTTP route accepts only a strict `QueryRequest`; caller-supplied scope,
  SQL, SPARQL, URL, identity or version cannot expand authority.
- Ontop binding mismatch, inactive config, dependency drift and unavailable
  audit fail closed.
- Ontop 5.5.0 has no bind-address CLI option, so the host firewall denies
  non-loopback traffic to 18730 before the endpoint starts. Both IPv4 and IPv6
  are covered; the endpoint remains unavailable from the public interface.
- The existing `FG_CATALOG_MODE=bridge` production instance stays unchanged
  until formal identity, TLS and multi-tenant sign-off complete.

### Opt-in field and relationship reads

An operator may set `scope.queries` in the deployment manifest to an explicit list
of grants. Each entry names `object_item`, `operation`, optional `field_item`,
`subjects` (bounded row IRIs) and, for a relationship, `objects` (bounded target
row IRIs). For example, for a mapping that declares this relationship:

```json
{"object_item":"customer-order","operation":"LIST","field_item":"orders",
 "subjects":["urn:abc-val:customer-order/SO1002"],
 "objects":["urn:abc-val:finished-item/FG_A100"]}
```

A non-empty list replaces the legacy customer-order scope; explicitly include
the no-field `COUNT` grant used by A4's compatibility path. This does not publish
new mapping terms or grant new identities: both delegated identities, the exact
active configuration, and the C2 compiler's term and row checks still apply.
Use row IRIs from the approved mapping, not class IRIs or caller-provided grants.

## Verification boundary

The pre-production fixture uses real `Ontology_Demo_Database` rows and real
Ontop 5.5.0. It proves one bounded relational execution and evidence path.
Formal OIDC/JWKS identity, public HTTPS, production grant backfill and final
production switch remain separate acceptance items.
