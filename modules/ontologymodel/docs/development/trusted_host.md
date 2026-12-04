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
