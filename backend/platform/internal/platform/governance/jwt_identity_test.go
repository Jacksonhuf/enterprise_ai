package governance

import (
	"context"
	"crypto/ecdsa"
	"crypto/elliptic"
	"crypto/rand"
	"crypto/rsa"
	"encoding/base64"
	"encoding/json"
	"errors"
	"math/big"
	"net/http"
	"net/http/httptest"
	"sync"
	"sync/atomic"
	"testing"
	"time"

	"github.com/golang-jwt/jwt/v5"
)

func mustRSAKey(t *testing.T) *rsa.PrivateKey {
	t.Helper()
	k, err := rsa.GenerateKey(rand.Reader, 2048)
	if err != nil {
		t.Fatal(err)
	}
	return k
}

func mustECKey(t *testing.T) *ecdsa.PrivateKey {
	t.Helper()
	k, err := ecdsa.GenerateKey(elliptic.P256(), rand.Reader)
	if err != nil {
		t.Fatal(err)
	}
	return k
}

func signJWT(t *testing.T, method jwt.SigningMethod, kid string, key any, claims jwt.MapClaims) string {
	t.Helper()
	tok := jwt.NewWithClaims(method, claims)
	if kid != "" {
		tok.Header["kid"] = kid
	}
	signed, err := tok.SignedString(key)
	if err != nil {
		t.Fatal(err)
	}
	return signed
}

func rsaJWK(kid string, pub *rsa.PublicKey) map[string]any {
	eBytes := big.NewInt(int64(pub.E)).Bytes()
	return map[string]any{
		"kty": "RSA",
		"use": "sig",
		"alg": "RS256",
		"kid": kid,
		"n":   base64.RawURLEncoding.EncodeToString(pub.N.Bytes()),
		"e":   base64.RawURLEncoding.EncodeToString(eBytes),
	}
}

func ecJWK(kid string, pub *ecdsa.PublicKey) map[string]any {
	size := (pub.Curve.Params().BitSize + 7) / 8
	xBuf := make([]byte, size)
	yBuf := make([]byte, size)
	pub.X.FillBytes(xBuf)
	pub.Y.FillBytes(yBuf)
	return map[string]any{
		"kty": "EC",
		"use": "sig",
		"alg": "ES256",
		"kid": kid,
		"crv": "P-256",
		"x":   base64.RawURLEncoding.EncodeToString(xBuf),
		"y":   base64.RawURLEncoding.EncodeToString(yBuf),
	}
}

func reqWithBearer(token string) *http.Request {
	r := httptest.NewRequest(http.MethodGet, "/api/v1/cognitive/me", nil)
	if token != "" {
		r.Header.Set("Authorization", "Bearer "+token)
	}
	return r
}

func TestValidCanonicalTenantID(t *testing.T) {
	for _, valid := range []string{"1", "42", "18446744073709551615"} {
		if !ValidCanonicalTenantID(valid) {
			t.Fatalf("expected %q to be valid", valid)
		}
	}
	for _, invalid := range []string{"", "0", "042", "-1", "42a", " 42", "18446744073709551616", "123456789012345678901"} {
		if ValidCanonicalTenantID(invalid) {
			t.Fatalf("expected %q to be invalid", invalid)
		}
	}
}

