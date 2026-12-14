# Independent OIDC AuthKit

Status: implemented foundation for Issue #399
Scope: standalone OIDC login, application-owned identity mapping and session

## Boundary

`backend/platform/internal/platform/authkit` is an independent OIDC relying
party. It does not import WeKnora's user service, tenant service, GORM models,
API package, or governance package and it never calls a WeKnora runtime service.

The host application supplies only:

- OIDC provider configuration.
- A persistent `Store` implementation. The initial implementation is an atomic
  JSON file store; it persists local users, `(issuer, subject)` bindings and
  hashed refresh-token state.
- A Principal adapter when connecting AuthKit to an existing API authorization
  layer.

## Login Flow

```text
browser
  -> GET /api/v1/authkit/oidc/start
  -> signed state + nonce + PKCE cookies
  -> IdP authorization endpoint
  -> GET /api/v1/authkit/oidc/callback
  -> verify state, nonce and single-use login transaction
  -> exchange authorization code with PKCE
  -> verify ID Token signature, issuer, audience, expiry and nonce
  -> map claims to an application user
  -> set HttpOnly access/refresh cookies
  -> redirect to an allowlisted same-origin application path
```

The browser cookie contains an Access JWT. API clients may instead send:

```http
Authorization: Bearer <access-jwt>
```

## Routes

| Method | Route | Purpose |
|---|---|---|
| GET | `/api/v1/authkit/config` | Provider and login-entry discovery |
| GET | `/api/v1/authkit/oidc/start` | Start Authorization Code + PKCE |
| GET | `/api/v1/authkit/oidc/callback` | Validate callback and create session |
| POST | `/api/v1/authkit/oidc/backchannel-logout` | Consume a signed OIDC logout token and revoke all user sessions |
| GET | `/api/v1/authkit/session` | Read current authenticated identity |
| POST | `/api/v1/authkit/refresh` | Rotate Refresh Token and Access Token |
| POST | `/api/v1/authkit/logout` | Revoke current Access JWT and refresh family |

## Configuration

