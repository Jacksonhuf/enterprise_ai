package governance

import (
	"context"
	"encoding/json"
	"errors"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
	"time"

	"github.com/golang-jwt/jwt/v5"
)

func TestMemoryIdentityDirectoryTenantIsolationAndDynamicGroups(t *testing.T) {
	dir := NewMemoryIdentityDirectory("OIDC企业目录")
	if err := dir.UpsertGroup(DirectoryGroup{ID: "ops-east", TenantID: "42", Name: "华东运营组"}); err != nil {
		t.Fatal(err)
	}
	if err := dir.UpsertGroup(DirectoryGroup{ID: "ops-west", TenantID: "43", Name: "华西运营组"}); err != nil {
		t.Fatal(err)
	}
	if err := dir.UpsertUser(DirectoryUser{ID: "alice", TenantID: "42", Name: "陈晓", Role: "user", Scope: "east"}); err != nil {
		t.Fatal(err)
	}
	if err := dir.UpsertUser(DirectoryUser{ID: "bob", TenantID: "42", Name: "李强", Role: "user", Scope: "east", Status: DirectoryStatusDisabled, Groups: []string{"ops-east"}}); err != nil {
		t.Fatal(err)
	}
	if err := dir.UpsertUser(DirectoryUser{ID: "eve", TenantID: "43", Name: "异企成员", Role: "user", Scope: "west", Groups: []string{"ops-west"}}); err != nil {
		t.Fatal(err)
	}

	ctx := context.Background()
	if err := dir.AddUserToGroup("42", "alice", "ops-east"); err != nil {
		t.Fatal(err)
	}
	// Cross-tenant group assignment must fail.
	if err := dir.AddUserToGroup("42", "alice", "ops-west"); err == nil {
		t.Fatal("expected cross-tenant group assignment to fail")
	}

	// Active member count only counts ACTIVE users.
	grp, ok, err := dir.GetGroup(ctx, "42", "ops-east")
	if err != nil || !ok || grp.Members != 1 {
		t.Fatalf("expected 1 active member in ops-east, got ok=%v members=%d err=%v", ok, grp.Members, err)
	}

	// Cross-tenant lookup must not leak users or groups.
	if _, ok, err := dir.GetUser(ctx, "43", "alice"); err != nil || ok {
		t.Fatalf("expected tenant 43 not to see tenant 42 user, got ok=%v err=%v", ok, err)
	}
	t42Users, err := dir.ListUsers(ctx, "42")
	if err != nil || len(t42Users) != 2 {
		t.Fatalf("expected 2 tenant-42 users, got %d err=%v", len(t42Users), err)
	}

	// Disabling a group immediately hides it from user's active groups.
	if err := dir.SetGroupStatus("42", "ops-east", DirectoryStatusDisabled); err != nil {
		t.Fatal(err)
	}
	u, ok, err := dir.GetUser(ctx, "42", "alice")
	if err != nil || !ok || len(u.Groups) != 0 {
		t.Fatalf("expected disabled group excluded from user groups, got %v err=%v", u.Groups, err)
	}
	if err := dir.SetGroupStatus("42", "ops-east", DirectoryStatusActive); err != nil {
		t.Fatal(err)
	}
	if err := dir.RemoveUserFromGroup("42", "alice", "ops-east"); err != nil {
		t.Fatal(err)
	}
	u, ok, err = dir.GetUser(ctx, "42", "alice")
	if err != nil || !ok || len(u.Groups) != 0 {
		t.Fatalf("expected group removed, got %v err=%v", u.Groups, err)
	}
}

func TestHTTPIdentityDirectoryValidationAndFailClosed(t *testing.T) {
	if _, err := NewHTTPIdentityDirectory(HTTPDirectoryConfig{BaseURL: "http://idp.internal"}); err == nil {
		t.Fatal("expected non-https URL rejected when AllowInsecureHTTP is false")
	}

	var mode string
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.Header.Get("Authorization") != "Bearer dir-secret" {
			w.WriteHeader(http.StatusUnauthorized)
			return
		}
		tenant := r.Header.Get("X-Tenant-ID")
		switch mode {
		case "ok":
			switch r.URL.Path {
			case "/users/alice":
				_ = json.NewEncoder(w).Encode(DirectoryUser{ID: "alice", TenantID: tenant, Name: "陈晓", Role: "user", Scope: "east", Groups: []string{"ops-east"}, Status: DirectoryStatusActive})
			case "/users":
				_ = json.NewEncoder(w).Encode(map[string]any{"items": []DirectoryUser{{ID: "alice", TenantID: tenant, Name: "陈晓", Role: "user", Scope: "east", Groups: []string{"ops-east"}, Status: DirectoryStatusActive}}})
			case "/groups/ops-east":
				_ = json.NewEncoder(w).Encode(DirectoryGroup{ID: "ops-east", TenantID: tenant, Name: "华东运营组", Members: 1, Status: DirectoryStatusActive})
			case "/groups":
				_ = json.NewEncoder(w).Encode(map[string]any{"items": []DirectoryGroup{{ID: "ops-east", TenantID: tenant, Name: "华东运营组", Members: 1, Status: DirectoryStatusActive}}})
			default:
				w.WriteHeader(http.StatusNotFound)
			}
		case "cross-tenant":
			_ = json.NewEncoder(w).Encode(DirectoryUser{ID: "alice", TenantID: "43", Name: "Spoof", Status: DirectoryStatusActive})
		case "oversized":
			_, _ = w.Write([]byte(`{"id":"` + strings.Repeat("a", maxDirectoryResponseBytes+64) + `"}`))
		case "error":
			w.WriteHeader(http.StatusInternalServerError)
		}
	}))
	defer srv.Close()

	dir, err := NewHTTPIdentityDirectory(HTTPDirectoryConfig{
		BaseURL:           srv.URL,
		BearerToken:       "dir-secret",
		AllowInsecureHTTP: true,
	})
	if err != nil {
		t.Fatal(err)
	}

	ctx := context.Background()
	mode = "ok"
	u, ok, err := dir.GetUser(ctx, "42", "alice")
	if err != nil || !ok || u.ID != "alice" || !HasGroup(u.Groups, "ops-east") {
		t.Fatalf("unexpected GetUser result: u=%+v ok=%v err=%v", u, ok, err)
	}
	if _, ok, err := dir.GetUser(ctx, "42", "missing"); err != nil || ok {
		t.Fatalf("expected 404 to return ok=false, err=nil; got ok=%v err=%v", ok, err)
	}
	g, ok, err := dir.GetGroup(ctx, "42", "ops-east")
	if err != nil || !ok || g.Name != "华东运营组" {
		t.Fatalf("unexpected GetGroup result: g=%+v ok=%v err=%v", g, ok, err)
	}

	mode = "cross-tenant"
	if _, _, err := dir.GetUser(ctx, "42", "alice"); err == nil {
		t.Fatal("expected cross-tenant mismatch to fail closed")
	}

	mode = "oversized"
	if _, _, err := dir.GetUser(ctx, "42", "alice"); err == nil {
		t.Fatal("expected oversized directory response to fail closed")
	}

	mode = "error"
	if _, _, err := dir.GetUser(ctx, "42", "alice"); err == nil {
		t.Fatal("expected HTTP 500 to fail closed")
	}
}