func TestJWTIdentityConfigFailsClosed(t *testing.T) {
	ring := NewStaticKeyRing(map[string]any{"k1": &mustRSAKey(t).PublicKey})
	cases := []struct {
		name string
		cfg  JWTConfig
	}{
		{"missing issuer", JWTConfig{Audience: "cognara", KeySet: ring}},
		{"missing audience", JWTConfig{Issuer: "https://sso.example", KeySet: ring}},
		{"missing keyset", JWTConfig{Issuer: "https://sso.example", Audience: "cognara"}},
		{"alg none", JWTConfig{Issuer: "https://sso.example", Audience: "cognara", KeySet: ring, AllowedAlgorithms: []string{"none"}}},
		{"bad role mapping", JWTConfig{Issuer: "https://sso.example", Audience: "cognara", KeySet: ring, RoleMapping: map[string]string{"owner": "superadmin"}}},
		{"bad allowed tenant", JWTConfig{Issuer: "https://sso.example", Audience: "cognara", KeySet: ring, AllowedTenants: []string{"042"}}},
		{"negative skew", JWTConfig{Issuer: "https://sso.example", Audience: "cognara", KeySet: ring, ClockSkew: -time.Second}},
		{"excessive skew", JWTConfig{Issuer: "https://sso.example", Audience: "cognara", KeySet: ring, ClockSkew: 10 * time.Minute}},
	}
	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			if _, err := NewJWTIdentityResolver(tc.cfg); err == nil {
				t.Fatalf("expected config %q to fail closed", tc.name)
			}
		})
	}
	if _, err := NewJWKSKeySet(JWKSConfig{URL: "http://sso.example/.well-known/jwks.json"}); err == nil {
		t.Fatal("expected non-HTTPS JWKS URL without AllowInsecureHTTP to fail closed")
	}
}