The standalone AuthKit component may be disabled only when
`COGNARA_FORMAL_ENABLED=false`. When the formal F/G platform is enabled,
`COGNARA_AUTHKIT_ENABLED=true` and a complete AuthKit configuration are
mandatory; otherwise startup fails closed. Production formal F/G runs as
`cmd/cognara-server` (see issue #432); WeKnora `cmd/server` refuses
`COGNARA_FORMAL_ENABLED=true`. WeKnora host identity is retained only as a
package-local test fixture and cannot be selected through deployment
configuration as an F/G login fallback.

| Variable | Required | Meaning |
|---|---:|---|
| `COGNARA_AUTHKIT_ISSUER_URL` | yes | OIDC issuer used for discovery and verification |
| `COGNARA_AUTHKIT_CLIENT_ID` | yes | OIDC client ID and default audience |
| `COGNARA_AUTHKIT_CLIENT_SECRET` | provider-dependent | OIDC client secret |
| `COGNARA_AUTHKIT_REDIRECT_URL` | yes | Exact registered callback URL |
| `COGNARA_AUTHKIT_POST_LOGIN_URL` | no | Same-origin path, default `/auth/oidc/complete` |
| `COGNARA_AUTHKIT_ERROR_REDIRECT_URL` | no | Same-origin path, default `/login` |
| `COGNARA_AUTHKIT_PROVIDER_NAME` | no | Login-page provider display name |
| `COGNARA_AUTHKIT_SCOPES` | no | Space/comma separated scopes |
| `COGNARA_AUTHKIT_TENANT_CLAIM` | no | Tenant claim, default `tenant_id` |
| `COGNARA_AUTHKIT_ALLOWED_TENANT_IDS` | no | Optional tenant allowlist |
| `COGNARA_AUTHKIT_ROLE_CLAIM` | no | Role claim, default `role` |
| `COGNARA_AUTHKIT_GROUPS_CLAIM` | no | Groups claim, default `groups` |
| `COGNARA_AUTHKIT_NAME_CLAIM` | no | Name claim, default `name` |
| `COGNARA_AUTHKIT_EMAIL_CLAIM` | no | Email claim, default `email` |
| `COGNARA_AUTHKIT_JWT_KEY` | yes | Access-token HMAC key, at least 32 bytes |
| `COGNARA_AUTHKIT_STATE_KEY` | yes | State HMAC key, at least 32 bytes |
| `COGNARA_AUTHKIT_STORE_PATH` | yes | Application-owned AuthKit state file |
| `COGNARA_AUTHKIT_ACCESS_TTL` | no | Access JWT lifetime, default `30m` |
| `COGNARA_AUTHKIT_REFRESH_TTL` | no | Refresh lifetime, default `168h` |
| `COGNARA_AUTHKIT_STATE_TTL` | no | Login state lifetime, maximum `15m` |
| `COGNARA_AUTHKIT_COOKIE_SECURE` | no | Defaults true |
| `COGNARA_AUTHKIT_ALLOW_INSECURE_HTTP` | no | Test-only HTTP issuer/callback |
| `COGNARA_AUTHKIT_PROVISION_USERS` | no | Provision unknown OIDC identities, default true |

When enabled without a complete configuration, startup fails closed. Demo
identities remain disabled because the AuthKit resolver is authoritative.

## Security Invariants

- Authorization starts with a 24-byte random nonce, a 32-byte PKCE verifier and
  a signed state binding callback URL, return path, nonce and issue time.
- State is single-use and expires after at most 15 minutes.
- Nonce and PKCE verifier live in HttpOnly, SameSite=Lax cookies.
- ID Token verification is delegated to `go-oidc` and checks signature, issuer,
  audience, expiry and nonce.
- `(issuer, subject)` is the only stable external identity key. Email is never
  used to merge an existing account.
- Access JWTs contain `iss`, `aud`, `sub`, `iat`, `exp`, `jti`, tenant, role,
  scope and groups. They never contain credentials.
- Refresh tokens are random opaque values. Only SHA-256 hashes are persisted.
- Refresh rotation is single use; reuse of an old token is rejected.
- Logout revokes the current Access JWT ID and the user's refresh family.
- Backchannel Logout verifies the IdP signature, issuer, audience, expiry,
  maximum age, `events` member and absence of `nonce`.
- A valid Logout Token increments the user's session version and revokes every
  current Refresh Token atomically. Replaying the same token is idempotent and
  does not revoke a newer login.
- User status, tenant allowlist and role are re-read from AuthKit state on every
  authenticated request.
- Browser cookies are HttpOnly and Secure by default. Production does not fall
  back to local demo identities.

## Third-party Licenses

AuthKit uses these existing Go dependencies:

- `github.com/coreos/go-oidc/v3` - Apache-2.0.
- `golang.org/x/oauth2` - BSD-3-Clause.
- `github.com/go-jose/go-jose/v4` - Apache-2.0 (transitive for JWKS/JWT).
- `github.com/golang-jwt/jwt/v5` - MIT (already used by the backend).

The upstream license texts are available under the linked module repositories:

- <https://github.com/coreos/go-oidc/tree/v3.12.0>
- <https://cs.opensource.google/go/x/oauth2/+/v0.36.0>
- <https://github.com/go-jose/go-jose/tree/v4.1.4>
- <https://github.com/golang-jwt/jwt/tree/v5.3.1>

No WeKnora source file is copied into AuthKit. WeKnora's MIT-licensed OIDC flow
was used as a behavioral reference; the implementation uses standard OIDC
primitives and application-owned interfaces.

## Test Coverage

- Signed/tampered/expired state.
- HttpOnly state, nonce and PKCE cookies.
- OIDC discovery, JWKS, Authorization Code + PKCE.
- Wrong nonce, callback replay, wrong issuer, wrong audience, bad signature and
  expired ID Token.
- User provisioning and email-conflict rejection.
- JWT authentication, refresh rotation/reuse rejection and logout revocation.
- Host-dependency import guard.

## Keycloak Backchannel Logout

Configure the `cognara` client with:

```text
Backchannel logout URL:
https://app.bennusoar.com/api/v1/authkit/oidc/backchannel-logout

Backchannel logout session required:
false
```

Keycloak does not send a Backchannel Logout merely because a user is disabled.
For immediate revocation, the IdP/operations workflow must invoke Keycloak's
**Logout user** action (or an equivalent revocation notification) after
disabling the account. AuthKit then rejects all access and refresh tokens
issued before that logout event.
