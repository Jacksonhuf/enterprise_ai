package api_test

import (
	"bytes"
	"context"
	"crypto/rand"
	"crypto/rsa"
	"encoding/base64"
	"encoding/json"
	"errors"
	"io"
	"math/big"
	"net/http"
	"net/http/httptest"
	"sync"
	"testing"
	"time"

	"github.com/golang-jwt/jwt/v5"

	"github.com/Tencent/WeKnora/internal/platform/governance"
)

func mustTestRSA(t *testing.T) *rsa.PrivateKey {
	t.Helper()
	k, err := rsa.GenerateKey(rand.Reader, 2048)
	if err != nil {
		t.Fatal(err)
	}
	return k
}

func makeTestRSAJWK(kid string, pub *rsa.PublicKey) map[string]any {
	return map[string]any{
		"kty": "RSA",
		"use": "sig",
		"alg": "RS256",
		"kid": kid,
		"n":   base64.RawURLEncoding.EncodeToString(pub.N.Bytes()),
		"e":   base64.RawURLEncoding.EncodeToString(big.NewInt(int64(pub.E)).Bytes()),
	}
}

func signTestJWT(t *testing.T, kid string, key *rsa.PrivateKey, claims jwt.MapClaims) string {
	t.Helper()
	tok := jwt.NewWithClaims(jwt.SigningMethodRS256, claims)
	tok.Header["kid"] = kid
	signed, err := tok.SignedString(key)
	if err != nil {
		t.Fatal(err)
	}
	return signed
}

func TestR09SharedJWTIdentityKeyRotationAndRevocationEndToEnd(t *testing.T) {
	f := setup(t)
	key1 := mustTestRSA(t)
	key2 := mustTestRSA(t)

	var mu sync.RWMutex
	jwksKeys := []map[string]any{makeTestRSAJWK("sso-k1", &key1.PublicKey)}
	jwks := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
		mu.RLock()
		snapshot := append([]map[string]any(nil), jwksKeys...)
		mu.RUnlock()
		_ = json.NewEncoder(w).Encode(map[string]any{"keys": snapshot})
	}))
	defer jwks.Close()

	now := time.Now().UTC()
	clock := func() time.Time { return now }
	keySet, err := governance.NewJWKSKeySet(governance.JWKSConfig{
		URL:                jwks.URL,
		AllowInsecureHTTP:  true,
		CacheTTL:           5 * time.Minute,
		MinRefreshInterval: time.Second,
		Now:                clock,
	})
	if err != nil {
		t.Fatal(err)
	}
	revocations := governance.NewRevocationList()
	resolver, err := governance.NewJWTIdentityResolver(governance.JWTConfig{
		Issuer:      "https://sso.corp.example",
		Audience:    "cognara-api",
		KeySet:      keySet,
		RoleMapping: map[string]string{"sso-user": "user", "sso-builder": "engineer", "sso-admin": "admin"},
		RequireJTI:  true,
		Revocation:  revocations,
		Now:         clock,
	})
	if err != nil {
		t.Fatal(err)
	}

	f.server.AllowDemoIdentities = false
	f.server.ResolveBrowserIdentity = resolver
	f.server.RevocationChecker = revocations

	issue := func(kid string, key *rsa.PrivateKey, sub, tenant, role, jti string) string {
		return signTestJWT(t, kid, key, jwt.MapClaims{
			"iss":       "https://sso.corp.example",
			"aud":       "cognara-api",
			"sub":       sub,
			"tenant_id": tenant,
			"role":      role,
			"scope":     "east",
			"name":      "SSO Builder",
			"jti":       jti,
			"iat":       now.Unix(),
			"exp":       now.Add(15 * time.Minute).Unix(),
		})
	}

	// 1. Valid JWT resolves principal, honors role mapping and tenant isolation.
	builderTok := issue("sso-k1", key1, "sso-alice", "42", "sso-builder", "jti-alice-1")
	me := decode(t, f.request(builderTok, "GET", "/api/v1/cognitive/me", nil, 200))
	if me["actor_user_id"] != "sso-alice" || me["tenant_id"] != "42" || me["role"] != "engineer" {
		t.Fatalf("unexpected /me principal: %v", me)
	}
	f.request(builderTok, "GET", "/api/v1/cognitive/apps?purpose=MANAGE", nil, 200)

	outsiderTok := issue("sso-k1", key1, "sso-eve", "43", "sso-user", "jti-eve-1")
	outsiderApps := decode(t, f.request(outsiderTok, "GET", "/api/v1/cognitive/apps", nil, 200))
	if len(outsiderApps["items"].([]any)) != 0 {
		t.Fatal("cross-tenant JWT saw tenant 42 applications")
	}
	f.request(outsiderTok, "GET", "/api/v1/cognitive/apps?purpose=MANAGE", nil, 403)

	// 2. Demo credentials and invalid JWTs fail closed with 401 AUTHENTICATION_REQUIRED.
	bad := decode(t, f.request("demo-admin", "GET", "/api/v1/cognitive/me", nil, 401))
	errObj, _ := bad["error"].(map[string]any)
	if errObj["code"] != "AUTHENTICATION_REQUIRED" {
		t.Fatalf("expected AUTHENTICATION_REQUIRED, got %v", bad)
	}
	unmappedTok := issue("sso-k1", key1, "sso-bob", "42", "unmapped-role", "jti-bob-1")
	f.request(unmappedTok, "GET", "/api/v1/cognitive/me", nil, 401)

	// 3. Live JWKS key rotation: publish sso-k2, verify both, then retire sso-k1.
	mu.Lock()
	jwksKeys = []map[string]any{
		makeTestRSAJWK("sso-k1", &key1.PublicKey),
		makeTestRSAJWK("sso-k2", &key2.PublicKey),
	}
	mu.Unlock()
	now = now.Add(2 * time.Second)
	builderTokK2 := issue("sso-k2", key2, "sso-alice", "42", "sso-builder", "jti-alice-2")
	f.request(builderTokK2, "GET", "/api/v1/cognitive/me", nil, 200)
	f.request(builderTok, "GET", "/api/v1/cognitive/me", nil, 200)

	mu.Lock()
	jwksKeys = []map[string]any{makeTestRSAJWK("sso-k2", &key2.PublicKey)}
	mu.Unlock()
	now = now.Add(6 * time.Minute)
	f.request(builderTok, "GET", "/api/v1/cognitive/me", nil, 401)
	f.request(builderTokK2, "GET", "/api/v1/cognitive/me", nil, 200)

	// 4. Token revocation immediately blocks browser access.
	revocations.RevokeToken("jti-alice-2", now.Add(20*time.Minute))
	f.request(builderTokK2, "GET", "/api/v1/cognitive/me", nil, 401)

	// 5. Even if AllowDemoIdentities is flipped on, ResolveBrowserIdentity remains authoritative.
	f.server.AllowDemoIdentities = true
	f.request("demo-admin", "GET", "/api/v1/cognitive/me", nil, 401)
}