func TestJWTIdentityResolverClaimsAndSecurityBoundaries(t *testing.T) {
	now := time.Date(2026, 12, 1, 12, 0, 0, 0, time.UTC)
	rsaKey := mustRSAKey(t)
	ecKey := mustECKey(t)
	ring := NewStaticKeyRing(map[string]any{
		"rsa-1": &rsaKey.PublicKey,
		"ec-1":  &ecKey.PublicKey,
	})
	resolver, err := NewJWTIdentityResolver(JWTConfig{
		Issuer:         "https://idp.enterprise.local",
		Audience:       "cognara-platform",
		KeySet:         ring,
		RolesClaim:     "groups",
		RoleMapping:    map[string]string{"corp-reader": "user", "corp-builder": "engineer", "corp-admin": "admin"},
		AllowedTenants: []string{"42"},
		RequireJTI:     true,
		Now:            func() time.Time { return now },
	})
	if err != nil {
		t.Fatal(err)
	}

	baseClaims := func() jwt.MapClaims {
		return jwt.MapClaims{
			"iss":       "https://idp.enterprise.local",
			"aud":       []string{"other-app", "cognara-platform"},
			"sub":       "alice@corp",
			"tenant_id": "42",
			"groups":    []string{"unrelated", "corp-reader", "corp-builder"},
			"scope":     "east",
			"name":      "Alice",
			"jti":       "jti-1",
			"iat":       now.Add(-time.Minute).Unix(),
			"exp":       now.Add(10 * time.Minute).Unix(),
		}
	}

	// Valid RS256 with multi-role precedence (corp-builder > corp-reader).
	p, err := resolver(reqWithBearer(signJWT(t, jwt.SigningMethodRS256, "rsa-1", rsaKey, baseClaims())))
	if err != nil {
		t.Fatalf("valid RS256 rejected: %v", err)
	}
	if p.TenantID != "42" || p.UserID != "alice@corp" || p.Role != "engineer" || p.Scope != "east" || p.Name != "Alice" {
		t.Fatalf("unexpected principal: %+v", p)
	}

	// Valid ES256 token.
	p2, err := resolver(reqWithBearer(signJWT(t, jwt.SigningMethodES256, "ec-1", ecKey, baseClaims())))
	if err != nil || p2.Role != "engineer" {
		t.Fatalf("valid ES256 rejected: %v %+v", err, p2)
	}

	// Failure matrix: every case must fail closed.
	failCases := []struct {
		name  string
		build func() *http.Request
	}{
		{"missing header", func() *http.Request { return reqWithBearer("") }},
		{"duplicate auth header", func() *http.Request {
			tok := signJWT(t, jwt.SigningMethodRS256, "rsa-1", rsaKey, baseClaims())
			r := reqWithBearer(tok)
			r.Header.Add("Authorization", "Bearer "+tok)
			return r
		}},
		{"missing kid", func() *http.Request {
			return reqWithBearer(signJWT(t, jwt.SigningMethodRS256, "", rsaKey, baseClaims()))
		}},
		{"unknown kid", func() *http.Request {
			return reqWithBearer(signJWT(t, jwt.SigningMethodRS256, "unknown", rsaKey, baseClaims()))
		}},
		{"wrong issuer", func() *http.Request {
			c := baseClaims()
			c["iss"] = "https://evil.example"
			return reqWithBearer(signJWT(t, jwt.SigningMethodRS256, "rsa-1", rsaKey, c))
		}},
		{"wrong audience", func() *http.Request {
			c := baseClaims()
			c["aud"] = "wrong-audience"
			return reqWithBearer(signJWT(t, jwt.SigningMethodRS256, "rsa-1", rsaKey, c))
		}},
		{"expired token", func() *http.Request {
			c := baseClaims()
			c["exp"] = now.Add(-2 * time.Minute).Unix()
			return reqWithBearer(signJWT(t, jwt.SigningMethodRS256, "rsa-1", rsaKey, c))
		}},
		{"not yet valid nbf", func() *http.Request {
			c := baseClaims()
			c["nbf"] = now.Add(2 * time.Minute).Unix()
			return reqWithBearer(signJWT(t, jwt.SigningMethodRS256, "rsa-1", rsaKey, c))
		}},
		{"cross-tenant disallowed", func() *http.Request {
			c := baseClaims()
			c["tenant_id"] = "43"
			return reqWithBearer(signJWT(t, jwt.SigningMethodRS256, "rsa-1", rsaKey, c))
		}},
		{"numeric tenant rejected", func() *http.Request {
			c := baseClaims()
			c["tenant_id"] = 42
			return reqWithBearer(signJWT(t, jwt.SigningMethodRS256, "rsa-1", rsaKey, c))
		}},
		{"leading-zero tenant rejected", func() *http.Request {
			c := baseClaims()
			c["tenant_id"] = "042"
			return reqWithBearer(signJWT(t, jwt.SigningMethodRS256, "rsa-1", rsaKey, c))
		}},
		{"unmapped role rejected", func() *http.Request {
			c := baseClaims()
			c["groups"] = []string{"unknown-group"}
			return reqWithBearer(signJWT(t, jwt.SigningMethodRS256, "rsa-1", rsaKey, c))
		}},
		{"missing jti when required", func() *http.Request {
			c := baseClaims()
			delete(c, "jti")
			return reqWithBearer(signJWT(t, jwt.SigningMethodRS256, "rsa-1", rsaKey, c))
		}},
		{"alg confusion ec key with rs256", func() *http.Request {
			return reqWithBearer(signJWT(t, jwt.SigningMethodRS256, "ec-1", rsaKey, baseClaims()))
		}},
		{"alg none rejected", func() *http.Request {
			tok := jwt.NewWithClaims(jwt.SigningMethodNone, baseClaims())
			tok.Header["kid"] = "rsa-1"
			signed, _ := tok.SignedString(jwt.UnsafeAllowNoneSignatureType)
			return reqWithBearer(signed)
		}},
		{"control char subject rejected", func() *http.Request {
			c := baseClaims()
			c["sub"] = "alice\nbob"
			return reqWithBearer(signJWT(t, jwt.SigningMethodRS256, "rsa-1", rsaKey, c))
		}},
	}
	for _, tc := range failCases {
		t.Run(tc.name, func(t *testing.T) {
			if _, err := resolver(tc.build()); err == nil {
				t.Fatalf("case %q unexpectedly succeeded", tc.name)
			}
		})
	}
}

