package authkit

import (
	"context"
	"net/http"
	"net/http/httptest"
	"path/filepath"
	"strings"
	"testing"
	"time"
)

func testKit(t *testing.T) *Kit {
	t.Helper()
	cfg := DefaultConfig()
	cfg.Enabled = true
	cfg.IssuerURL = "https://idp.example.test"
	cfg.ClientID = "client"
	cfg.RedirectURL = "https://app.example.test/api/v1/authkit/oidc/callback"
	cfg.JWTKey = []byte(strings.Repeat("j", 32))
	cfg.StateKey = []byte(strings.Repeat("s", 32))
	cfg.StorePath = filepath.Join(t.TempDir(), "authkit.json")
	if err := cfg.Validate(); err != nil {
		t.Fatal(err)
	}
	store, err := NewFileStore(cfg.StorePath)
	if err != nil {
		t.Fatal(err)
	}
	return &Kit{cfg: cfg, store: store, now: time.Now}
}

func TestStateIsSignedExpiresAndRejectsTampering(t *testing.T) {
	key := []byte(strings.Repeat("k", 32))
	now := time.Now().UTC()
	payload := statePayload{
		Nonce: "nonce", RedirectURI: "https://app.example.test/callback",
		ReturnTo: "/apps", IssuedAt: now.Unix(),
	}
	signed, err := signState(key, payload, now)
	if err != nil {
		t.Fatal(err)
	}
	got, err := verifyState(key, signed, now, 10*time.Minute)
	if err != nil || got.Nonce != payload.Nonce || got.ReturnTo != "/apps" {
		t.Fatalf("state round trip failed: %+v %v", got, err)
	}
	if _, err := verifyState(key, signed+"x", now, 10*time.Minute); err == nil {
		t.Fatal("tampered state accepted")
	}
	if _, err := verifyState(key, signed, now.Add(11*time.Minute), 10*time.Minute); err == nil {
		t.Fatal("expired state accepted")
	}
	payload.ReturnTo = "https://attacker.example/"
	unsafe, _ := signState(key, payload, now)
	if _, err := verifyState(key, unsafe, now, 10*time.Minute); err == nil {
		t.Fatal("external return URL accepted")
	}
}

func TestIdentityProvisioningConflictAndRefreshRotation(t *testing.T) {
	kit := testKit(t)
	identity := Identity{
		Issuer: kit.cfg.IssuerURL, Subject: "subject-1", Email: "user@example.test",
		Name: "User", TenantID: "42", Role: "engineer", Scope: "east",
	}
	user, err := kit.store.FindOrProvision(context.Background(), identity)
	if err != nil {
		t.Fatal(err)
	}
	second, err := kit.store.FindOrProvision(context.Background(), identity)
	if err != nil || second.ID != user.ID {
		t.Fatal("identity was not stable")
	}
	conflict := identity
	conflict.Subject = "subject-2"
	if _, err := kit.store.FindOrProvision(context.Background(), conflict); err != ErrIdentityConflict {
		t.Fatalf("email conflict was not rejected: %v", err)
	}

	refresh, err := kit.issueRefresh(context.Background(), user, "")
	if err != nil {
		t.Fatal(err)
	}
	rotatedUser, rotated, _, err := kit.rotateRefresh(context.Background(), refresh)
	if err != nil || rotatedUser.ID != user.ID || rotated == refresh {
		t.Fatalf("refresh rotation failed: %+v %q %v", rotatedUser, rotated, err)
	}
	if _, _, _, err := kit.rotateRefresh(context.Background(), refresh); err == nil {
		t.Fatal("old refresh token was reusable")
	}
}

func TestJWTAuthenticationAndLogoutRevocation(t *testing.T) {
	kit := testKit(t)
	user, err := kit.store.FindOrProvision(context.Background(), Identity{
		Issuer: kit.cfg.IssuerURL, Subject: "subject", Name: "User",
		TenantID: "42", Role: "admin", Scope: "east",
	})
	if err != nil {
		t.Fatal(err)
	}
	access, _, _, err := kit.issueAccess(user)
	if err != nil {
		t.Fatal(err)
	}
	request := httptest.NewRequest(http.MethodGet, "/", nil)
	request.Header.Set("Authorization", "Bearer "+access)
	authenticated, err := kit.Authenticate(request)
	if err != nil || authenticated.ID != user.ID {
		t.Fatalf("JWT authentication failed: %+v %v", authenticated, err)
	}
	originalNow := kit.now
	kit.now = func() time.Time { return time.Now().UTC().Add(2 * time.Hour) }
	if _, err := kit.Authenticate(request); err == nil {
		t.Fatal("expired JWT remained valid")
	}
	kit.now = originalNow
	response := httptest.NewRecorder()
	if err := kit.Logout(context.Background(), response, request); err != nil {
		t.Fatal(err)
	}
	if _, err := kit.Authenticate(request); err == nil {
		t.Fatal("revoked JWT remained valid")
	}
}

