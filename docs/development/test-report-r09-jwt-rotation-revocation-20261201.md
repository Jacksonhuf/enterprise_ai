# R09 Shared Production Identity Port (JWT/JWKS, Key Rotation & Revocation) Test Report (2026-12-01)

## Scope

Implements the F/G production identity integration port for **R09** (`共享生产身份方案与接入点`) in `backend/platform/internal/platform/governance/` and `backend/platform/internal/platform/api/`, staying strictly within F/G ownership boundaries without modifying `ontoexec/` or `modules/ontologymodel/`.

## Delivered Capabilities

1. **Shared SSO/JWT Browser Identity Port (`backend/platform/internal/platform/governance/jwt_identity.go`)**
   - `NewJWTIdentityResolver(cfg JWTConfig)` returns a `func(*http.Request) (governance.Principal, error)` ready to plug directly into `api.Server.ResolveBrowserIdentity`.
   - Fail-closed configuration validation: rejects empty `Issuer`, empty `Audience`, missing `KeySet`, disallowed/`"none"` algorithms, invalid `RoleMapping` targets, non-canonical `AllowedTenants`, and negative or excessive `ClockSkew`.
   - Per-request verification: enforces single `Authorization: Bearer <jwt>` header, pinned algorithm family matching key type (`RS256/384/512` → `*rsa.PublicKey`, `ES256/384/512` → `*ecdsa.PublicKey`, `HS256/384/512` → `>=32B []byte`), required `kid`, `iss`, `aud`, `exp`/`nbf`, clean `sub` (`1..128` chars), canonical non-zero uint64 `tenant_id` (`ValidCanonicalTenantID`), optional `AllowedTenants`, explicit `RoleMapping` across single `RoleClaim` or multi-value `RolesClaim`, and optional `RequireJTI`.
   - `KeySet` implementations:
     - `StaticKeyRing`: concurrent `kid -> key` rotation and retirement (`Set`, `Remove`, `LookupKey`).
     - `JWKSKeySet`: RFC 7517 HTTP(S) JWKS client parsing `RSA` (`>=2048` bit) and `EC` (`P-256`/`P-384`/`P-521`) keys, 1 MiB body limit, bounded cache TTL, rate-limited refresh-on-miss for zero-downtime key rotation, HTTPS required by default unless `AllowInsecureHTTP` is explicitly set, and fail-closed on outage/parse error/unknown `kid`.
   - `RevocationChecker` & `RevocationList`: supports both per-token (`jti`) revocation (`RevokeToken`) and subject-wide cutoff revocation (`RevokeSubjectBefore`), failing closed whenever revoked or the revocation backend returns an error.
2. **Delegation Key Rotation & Revocation (`backend/platform/internal/platform/governance/identity.go`, `backend/platform/internal/platform/api/server.go`)**
   - Added `Principal.IssuedAt` (populated in `Sign`), `ValidCanonicalTenantID`, and `VerifyWithKeys(token, keys...)` supporting ordered active + previous delegation signing keys while failing closed when no non-empty key is configured.
   - Added `Server.PreviousSigningKeys` and `Server.RevocationChecker` checked via `verifyDelegation` on both `POST /internal/v1/identity/introspect` (`{"active": false}` when revoked/retired) and `POST /internal/v1/authorization/check` (`401 AUTHENTICATION_REQUIRED` when revoked/retired).

## Verification Evidence

- `go vet -tags=nomsgpack ./internal/platform/governance/...` — PASS
- `go build -tags=nomsgpack ./cmd/cognara-dev` — PASS
- `go test -race -count=1 -tags=nomsgpack -v ./internal/platform/governance/...` — PASS (7 top-level tests including 8 config fail-closed subtests, 16 JWT security-boundary subtests, live HTTP JWKS key rotation & outage fail-closed, `jti` + subject cutoff + error fail-closed revocation, and delegation key rotation)
- `go test -race -count=1 -tags=nomsgpack -v ./internal/platform/api -run 'TestR09|TestExplicitDemoIdentity|TestDisabledDemoBrowserIdentity|TestHostBrowserIdentity|TestServiceAuth|TestDemoIdentity'` — PASS (including end-to-end HTTP JWKS rotation, role mapping, tenant isolation, demo rejection, `jti`/subject revocation, and delegation key rotation on `/internal/v1/identity/introspect` & `/internal/v1/authorization/check`)
- Full platform race suite `go test -race -count=1 -tags=nomsgpack ./internal/platform/...` — PASS across all 7 test packages (`adapters/runtime`, `api`, `applications`, `connectors/abc`, `connectors/cognitive`, `governance`, `mockae`).

## Remaining External Dependency for R09 / R10

- Connecting a real enterprise SSO/IdP issuer, production JWKS endpoint, real user/group/role directory sync, and production revocation store remains pending shared-identity team alignment (`R09/R10`).