func TestJWKSKeyRotationAndFailClosedRefresh(t *testing.T) {
	key1 := mustRSAKey(t)
	key2 := mustECKey(t)
	var mu sync.RWMutex
	activeKeys := []map[string]any{rsaJWK("kid-1", &key1.PublicKey)}
	var statusCode atomic.Int32
	statusCode.Store(http.StatusOK)
	var hits atomic.Int32

	jwksServer := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
		hits.Add(1)
		code := int(statusCode.Load())
		if code != http.StatusOK {
			w.WriteHeader(code)
			return
		}
		mu.RLock()
		snapshot := append([]map[string]any(nil), activeKeys...)
		mu.RUnlock()
		_ = json.NewEncoder(w).Encode(map[string]any{"keys": snapshot})
	}))
	defer jwksServer.Close()

	now := time.Date(2026, 12, 1, 12, 0, 0, 0, time.UTC)
	clock := func() time.Time { return now }
	keySet, err := NewJWKSKeySet(JWKSConfig{
		URL:                jwksServer.URL,
		AllowInsecureHTTP:  true,
		CacheTTL:           5 * time.Minute,
		MinRefreshInterval: time.Second,
		Now:                clock,
	})
	if err != nil {
		t.Fatal(err)
	}
	resolver, err := NewJWTIdentityResolver(JWTConfig{
		Issuer:   "https://idp.enterprise.local",
		Audience: "cognara",
		KeySet:   keySet,
		Now:      clock,
	})
	if err != nil {
		t.Fatal(err)
	}

	claims := func(jti string) jwt.MapClaims {
		return jwt.MapClaims{
			"iss":       "https://idp.enterprise.local",
			"aud":       "cognara",
			"sub":       "bob",
			"tenant_id": "42",
			"role":      "admin",
			"jti":       jti,
			"iat":       now.Unix(),
			"exp":       now.Add(30 * time.Minute).Unix(),
		}
	}

	tok1 := signJWT(t, jwt.SigningMethodRS256, "kid-1", key1, claims("j1"))
	if _, err := resolver(reqWithBearer(tok1)); err != nil {
		t.Fatalf("kid-1 should succeed: %v", err)
	}
	// Cached hit should not refetch JWKS.
	if _, err := resolver(reqWithBearer(tok1)); err != nil {
		t.Fatalf("cached kid-1 should succeed: %v", err)
	}
	if hits.Load() != 1 {
		t.Fatalf("expected 1 jwks fetch, got %d", hits.Load())
	}

	// Rotate: publish kid-2 alongside kid-1 and advance clock past MinRefreshInterval.
	mu.Lock()
	activeKeys = []map[string]any{rsaJWK("kid-1", &key1.PublicKey), ecJWK("kid-2", &key2.PublicKey)}
	mu.Unlock()
	now = now.Add(2 * time.Second)

	tok2 := signJWT(t, jwt.SigningMethodES256, "kid-2", key2, claims("j2"))
	if _, err := resolver(reqWithBearer(tok2)); err != nil {
		t.Fatalf("rotated kid-2 should succeed after refresh-on-miss: %v", err)
	}
	if _, err := resolver(reqWithBearer(tok1)); err != nil {
		t.Fatalf("overlapping kid-1 should still succeed: %v", err)
	}

	// Retire kid-1 and expire cache TTL -> kid-1 must now fail closed while kid-2 succeeds.
	mu.Lock()
	activeKeys = []map[string]any{ecJWK("kid-2", &key2.PublicKey)}
	mu.Unlock()
	now = now.Add(6 * time.Minute)
	if _, err := resolver(reqWithBearer(tok1)); err == nil {
		t.Fatal("retired kid-1 unexpectedly succeeded")
	}
	if _, err := resolver(reqWithBearer(tok2)); err != nil {
		t.Fatalf("active kid-2 failed after kid-1 retirement: %v", err)
	}

	// JWKS outage after TTL expiry must fail closed.
	statusCode.Store(http.StatusInternalServerError)
	now = now.Add(6 * time.Minute)
	if _, err := resolver(reqWithBearer(tok2)); err == nil {
		t.Fatal("expected JWKS 500 outage to fail closed")
	}
}