func TestR09DelegationKeyRotationAndRevocationOnInternalCallbacks(t *testing.T) {
	f := setup(t)
	revocations := governance.NewRevocationList()
	f.server.RevocationChecker = revocations

	keyV1 := append([]byte(nil), f.server.SigningKey...)
	keyV2 := []byte("rotated-delegation-signing-key-v2-32b")

	p := governance.Principal{
		TenantID: "42", UserID: "demo-engineer", Role: "engineer",
		Scope: "east", Audience: "cognitive-business", Purpose: "application_configuration",
	}
	delegationV1 := governance.Sign(p, keyV1)

	// Rotate Server.SigningKey to keyV2 while keeping keyV1 in PreviousSigningKeys.
	f.server.SigningKey = keyV2
	f.server.PreviousSigningKeys = [][]byte{keyV1}
	delegationV2 := governance.Sign(p, keyV2)

	callInternal := func(path, delegation string, payload any, want int) map[string]any {
		t.Helper()
		raw, _ := json.Marshal(payload)
		req, _ := http.NewRequest("POST", f.host.URL+path, bytes.NewReader(raw))
		req.Header.Set("Authorization", "Bearer "+f.server.ServiceToken)
		req.Header.Set("X-Delegation-Token", delegation)
		req.Header.Set("Content-Type", "application/json")
		resp, err := http.DefaultClient.Do(req)
		if err != nil {
			t.Fatal(err)
		}
		defer resp.Body.Close()
		out, _ := io.ReadAll(resp.Body)
		if resp.StatusCode != want {
			t.Fatalf("%s returned %d, want %d: %s", path, resp.StatusCode, want, string(out))
		}
		return decode(t, out)
	}

	introspectReq := map[string]any{"audience": "cognitive-business", "purpose": "application_configuration"}
	authzReq := map[string]any{
		"action":   "asset.context.read",
		"resource": map[string]any{"type": "ASSET", "id": "chip-gap-metric"},
		"context":  map[string]any{"entrypoint": "APPLICATION_CONFIGURATION"},
	}

	// Both v1 (previous) and v2 (active) delegations succeed during rotation window.
	if got := callInternal("/internal/v1/identity/introspect", delegationV1, introspectReq, 200); got["active"] != true {
		t.Fatalf("v1 delegation should remain active during rotation: %v", got)
	}
	if got := callInternal("/internal/v1/identity/introspect", delegationV2, introspectReq, 200); got["active"] != true {
		t.Fatalf("v2 delegation should be active: %v", got)
	}
	if got := callInternal("/internal/v1/authorization/check", delegationV1, authzReq, 200); got["decision"] != "ALLOW" {
		t.Fatalf("v1 delegation authorization check failed during rotation: %v", got)
	}

	// Retiring keyV1 immediately invalidates v1 delegations while v2 stays active.
	f.server.PreviousSigningKeys = nil
	if got := callInternal("/internal/v1/identity/introspect", delegationV1, introspectReq, 200); got["active"] != false {
		t.Fatalf("retired v1 delegation stayed active: %v", got)
	}
	callInternal("/internal/v1/authorization/check", delegationV1, authzReq, 401)
	if got := callInternal("/internal/v1/identity/introspect", delegationV2, introspectReq, 200); got["active"] != true {
		t.Fatalf("active v2 delegation failed after v1 retirement: %v", got)
	}

	// Subject-wide revocation immediately invalidates active v2 delegation on both introspect and authorization/check.
	revocations.RevokeSubjectBefore("42", "demo-engineer", time.Now().UTC().Add(time.Minute))
	if got := callInternal("/internal/v1/identity/introspect", delegationV2, introspectReq, 200); got["active"] != false {
		t.Fatalf("revoked subject delegation stayed active on introspect: %v", got)
	}
	callInternal("/internal/v1/authorization/check", delegationV2, authzReq, 401)

	// Revocation backend error must fail closed on both endpoints.
	f.server.RevocationChecker = governance.RevocationCheckerFunc(func(context.Context, governance.RevocationCheckInput) (bool, error) {
		return false, errors.New("revocation backend unreachable")
	})
	if got := callInternal("/internal/v1/identity/introspect", delegationV2, introspectReq, 200); got["active"] != false {
		t.Fatalf("revocation error leaked active principal: %v", got)
	}
	callInternal("/internal/v1/authorization/check", delegationV2, authzReq, 401)
}