type failingDirectory struct{}

func (failingDirectory) GetUser(context.Context, string, string) (DirectoryUser, bool, error) {
	return DirectoryUser{}, false, errors.New("directory unreachable")
}
func (failingDirectory) ListUsers(context.Context, string) ([]DirectoryUser, error) {
	return nil, errors.New("directory unreachable")
}
func (failingDirectory) GetGroup(context.Context, string, string) (DirectoryGroup, bool, error) {
	return DirectoryGroup{}, false, errors.New("directory unreachable")
}
func (failingDirectory) ListGroups(context.Context, string) ([]DirectoryGroup, error) {
	return nil, errors.New("directory unreachable")
}
func (failingDirectory) ListRoles(context.Context, string) ([]DirectoryRole, error) {
	return nil, errors.New("directory unreachable")
}

func TestJWTIdentityResolverGroupsAndLiveDirectorySync(t *testing.T) {
	priv := mustRSAKey(t)
	ring := NewStaticKeyRing(map[string]any{"k1": &priv.PublicKey})
	now := time.Date(2026, 12, 1, 10, 0, 0, 0, time.UTC)

	dir := NewMemoryIdentityDirectory("OIDC")
	_ = dir.UpsertGroup(DirectoryGroup{ID: "ops-east", TenantID: "42", Name: "华东运营组"})
	_ = dir.UpsertUser(DirectoryUser{ID: "u-alice", TenantID: "42", Name: "陈晓", Role: "user", Scope: "east", Groups: []string{"ops-east"}})

	resolver, err := NewJWTIdentityResolver(JWTConfig{
		Issuer:    "https://idp.example.com",
		Audience:  "cognara-api",
		KeySet:    ring,
		Directory: dir,
		Now:       func() time.Time { return now },
	})
	if err != nil {
		t.Fatal(err)
	}

	tok := signJWT(t, jwt.SigningMethodRS256, "k1", priv, jwt.MapClaims{
		"iss":       "https://idp.example.com",
		"aud":       "cognara-api",
		"sub":       "u-alice",
		"tenant_id": "42",
		"role":      "user",
		"groups":    []string{"stale-group"},
		"jti":       "jti-1",
		"iat":       now.Unix(),
		"exp":       now.Add(10 * time.Minute).Unix(),
	})

	req := httptest.NewRequest(http.MethodGet, "/api/v1/cognitive/me", nil)
	req.Header.Set("Authorization", "Bearer "+tok)

	p, err := resolver(req)
	if err != nil {
		t.Fatalf("expected valid resolution, got %v", err)
	}
	if p.TokenID != "jti-1" || p.Expires != now.Add(10*time.Minute).Unix() {
		t.Fatalf("expected jti and exp preserved, got %+v", p)
	}
	if !HasGroup(p.Groups, "ops-east") || HasGroup(p.Groups, "stale-group") {
		t.Fatalf("expected live directory groups to override stale claim, got %v", p.Groups)
	}
	if p.Name != "陈晓" || p.Scope != "east" {
		t.Fatalf("expected directory name/scope enrichment, got %+v", p)
	}

	// Disabling user in directory fails closed immediately.
	_ = dir.SetUserStatus("42", "u-alice", DirectoryStatusDisabled)
	if _, err := resolver(req); err == nil {
		t.Fatal("expected disabled directory user to be rejected")
	}

	// Directory outage fails closed.
	outageResolver, err := NewJWTIdentityResolver(JWTConfig{
		Issuer:    "https://idp.example.com",
		Audience:  "cognara-api",
		KeySet:    ring,
		Directory: failingDirectory{},
		Now:       func() time.Time { return now },
	})
	if err != nil {
		t.Fatal(err)
	}
	if _, err := outageResolver(req); err == nil {
		t.Fatal("expected directory outage to fail closed")
	}
}