func TestRevocationListAndFailClosedChecker(t *testing.T) {
	now := time.Date(2026, 12, 1, 12, 0, 0, 0, time.UTC)
	rsaKey := mustRSAKey(t)
	ring := NewStaticKeyRing(map[string]any{"k1": &rsaKey.PublicKey})
	revocations := NewRevocationList()
	revocations.now = func() time.Time { return now }

	resolver, err := NewJWTIdentityResolver(JWTConfig{
		Issuer:     "https://idp.enterprise.local",
		Audience:   "cognara",
		KeySet:     ring,
		Revocation: revocations,
		Now:        func() time.Time { return now },
	})
	if err != nil {
		t.Fatal(err)
	}

	makeTok := func(jti string, iat time.Time) string {
		return signJWT(t, jwt.SigningMethodRS256, "k1", rsaKey, jwt.MapClaims{
			"iss":       "https://idp.enterprise.local",
			"aud":       "cognara",
			"sub":       "carol",
			"tenant_id": "42",
			"role":      "user",
			"jti":       jti,
			"iat":       iat.Unix(),
			"exp":       now.Add(10 * time.Minute).Unix(),
		})
	}

	tokOld := makeTok("jti-old", now.Add(-2*time.Minute))
	tokNew := makeTok("jti-new", now.Add(time.Minute))
	if _, err := resolver(reqWithBearer(tokOld)); err != nil {
		t.Fatalf("unrevoked token rejected: %v", err)
	}

	// Per-JTI revocation.
	revocations.RevokeToken("jti-old", now.Add(5*time.Minute))
	if _, err := resolver(reqWithBearer(tokOld)); err == nil {
		t.Fatal("revoked jti accepted")
	}
	if _, err := resolver(reqWithBearer(tokNew)); err != nil {
		t.Fatalf("unrelated jti rejected: %v", err)
	}

	// Subject-wide logout cutoff revokes tokens issued at/before cutoff, allows newer tokens.
	revocations.RevokeSubjectBefore("42", "carol", now)
	tokBeforeCutoff := makeTok("jti-before", now)
	if _, err := resolver(reqWithBearer(tokBeforeCutoff)); err == nil {
		t.Fatal("token issued at/before subject revocation cutoff accepted")
	}
	if _, err := resolver(reqWithBearer(tokNew)); err != nil {
		t.Fatalf("token issued after subject revocation cutoff rejected: %v", err)
	}

	// Revocation checker error must fail closed.
	brokenResolver, err := NewJWTIdentityResolver(JWTConfig{
		Issuer:   "https://idp.enterprise.local",
		Audience: "cognara",
		KeySet:   ring,
		Revocation: RevocationCheckerFunc(func(context.Context, RevocationCheckInput) (bool, error) {
			return false, errors.New("revocation store unavailable")
		}),
		Now: func() time.Time { return now },
	})
	if err != nil {
		t.Fatal(err)
	}
	if _, err := brokenResolver(reqWithBearer(tokNew)); err == nil {
		t.Fatal("expected revocation store error to fail closed")
	}
}

func TestDelegationVerifyWithKeysRotation(t *testing.T) {
	p, _ := DemoIdentity("demo-engineer")
	keyV1 := []byte("delegation-signing-key-version-1")
	keyV2 := []byte("delegation-signing-key-version-2")

	tokV1 := Sign(p, keyV1)
	tokV2 := Sign(p, keyV2)

	// Overlapping rotation window: active keyV2 + previous keyV1 both verify.
	got1, err := VerifyWithKeys(tokV1, keyV2, keyV1)
	if err != nil || got1.UserID != p.UserID || got1.IssuedAt == 0 {
		t.Fatalf("previous key failed during rotation window: %v %+v", err, got1)
	}
	got2, err := VerifyWithKeys(tokV2, keyV2, keyV1)
	if err != nil || got2.UserID != p.UserID {
		t.Fatalf("active key failed during rotation window: %v", err)
	}

	// After retiring keyV1, only keyV2 verifies.
	if _, err := VerifyWithKeys(tokV1, keyV2); err == nil {
		t.Fatal("retired delegation key accepted")
	}
	// Empty keys fail closed.
	if _, err := VerifyWithKeys(tokV2, nil, []byte{}); err == nil {
		t.Fatal("empty key ring accepted delegation")
	}
}
