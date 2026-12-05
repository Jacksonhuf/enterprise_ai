package api_test

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"io"
	"net/http"
	"testing"
	"time"

	"github.com/golang-jwt/jwt/v5"

	"github.com/Tencent/WeKnora/internal/platform/governance"
)

type failingIdentityDirectory struct{}

func (failingIdentityDirectory) GetUser(context.Context, string, string) (governance.DirectoryUser, bool, error) {
	return governance.DirectoryUser{}, false, errors.New("directory unavailable")
}
func (failingIdentityDirectory) ListUsers(context.Context, string) ([]governance.DirectoryUser, error) {
	return nil, errors.New("directory unavailable")
}
func (failingIdentityDirectory) GetGroup(context.Context, string, string) (governance.DirectoryGroup, bool, error) {
	return governance.DirectoryGroup{}, false, errors.New("directory unavailable")
}
func (failingIdentityDirectory) ListGroups(context.Context, string) ([]governance.DirectoryGroup, error) {
	return nil, errors.New("directory unavailable")
}
func (failingIdentityDirectory) ListRoles(context.Context, string) ([]governance.DirectoryRole, error) {
	return nil, errors.New("directory unavailable")
}

func TestR10AuthModeEndpoint(t *testing.T) {
	f := setup(t)

	getMode := func() map[string]any {
		t.Helper()
		resp, err := http.Get(f.host.URL + "/api/v1/cognitive/auth-mode")
		if err != nil {
			t.Fatal(err)
		}
		defer resp.Body.Close()
		if resp.StatusCode != 200 {
			t.Fatalf("auth-mode status=%d want 200", resp.StatusCode)
		}
		raw, _ := io.ReadAll(resp.Body)
		return decode(t, raw)
	}

	// Demo mode
	f.server.AllowDemoIdentities = true
	f.server.ResolveBrowserIdentity = nil
	got := getMode()
	if got["auth_mode"] != "demo" || got["demo_identities_enabled"] != true {
		t.Fatalf("expected demo mode, got %v", got)
	}

	// Unconfigured mode (fail closed)
	f.server.AllowDemoIdentities = false
	got = getMode()
	if got["auth_mode"] != "unconfigured" || got["demo_identities_enabled"] != false {
		t.Fatalf("expected unconfigured mode, got %v", got)
	}

	// Shared SSO mode takes precedence over AllowDemoIdentities and sanitizes unsafe login URLs
	f.server.AllowDemoIdentities = true
	f.server.AuthProviderName = "企业 OIDC"
	f.server.AuthLoginURL = "javascript:alert(1)"
	f.server.ResolveBrowserIdentity = func(*http.Request) (governance.Principal, error) {
		return governance.Principal{}, errors.New("unauthenticated")
	}
	got = getMode()
	if got["auth_mode"] != "shared_sso" || got["demo_identities_enabled"] != false || got["provider_name"] != "企业 OIDC" || got["sso_login_url"] != "" {
		t.Fatalf("unexpected shared_sso auth-mode payload: %v", got)
	}

	f.server.AuthLoginURL = "https://sso.corp.example/login"
	got = getMode()
	if got["sso_login_url"] != "https://sso.corp.example/login" {
		t.Fatalf("expected safe https sso_login_url, got %v", got)
	}
	f.server.AuthLoginURL = "/api/v1/authkit/oidc/start"
	got = getMode()
	if got["sso_login_url"] != "/api/v1/authkit/oidc/start" {
		t.Fatalf("expected same-origin AuthKit login URL, got %v", got)
	}
}

