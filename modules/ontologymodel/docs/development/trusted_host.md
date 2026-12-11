# Standalone Trusted A/B/C Host

Status: **PROPOSED / pre-production integration only**

The standalone host wraps the existing A/B/C provider factory and HTTP
composition. It does not implement a second copy of A/B/C business logic and
does not change the fail-closed default `cognitive_platform.main:app`.

## Deployment Shape

Run the host on a loopback or private interface and publish it through a TLS
reverse proxy. Do not expose the host port directly.

```text
F/G -> HTTPS -> trusted A/B/C host -> A/B/C providers -> MySQL
```

The process starts with the uvicorn application factory:

```bash
uvicorn cognitive_platform.trusted_host:app_from_env \
  --factory --host 127.0.0.1 --port 18082
```

## Required Configuration

| Variable | Meaning |
|---|---|
| `TRUSTED_HOST_ADAPTER` | Explicit `module:callable` adapter that returns `TrustedHostBindings` |
| `TRUSTED_HOST_ENV` | `test`, `preprod`, or `production` |
| `TRUSTED_HOST_ISSUER` | Identity issuer trusted by the adapter |
| `TRUSTED_HOST_AUDIENCE` | Audience that A/B/C requires in delegated identity |
| `TRUSTED_HOST_JWKS_URL` | HTTPS public-key endpoint used for verification |
| `MYSQL_DATABASE` | Platform metadata database selected for the host |

Credentials and private keys stay in the deployment environment. They are
never copied to application state, readiness responses, or source control.

Outside `test`, issuer, audience, an HTTPS JWKS URL, and the MySQL database are
mandatory. A missing value prevents the application factory from returning an
open host.

## Adapter Contract

The configured adapter must return `TrustedHostBindings` containing:

- an assembled `AbcProviders`;
- a `TrustedHttpRuntime` that verifies the request credential and returns
  opaque request evidence;
- a callable readiness check for MySQL connectivity, required schema, and the
  identity/policy authority.

The adapter is deployment-specific because it owns credentials and trust
configuration. It must not trust tenant, user, scopes, or candidate asset IDs
from client headers. All A4 authorization remains inside the existing A/B/C
services and fails closed on an unavailable dependency.

## Temporary WeKnora Identity Adapter

> **#432 Phase 4 status:** F/G no longer depends on this adapter (use
> `cmd/cognara-server` + AuthKit). A/B/C preprod still uses it under
> `weknora-local` until a JWKS / AuthKit trusted-host adapter ships. Do not
> remove the module from deployed A/B/C environments yet.

`cognitive_platform.weknora_preprod_host:build_bindings` is an explicitly
temporary pre-production adapter. It:

- verifies the current WeKnora HS256 access token;
- requires the token row to remain active in WeKnora's SQLite auth database;
- derives tenant and user only from verified token claims;
- uses an exact, file-backed grant catalogue rather than an implicit allow-all
  policy;
- accepts only an asset whose A1, B1 and A6 records agree; and
- does not claim OIDC issuer/audience/JWKS compliance.

Use it only by setting `TRUSTED_HOST_IDENTITY_MODE=weknora-local`. This mode
still requires an issuer name and audience label, but it cannot replace the
formal IdP or revocation contract. Moving to the formal adapter must remove
this mode from the deployed environment rather than silently retaining it in
production.

The temporary adapter additionally requires:

| Variable | Meaning |
|---|---|
| `ABC_APP_USER` | Read-only application account |
| `ABC_APP_PASSWORD` | Read-only application password |
| `WEKNORA_ENV_FILE` | Root-owned WeKnora environment file containing `JWT_SECRET` |
| `WEKNORA_DB_PATH` | WeKnora SQLite database used for durable token revocation |
| `ABC_PREPROD_POLICY_FILE` | Exact per-principal A4/B1 grant catalogue |
| `ABC_PREPROD_APPROVAL_FILE` | Approved Seed evidence used for B1 review verification |

### A4 projection maintenance

Set `ABC_A4_PROJECTION_USER` and `ABC_A4_PROJECTION_PASSWORD` together via the
host's managed environment to enable maintenance. Grant that database account
`SELECT`, `INSERT`, and `UPDATE` on `a4_search_projection` only. The host uses
its existing read account for the authoritative asset, lifecycle and B1 reads.

Add the reserved `a4-projection-maintenance` entry under `principals` in
`ABC_PREPROD_POLICY_FILE`. Set `assets` to the approved asset IDs and `models`
to the corresponding approved B1 `domain`, `model`, and `version` records.
Maintenance evidence is issued in process for one asset. HTTP user and
application requests continue to use their own grants.

With the same managed environment as the host, run from `modules/ontologymodel`
using the deployment Python and `PYTHONPATH=backend/src`:

```bash
python -B -m scripts.poc.be12.rebuild \
  cognitive_platform.weknora_preprod_host:projection_maintenance_from_env \
  62c8b0ca15f840aca61cc627fd7fc2f6
```

Supply up to 32 approved asset IDs per batch. The command reports per-asset
outcomes. For an effective asset missing its projection, expect `REFRESHED`
followed by `UNCHANGED` when repeated against the same authority state. Run
the same command after replacement of the metadata database or when
recovering deferred updates. A2 metadata changes and A6 lifecycle changes
through the assembled services refresh after commit. Authorized enhanced
search can retry a missing or stale projection. Startup requires the existing
schema and does not run database initialization.

## Health

- `GET /health` is process liveness.
- `GET /readyz` returns 200 only when the adapter readiness check succeeds.
- A4 routes return 503 without evaluating catalog data when readiness fails or
  request evidence cannot be established.

## Deployment Sequence

1. Initialize the platform metadata schema explicitly. Application startup does
   not run migrations.
2. Register an effective asset through A1 and B1/A6 with an approved revision.
3. Configure the G1/IdP adapter and an explicit grant catalog for a test user
   and application.
4. Start the host on loopback and verify `/readyz`.
5. Verify 200 for an authorized A4 discover/context request and 404/403 for a
   denied or foreign-tenant request.
6. Publish through HTTPS only after the adapter, issuer, audience, JWKS,
   tenant source, and revocation checks have been signed off.

The default demonstration `main:app` remains unavailable for A4 and is not a
substitute for this host.