func TestDisabledUserAndRoleRevocationAreRechecked(t *testing.T) {
	kit := testKit(t)
	user, err := kit.store.FindOrProvision(context.Background(), Identity{
		Issuer: kit.cfg.IssuerURL, Subject: "subject", Name: "User",
		TenantID: "42", Role: "engineer", Scope: "east",
	})
	if err != nil {
		t.Fatal(err)
	}
	access, _, _, err := kit.issueAccess(user)
	if err != nil {
		t.Fatal(err)
	}
	request := httptest.NewRequest(http.MethodGet, "/", nil)
	request.Header.Set("Authorization", "Bearer "+access)
	store := kit.store.(*FileStore)
	if err := store.SetUserRole(context.Background(), user.ID, "admin"); err != nil {
		t.Fatal(err)
	}
	current, err := kit.Authenticate(request)
	if err != nil || current.Role != "admin" {
		t.Fatalf("role change was not applied: %+v %v", current, err)
	}
	if err := store.SetUserActive(context.Background(), user.ID, false); err != nil {
		t.Fatal(err)
	}
	if _, err := kit.Authenticate(request); err == nil {
		t.Fatal("disabled user remained authenticated")
	}
}

func TestConfigEnvFailsClosed(t *testing.T) {
	values := map[string]string{
		"COGNARA_AUTHKIT_ENABLED": "true",
	}
	if _, err := ConfigFromEnv(func(key string) string { return values[key] }); err == nil {
		t.Fatal("incomplete AuthKit configuration was accepted")
	}
	disabled, err := ConfigFromEnv(func(key string) string {
		if key == "COGNARA_AUTHKIT_ENABLED" {
			return "false"
		}
		return ""
	})
	if err != nil || disabled.Enabled {
		t.Fatalf("disabled config failed: %+v %v", disabled, err)
	}
}

func TestConfigFromEnvLoadsStandaloneSettings(t *testing.T) {
	values := map[string]string{
		"COGNARA_AUTHKIT_ENABLED":            "true",
		"COGNARA_AUTHKIT_ISSUER_URL":         "https://idp.example.test",
		"COGNARA_AUTHKIT_CLIENT_ID":          "client",
		"COGNARA_AUTHKIT_CLIENT_SECRET":      "secret",
		"COGNARA_AUTHKIT_REDIRECT_URL":       "https://app.example.test/api/v1/authkit/oidc/callback",
		"COGNARA_AUTHKIT_STORE_PATH":         filepath.Join(t.TempDir(), "authkit.json"),
		"COGNARA_AUTHKIT_JWT_KEY":            strings.Repeat("j", 32),
		"COGNARA_AUTHKIT_STATE_KEY":          strings.Repeat("s", 32),
		"COGNARA_AUTHKIT_TENANT_CLAIM":       "organization_id",
		"COGNARA_AUTHKIT_ALLOWED_TENANT_IDS": "42,43",
	}
	cfg, err := ConfigFromEnv(func(key string) string { return values[key] })
	if err != nil || !cfg.Enabled || cfg.TenantClaim != "organization_id" ||
		len(cfg.AllowedTenantIDs) != 2 || cfg.JWTAudienceValue() != "client" {
		t.Fatalf("unexpected config: %+v %v", cfg, err)
	}
}

func TestClaimMappingRejectsUnlistedTenantAndNormalizesRole(t *testing.T) {
	cfg := DefaultConfig()
	cfg.AllowedTenantIDs = []string{"42"}
	identity, err := mapIdentity(cfg, "https://idp.example.test", "subject", oidcClaims{
		"tenant_id": "42", "role": "contributor", "name": "User",
	})
	if err != nil || identity.Role != "engineer" {
		t.Fatalf("valid claim mapping failed: %+v %v", identity, err)
	}
	if _, err := mapIdentity(cfg, "https://idp.example.test", "subject", oidcClaims{
		"tenant_id": "43",
	}); err != ErrIdentityNotAllowed {
		t.Fatalf("unlisted tenant accepted: %v", err)
	}
}

func TestTenantBoundaryAndIssuerSubjectIdentity(t *testing.T) {
	kit := testKit(t)
	first, err := kit.store.FindOrProvision(context.Background(), Identity{
		Issuer: "https://idp-one.example", Subject: "same-subject",
		TenantID: "42", Role: "user", Scope: "east",
	})
	if err != nil {
		t.Fatal(err)
	}
	second, err := kit.store.FindOrProvision(context.Background(), Identity{
		Issuer: "https://idp-two.example", Subject: "same-subject",
		TenantID: "43", Role: "user", Scope: "west",
	})
	if err != nil {
		t.Fatal(err)
	}
	if first.ID == second.ID || first.TenantID != "42" || second.TenantID != "43" {
		t.Fatalf("issuer/subject or tenant boundary collapsed: %+v %+v", first, second)
	}
}