func TestR10SharedIdentityDynamicGroupsDirectoryAndLogout(t *testing.T) {
	f := setup(t)
	key := mustTestRSA(t)
	ring := governance.NewStaticKeyRing(map[string]any{"sso-1": &key.PublicKey})

	now := time.Now().UTC().Truncate(time.Second)
	clock := func() time.Time { return now }

	dir := governance.NewMemoryIdentityDirectory("企业OIDC目录")
	for _, g := range []governance.DirectoryGroup{
		{ID: "supply-east", TenantID: "42", Name: "华东供应链组"},
		{ID: "admins-42", TenantID: "42", Name: "华东治理管理员组"},
		{ID: "west-only", TenantID: "43", Name: "华西隔离组"},
	} {
		if err := dir.UpsertGroup(g); err != nil {
			t.Fatal(err)
		}
	}
	for _, u := range []governance.DirectoryUser{
		{ID: "corp-alice", TenantID: "42", Name: "陈晓", Role: "user", Scope: "east"},
		{ID: "corp-admin", TenantID: "42", Name: "周明", Role: "admin", Scope: "east", Groups: []string{"admins-42"}},
		{ID: "corp-disabled", TenantID: "42", Name: "离职账号", Role: "user", Scope: "east", Status: governance.DirectoryStatusDisabled},
		{ID: "corp-eve", TenantID: "43", Name: "异企用户", Role: "admin", Scope: "west", Groups: []string{"west-only"}},
	} {
		if err := dir.UpsertUser(u); err != nil {
			t.Fatal(err)
		}
	}

	revocations := governance.NewRevocationList()
	resolver, err := governance.NewJWTIdentityResolver(governance.JWTConfig{
		Issuer:     "https://sso.corp.example",
		Audience:   "cognara-api",
		KeySet:     ring,
		RequireJTI: true,
		Revocation: revocations,
		Directory:  dir,
		Now:        clock,
	})
	if err != nil {
		t.Fatal(err)
	}

	f.server.AllowDemoIdentities = false
	f.server.ResolveBrowserIdentity = resolver
	f.server.RevocationChecker = revocations
	f.server.IdentityDirectory = dir
	f.server.AuthProviderName = "企业OIDC"
	f.server.Now = clock

	issue := func(sub, tenant, role, aud, jti string, iat, exp time.Time) string {
		return signTestJWT(t, "sso-1", key, jwt.MapClaims{
			"iss":       "https://sso.corp.example",
			"aud":       aud,
			"sub":       sub,
			"tenant_id": tenant,
			"role":      role,
			"scope":     "east",
			"jti":       jti,
			"iat":       iat.Unix(),
			"exp":       exp.Unix(),
		})
	}

	aliceTok := issue("corp-alice", "42", "user", "cognara-api", "jti-alice-1", now, now.Add(30*time.Minute))
	adminTok := issue("corp-admin", "42", "admin", "cognara-api", "jti-admin-1", now, now.Add(30*time.Minute))
	eveTok := issue("corp-eve", "43", "admin", "cognara-api", "jti-eve-1", now, now.Add(30*time.Minute))

	// 1. Expired, wrong-aud, demo credential, and disabled user are all rejected (401).
	expiredTok := issue("corp-alice", "42", "user", "cognara-api", "jti-exp", now.Add(-20*time.Minute), now.Add(-5*time.Minute))
	wrongAudTok := issue("corp-alice", "42", "user", "wrong-service", "jti-aud", now, now.Add(15*time.Minute))
	disabledTok := issue("corp-disabled", "42", "user", "cognara-api", "jti-dis", now, now.Add(15*time.Minute))
	for _, tok := range []string{expiredTok, wrongAudTok, disabledTok, "demo-admin", "demo-user"} {
		f.request(tok, "GET", "/api/v1/cognitive/me", nil, 401)
	}

	// 2. Governance directory returns real tenant-scoped users & groups with ZERO demo leakage.
	usersRes := decode(t, f.request(adminTok, "GET", "/api/v1/cognitive/governance/users", nil, 200))
	userItems := usersRes["items"].([]any)
	if len(userItems) != 3 {
		t.Fatalf("expected 3 tenant-42 directory users, got %v", userItems)
	}
	for _, raw := range userItems {
		row := raw.(map[string]any)
		id := row["id"].(string)
		if id == "demo-user" || id == "demo-admin" || id == "corp-eve" {
			t.Fatalf("unexpected leaked user in tenant-42 directory: %v", row)
		}
	}

	groupsRes := decode(t, f.request(adminTok, "GET", "/api/v1/cognitive/governance/groups", nil, 200))
	groupItems := groupsRes["items"].([]any)
	if len(groupItems) != 2 {
		t.Fatalf("expected 2 tenant-42 groups, got %v", groupItems)
	}

	// Cross-tenant admin (tenant 43) only sees tenant 43 users/groups and cannot grant on tenant 42 app.
	eveUsers := decode(t, f.request(eveTok, "GET", "/api/v1/cognitive/governance/users", nil, 200))
	if len(eveUsers["items"].([]any)) != 1 {
		t.Fatalf("expected 1 tenant-43 user, got %v", eveUsers)
	}
	f.request(eveTok, "POST", "/api/v1/cognitive/governance/grants", map[string]any{
		"subject_type": "GROUP", "subject_id": "west-only",
		"resource_type": "APPLICATION", "resource_id": "channel-replenishment",
		"action": "application.use", "scope": "east",
	}, 400)

	// Tenant 42 admin cannot grant to demo accounts, disabled users, or tenant-43 groups.
	for _, badGrant := range []map[string]any{
		{"subject_type": "USER", "subject_id": "demo-user", "resource_type": "APPLICATION", "resource_id": "channel-replenishment", "action": "application.use", "scope": "east"},
		{"subject_type": "USER", "subject_id": "corp-disabled", "resource_type": "APPLICATION", "resource_id": "channel-replenishment", "action": "application.use", "scope": "east"},
		{"subject_type": "GROUP", "subject_id": "all-users", "resource_type": "APPLICATION", "resource_id": "channel-replenishment", "action": "application.use", "scope": "east"},
		{"subject_type": "GROUP", "subject_id": "west-only", "resource_type": "APPLICATION", "resource_id": "channel-replenishment", "action": "application.use", "scope": "east"},
	} {
		f.request(adminTok, "POST", "/api/v1/cognitive/governance/grants", badGrant, 400)
	}

	// 3. Dynamic group changes immediately affect app visibility and session access WITHOUT re-issuing JWT.
	// Initially corp-alice has no groups -> cannot see or use channel-replenishment (even though seeded all-users grant exists).
	appsBefore := decode(t, f.request(aliceTok, "GET", "/api/v1/cognitive/apps", nil, 200))
	if len(appsBefore["items"].([]any)) != 0 {
		t.Fatalf("ungrouped user should see 0 apps, got %v", appsBefore)
	}
	f.request(aliceTok, "POST", "/api/v1/cognitive/apps/channel-replenishment/sessions", map[string]any{"title": "Blocked"}, 403)

	// Admin grants supply-east access to channel-replenishment.
	f.request(adminTok, "POST", "/api/v1/cognitive/governance/grants", map[string]any{
		"subject_type": "GROUP", "subject_id": "supply-east",
		"resource_type": "APPLICATION", "resource_id": "channel-replenishment",
		"action": "application.use", "scope": "east",
	}, 200)
	// Alice is not in supply-east yet -> still denied.
	f.request(aliceTok, "POST", "/api/v1/cognitive/apps/channel-replenishment/sessions", map[string]any{"title": "Still blocked"}, 403)

	// Add alice to supply-east in the shared directory -> immediately authorized on the SAME JWT!
	if err := dir.AddUserToGroup("42", "corp-alice", "supply-east"); err != nil {
		t.Fatal(err)
	}
	meAfterAdd := decode(t, f.request(aliceTok, "GET", "/api/v1/cognitive/me", nil, 200))
	if groups, ok := meAfterAdd["groups"].([]any); !ok || len(groups) != 1 || groups[0] != "supply-east" {
		t.Fatalf("expected /me to reflect live group membership, got %v", meAfterAdd)
	}
	appsAfterAdd := decode(t, f.request(aliceTok, "GET", "/api/v1/cognitive/apps", nil, 200))
	if len(appsAfterAdd["items"].([]any)) != 1 {
		t.Fatalf("expected alice to see channel-replenishment after group add, got %v", appsAfterAdd)
	}
	createdSession := decode(t, f.request(aliceTok, "POST", "/api/v1/cognitive/apps/channel-replenishment/sessions", map[string]any{"title": "Group Authorized"}, 200))
	sessionID, ok := createdSession["session_id"].(string)
	if !ok || sessionID == "" {
		t.Fatalf("expected session_id in createSession response, got %v", createdSession)
	}
	f.request(aliceTok, "GET", "/api/v1/sessions/"+sessionID, nil, 200)

	// Remove alice from supply-east -> immediately loses access on the SAME JWT!
	if err := dir.RemoveUserFromGroup("42", "corp-alice", "supply-east"); err != nil {
		t.Fatal(err)
	}
	appsAfterRemove := decode(t, f.request(aliceTok, "GET", "/api/v1/cognitive/apps", nil, 200))
	if len(appsAfterRemove["items"].([]any)) != 0 {
		t.Fatalf("expected alice to lose app visibility immediately after group removal, got %v", appsAfterRemove)
	}
	f.request(aliceTok, "POST", "/api/v1/cognitive/apps/channel-replenishment/sessions", map[string]any{"title": "Revoked"}, 403)
	f.request(aliceTok, "GET", "/api/v1/sessions/"+sessionID, nil, 403)

	// Re-add alice to supply-east, then disable the group -> immediately loses access.
	if err := dir.AddUserToGroup("42", "corp-alice", "supply-east"); err != nil {
		t.Fatal(err)
	}
	f.request(aliceTok, "GET", "/api/v1/sessions/"+sessionID, nil, 200)
	if err := dir.SetGroupStatus("42", "supply-east", governance.DirectoryStatusDisabled); err != nil {
		t.Fatal(err)
	}
	f.request(aliceTok, "GET", "/api/v1/sessions/"+sessionID, nil, 403)
	if err := dir.SetGroupStatus("42", "supply-east", governance.DirectoryStatusActive); err != nil {
		t.Fatal(err)
	}

	// 4. Logout revokes active JWT, revokes pre-logout service delegations, and writes audit event.
	delegationBeforeLogout := governance.Sign(governance.Principal{
		TenantID: "42", UserID: "corp-alice", Role: "user", Scope: "east",
		ApplicationID: "channel-replenishment", ReleaseID: "release-r10-1", TurnID: "turn-r10-1",
		Audience: "cognitive-business", Purpose: "application_turn", Groups: []string{"supply-east"},
	}, f.server.SigningKey)

	callIntrospect := func(delegation string) map[string]any {
		t.Helper()
		raw, _ := json.Marshal(map[string]any{"audience": "cognitive-business", "purpose": "application_turn"})
		req, _ := http.NewRequest("POST", f.host.URL+"/internal/v1/identity/introspect", bytes.NewReader(raw))
		req.Header.Set("Authorization", "Bearer "+f.server.ServiceToken)
		req.Header.Set("X-Delegation-Token", delegation)
		req.Header.Set("Content-Type", "application/json")
		resp, err := http.DefaultClient.Do(req)
		if err != nil {
			t.Fatal(err)
		}
		defer resp.Body.Close()
		out, _ := io.ReadAll(resp.Body)
		return decode(t, out)
	}
	if res := callIntrospect(delegationBeforeLogout); res["active"] != true {
		t.Fatalf("expected delegation active before logout, got %v", res)
	}

	now = time.Now().UTC()
	logoutRes := decode(t, f.request(aliceTok, "POST", "/api/v1/cognitive/logout", nil, 200))
	if logoutRes["logged_out"] != true || logoutRes["revoked"] != true {
		t.Fatalf("unexpected logout response: %v", logoutRes)
	}

	// Old JWT is immediately rejected.
	f.request(aliceTok, "GET", "/api/v1/cognitive/me", nil, 401)
	// Pre-logout delegation is immediately inactive.
	if res := callIntrospect(delegationBeforeLogout); res["active"] != false {
		t.Fatalf("expected pre-logout delegation revoked, got %v", res)
	}

	// Audit log contains identity.logout for corp-alice.
	auditRes := decode(t, f.request(adminTok, "GET", "/api/v1/cognitive/governance/audit", nil, 200))
	foundLogoutAudit := false
	for _, raw := range auditRes["items"].([]any) {
		ev := raw.(map[string]any)
		if ev["action"] == "identity.logout" && ev["actor_user_id"] == "corp-alice" {
			foundLogoutAudit = true
			break
		}
	}
	if !foundLogoutAudit {
		t.Fatalf("expected identity.logout audit event, got %v", auditRes)
	}

	// A fresh JWT minted after logout succeeds.
	now = now.Add(2 * time.Second)
	aliceReLoginTok := issue("corp-alice", "42", "user", "cognara-api", "jti-alice-2", now, now.Add(30*time.Minute))
	f.request(aliceReLoginTok, "GET", "/api/v1/cognitive/me", nil, 200)
}

func TestR10NoDirectorySharedSSOAndDirectoryOutageFailClosed(t *testing.T) {
	f := setup(t)
	f.server.AllowDemoIdentities = false
	f.server.IdentityDirectory = nil
	f.server.ResolveBrowserIdentity = func(r *http.Request) (governance.Principal, error) {
		if r.Header.Get("Authorization") == "Bearer sso-admin" {
			return governance.Principal{TenantID: "42", UserID: "corp-admin", Role: "admin", Scope: "east"}, nil
		}
		return governance.Principal{}, errors.New("unauthorized")
	}

	// Without IdentityDirectory in shared_sso mode, governance MUST NOT return demo users/groups.
	users := decode(t, f.request("sso-admin", "GET", "/api/v1/cognitive/governance/users", nil, 200))
	if len(users["items"].([]any)) != 0 {
		t.Fatalf("expected empty users without directory in shared_sso mode, got %v", users)
	}
	groups := decode(t, f.request("sso-admin", "GET", "/api/v1/cognitive/governance/groups", nil, 200))
	if len(groups["items"].([]any)) != 0 {
		t.Fatalf("expected empty groups without directory in shared_sso mode, got %v", groups)
	}
	// Granting to hardcoded demo subjects must be rejected.
	f.request("sso-admin", "POST", "/api/v1/cognitive/governance/grants", map[string]any{
		"subject_type": "USER", "subject_id": "demo-user",
		"resource_type": "APPLICATION", "resource_id": "channel-replenishment",
		"action": "application.use", "scope": "east",
	}, 400)
	f.request("sso-admin", "POST", "/api/v1/cognitive/governance/grants", map[string]any{
		"subject_type": "GROUP", "subject_id": "all-users",
		"resource_type": "APPLICATION", "resource_id": "channel-replenishment",
		"action": "application.use", "scope": "east",
	}, 400)

	// When IdentityDirectory is configured and fails, requests fail closed with 503.
	f.server.IdentityDirectory = failingIdentityDirectory{}
	f.request("sso-admin", "GET", "/api/v1/cognitive/me", nil, 503)
}
