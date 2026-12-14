//go:build weknora_host_bridge

package api

import (
	"context"
	"encoding/json"
	"errors"
	"net"
	"net/http"
	"net/http/httptest"
	"path/filepath"
	"strings"
	"sync"
	"testing"
	"time"

	"github.com/gin-gonic/gin"
	"go.uber.org/dig"

	"github.com/Tencent/WeKnora/internal/platform/adapters/host"
	"github.com/Tencent/WeKnora/internal/platform/governance"
	"github.com/Tencent/WeKnora/internal/types"
	"github.com/Tencent/WeKnora/internal/types/interfaces"
)

type stubHostTenantMemberRepo struct {
	mu      sync.RWMutex
	members []*types.TenantMember
	getErr  error
	listErr error
}

func (r *stubHostTenantMemberRepo) Create(context.Context, *types.TenantMember) error { return nil }
func (r *stubHostTenantMemberRepo) Get(_ context.Context, userID string, tenantID uint64) (*types.TenantMember, error) {
	r.mu.RLock()
	defer r.mu.RUnlock()
	if r.getErr != nil {
		return nil, r.getErr
	}
	for _, m := range r.members {
		if m != nil && m.UserID == userID && m.TenantID == tenantID && !m.DeletedAt.Valid {
			cp := *m
			return &cp, nil
		}
	}
	return nil, nil
}
func (r *stubHostTenantMemberRepo) ListByUser(context.Context, string) ([]*types.TenantMember, error) {
	return nil, nil
}
func (r *stubHostTenantMemberRepo) ListByTenant(_ context.Context, tenantID uint64) ([]*types.TenantMember, error) {
	r.mu.RLock()
	defer r.mu.RUnlock()
	if r.listErr != nil {
		return nil, r.listErr
	}
	out := []*types.TenantMember{}
	for _, m := range r.members {
		if m != nil && m.TenantID == tenantID && !m.DeletedAt.Valid {
			cp := *m
			out = append(out, &cp)
		}
	}
	return out, nil
}
func (r *stubHostTenantMemberRepo) CountFilteredByTenant(context.Context, uint64, string) (int64, error) {
	return 0, nil
}
func (r *stubHostTenantMemberRepo) ListPagedByTenant(context.Context, uint64, string, int, int) ([]*types.TenantMember, error) {
	return nil, nil
}
func (r *stubHostTenantMemberRepo) UpdateRole(_ context.Context, userID string, tenantID uint64, role types.TenantRole) error {
	r.mu.Lock()
	defer r.mu.Unlock()
	for _, m := range r.members {
		if m != nil && m.UserID == userID && m.TenantID == tenantID {
			m.Role = role
			return nil
		}
	}
	return errors.New("not found")
}
func (r *stubHostTenantMemberRepo) SoftDelete(context.Context, string, uint64) error { return nil }
func (r *stubHostTenantMemberRepo) CountActiveOwners(context.Context, uint64) (int64, error) {
	return 0, nil
}
func (r *stubHostTenantMemberRepo) HasAnyMembers(context.Context, uint64) (bool, error) {
	return false, nil
}
func (r *stubHostTenantMemberRepo) DemoteOwnerAtomically(context.Context, string, uint64, types.TenantRole) error {
	return nil
}
func (r *stubHostTenantMemberRepo) RemoveOwnerAtomically(context.Context, string, uint64) error {
	return nil
}

type stubHostUserRepo struct {
	mu       sync.RWMutex
	users    map[string]*types.User
	batchErr error
}

func (r *stubHostUserRepo) CreateUser(context.Context, *types.User) error { return nil }
func (r *stubHostUserRepo) GetUserByID(_ context.Context, id string) (*types.User, error) {
	r.mu.RLock()
	defer r.mu.RUnlock()
	if u, ok := r.users[id]; ok {
		cp := *u
		return &cp, nil
	}
	return nil, errors.New("not found")
}
func (r *stubHostUserRepo) GetUsersByIDs(_ context.Context, ids []string) (map[string]*types.User, error) {
	r.mu.RLock()
	defer r.mu.RUnlock()
	if r.batchErr != nil {
		return nil, r.batchErr
	}
	out := make(map[string]*types.User, len(ids))
	for _, id := range ids {
		if u, ok := r.users[id]; ok && u != nil && !u.DeletedAt.Valid {
			cp := *u
			out[id] = &cp
		}
	}
	return out, nil
}
func (r *stubHostUserRepo) GetUserByEmail(context.Context, string) (*types.User, error) {
	return nil, nil
}
func (r *stubHostUserRepo) GetUserByUsername(context.Context, string) (*types.User, error) {
	return nil, nil
}
func (r *stubHostUserRepo) GetUserByTenantID(context.Context, uint64) (*types.User, error) {
	return nil, nil
}
func (r *stubHostUserRepo) UpdateUser(context.Context, *types.User) error { return nil }
func (r *stubHostUserRepo) SetUserActive(_ context.Context, userID, _ string, active bool) (*types.User, error) {
	r.mu.Lock()
	defer r.mu.Unlock()
	u, ok := r.users[userID]
	if !ok {
		return nil, errors.New("not found")
	}
	u.IsActive = active
	cp := *u
	return &cp, nil
}
func (r *stubHostUserRepo) DeleteUser(context.Context, string) error { return nil }
func (r *stubHostUserRepo) ListUsers(context.Context, int, int) ([]*types.User, error) {
	return nil, nil
}
func (r *stubHostUserRepo) ListSystemAdmins(context.Context, int, int) ([]*types.User, int64, error) {
	return nil, 0, nil
}
func (r *stubHostUserRepo) RevokeSystemAdmin(context.Context, string, string) (*types.User, error) {
	return nil, nil
}
func (r *stubHostUserRepo) SearchUsers(context.Context, string, int) ([]*types.User, error) {
	return nil, nil
}

func TestHostIdentityDirectoryTenantIsolationRolesGroupsAndLiveDisable(t *testing.T) {
	members := &stubHostTenantMemberRepo{
		members: []*types.TenantMember{
			{UserID: "u-owner", TenantID: 42, Role: types.TenantRoleOwner, Status: types.TenantMemberStatusActive},
			{UserID: "u-eng", TenantID: 42, Role: types.TenantRoleContributor, Status: types.TenantMemberStatusActive},
			{UserID: "u-viewer", TenantID: 42, Role: types.TenantRoleViewer, Status: types.TenantMemberStatusActive},
			{UserID: "u-suspended", TenantID: 42, Role: types.TenantRoleViewer, Status: types.TenantMemberStatusSuspended},
			{UserID: "u-inactive", TenantID: 42, Role: types.TenantRoleAdmin, Status: types.TenantMemberStatusActive},
			{UserID: "u-other", TenantID: 43, Role: types.TenantRoleOwner, Status: types.TenantMemberStatusActive},
		},
	}
	users := &stubHostUserRepo{
		users: map[string]*types.User{
			"u-owner":     {ID: "u-owner", Username: "王敏", Email: "owner@example.com", TenantID: 42, IsActive: true},
			"u-eng":       {ID: "u-eng", Username: "", Email: "eng@example.com", TenantID: 42, IsActive: true},
			"u-viewer":    {ID: "u-viewer", Username: "陈晓", Email: "viewer@example.com", TenantID: 42, IsActive: true},
			"u-suspended": {ID: "u-suspended", Username: "暂停用户", Email: "sus@example.com", TenantID: 42, IsActive: true},
			"u-inactive":  {ID: "u-inactive", Username: "停用用户", Email: "off@example.com", TenantID: 42, IsActive: false},
			"u-other":     {ID: "u-other", Username: "异企用户", Email: "other@example.com", TenantID: 43, IsActive: true},
		},
	}

	dir, err := NewHostIdentityDirectory(members, users, "east")
	if err != nil {
		t.Fatalf("NewHostIdentityDirectory: %v", err)
	}
	ctx := context.Background()

	owner, ok, err := dir.GetUser(ctx, "42", "u-owner")
	if err != nil || !ok || owner.Role != "admin" || owner.Name != "王敏" || owner.Status != governance.DirectoryStatusActive {
		t.Fatalf("unexpected owner projection: u=%+v ok=%v err=%v", owner, ok, err)
	}
	if !governance.HasGroup(owner.Groups, HostGroupTenantAdmins) || !governance.HasGroup(owner.Groups, HostGroupTenantMembers) {
		t.Fatalf("expected admin+member groups, got %v", owner.Groups)
	}

	eng, ok, err := dir.GetUser(ctx, "42", "u-eng")
	if err != nil || !ok || eng.Role != "engineer" || eng.Name != "eng@example.com" || !governance.HasGroup(eng.Groups, HostGroupTenantBuilders) {
		t.Fatalf("unexpected engineer projection: u=%+v ok=%v err=%v", eng, ok, err)
	}

	// Cross-tenant lookup must not leak tenant 43 into tenant 42.
	if _, ok, err := dir.GetUser(ctx, "42", "u-other"); err != nil || ok {
		t.Fatalf("expected cross-tenant user to be absent, got ok=%v err=%v", ok, err)
	}
	// Non-canonical tenant IDs fail closed with empty results.
	if _, ok, err := dir.GetUser(ctx, "tenant-42", "u-owner"); err != nil || ok {
		t.Fatalf("expected invalid tenant ID to return ok=false, got ok=%v err=%v", ok, err)
	}

	// Inactive/suspended accounts are marked disabled with zero active groups.
	for _, uid := range []string{"u-suspended", "u-inactive"} {
		u, ok, err := dir.GetUser(ctx, "42", uid)
		if err != nil || !ok || u.Status != governance.DirectoryStatusDisabled || len(u.Groups) != 0 {
			t.Fatalf("expected %s disabled with empty groups, got u=%+v ok=%v err=%v", uid, u, ok, err)
		}
	}

	// Groups exclude inactive/suspended users and never expose demo "all-users".
	groups, err := dir.ListGroups(ctx, "42")
	if err != nil {
		t.Fatalf("ListGroups: %v", err)
	}
	counts := map[string]int{}
	for _, g := range groups {
		counts[g.ID] = g.Members
	}
	if counts[HostGroupTenantMembers] != 3 || counts[HostGroupTenantAdmins] != 1 || counts[HostGroupTenantBuilders] != 2 || counts[HostGroupTenantViewers] != 1 {
		t.Fatalf("unexpected active member group counts: %+v", counts)
	}
	if _, ok, err := dir.GetGroup(ctx, "42", "all-users"); err != nil || ok {
		t.Fatalf("demo group all-users must be rejected, got ok=%v err=%v", ok, err)
	}
}

func TestHostIdentityDirectoryRepositoryErrorsFailClosed(t *testing.T) {
	members := &stubHostTenantMemberRepo{getErr: errors.New("db down"), listErr: errors.New("db down")}
	users := &stubHostUserRepo{users: map[string]*types.User{}}
	dir, err := NewHostIdentityDirectory(members, users, "east")
	if err != nil {
		t.Fatal(err)
	}
	if _, _, err := dir.GetUser(context.Background(), "42", "u-1"); err == nil {
		t.Fatal("expected GetUser error on repo failure")
	}
	if _, err := dir.ListUsers(context.Background(), "42"); err == nil {
		t.Fatal("expected ListUsers error on repo failure")
	}
	if _, err := dir.ListGroups(context.Background(), "42"); err == nil {
		t.Fatal("expected ListGroups error on repo failure")
	}
}

func TestFormalPlatformConfigEnvDirectoryAndKeyRotationValidation(t *testing.T) {
	baseEnv := map[string]string{
		"COGNARA_FORMAL_ENABLED": "true",
		"COGNARA_STORE_DRIVER":   "sqlite",
		"COGNARA_STORE_PATH":     "/tmp/cognara-r15-dir.sqlite",
		"COGNARA_COGNITIVE_URL":  "http://127.0.0.1:18081",
		"COGNARA_SERVICE_TOKEN":  "svc-token",
		"COGNARA_SIGNING_KEY":    "0123456789abcdef0123456789abcdef",
	}
	cloneWith := func(extra map[string]string) func(string) string {
		m := make(map[string]string, len(baseEnv)+len(extra))
		for k, v := range baseEnv {
			m[k] = v
		}
		for k, v := range extra {
			m[k] = v
		}
		return func(k string) string { return m[k] }
	}

	// Reject short previous signing key.
	if _, err := parseFormalPlatformConfig(cloneWith(map[string]string{
		"COGNARA_PREVIOUS_SIGNING_KEYS": "0123456789abcdef,too-short",
	})); err == nil {
		t.Fatal("expected short previous signing key to fail validation")
	}
	// Reject empty segment in previous signing keys.
	if _, err := parseFormalPlatformConfig(cloneWith(map[string]string{
		"COGNARA_PREVIOUS_SIGNING_KEYS": "0123456789abcdef,",
	})); err == nil {
		t.Fatal("expected empty previous signing key segment to fail validation")
	}
	// Reject plain http identity directory without explicit allow-insecure flag.
	if _, err := parseFormalPlatformConfig(cloneWith(map[string]string{
		"COGNARA_IDENTITY_DIR_URL": "http://127.0.0.1:19999",
	})); err == nil {
		t.Fatal("expected http COGNARA_IDENTITY_DIR_URL without opt-in to fail validation")
	}
	// Reject invalid SSO login URL.
	if _, err := parseFormalPlatformConfig(cloneWith(map[string]string{
		"COGNARA_SSO_LOGIN_URL": "javascript:alert(1)",
	})); err == nil {
		t.Fatal("expected invalid COGNARA_SSO_LOGIN_URL to fail validation")
	}

	// Valid rotated keys + https identity dir + SSO URL succeed.
	cfg, err := parseFormalPlatformConfig(cloneWith(map[string]string{
		"COGNARA_PREVIOUS_SIGNING_KEYS": "prev-key-one-0123456789, prev-key-two-9876543210",
		"COGNARA_IDENTITY_DIR_URL":      "https://idp.internal.example/directory",
		"COGNARA_IDENTITY_DIR_TOKEN":    "dir-secret-token",
		"COGNARA_AUTH_PROVIDER_NAME":    "企业统一身份",
		"COGNARA_SSO_LOGIN_URL":         "https://sso.internal.example/login",
	}))
	if err != nil {
		t.Fatalf("expected valid config, got %v", err)
	}
	if len(cfg.PreviousSigningKeys) != 2 || string(cfg.PreviousSigningKeys[0]) != "prev-key-one-0123456789" {
		t.Fatalf("unexpected PreviousSigningKeys: %q", cfg.PreviousSigningKeys)
	}
	if cfg.IdentityDirURL != "https://idp.internal.example/directory" || cfg.AuthProviderName != "企业统一身份" {
		t.Fatalf("unexpected identity dir config: %+v", cfg)
	}
}

func TestRegisterFormalPlatformWithHostDirectoryLiveGrantsRoleChangeAndLogoutRevocation(t *testing.T) {
	gin.SetMode(gin.TestMode)
	members := &stubHostTenantMemberRepo{
		members: []*types.TenantMember{
			{UserID: "host-admin", TenantID: 42, Role: types.TenantRoleOwner, Status: types.TenantMemberStatusActive},
			{UserID: "host-alice", TenantID: 42, Role: types.TenantRoleViewer, Status: types.TenantMemberStatusActive},
			{UserID: "host-outsider", TenantID: 43, Role: types.TenantRoleOwner, Status: types.TenantMemberStatusActive},
		},
	}
	users := &stubHostUserRepo{
		users: map[string]*types.User{
			"host-admin":    {ID: "host-admin", Username: "管理员王敏", Email: "admin@example.com", TenantID: 42, IsActive: true},
			"host-alice":    {ID: "host-alice", Username: "业务员陈晓", Email: "alice@example.com", TenantID: 42, IsActive: true},
			"host-outsider": {ID: "host-outsider", Username: "异企用户", Email: "outsider@example.com", TenantID: 43, IsActive: true},
		},
	}

	probe, err := net.Listen("tcp", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	internalAddr := probe.Addr().String()
	_ = probe.Close()

	primaryKey := []byte("primary-signing-key-0123456789ab")
	prevKey := []byte("previous-signing-key-9876543210z")

	cleaner := &stubResourceCleaner{}
	c := dig.New()
	if err := c.Provide(func() interfaces.ResourceCleaner { return cleaner }); err != nil {
		t.Fatal(err)
	}
	if err := c.Provide(func() interfaces.TenantMemberRepository { return members }); err != nil {
		t.Fatal(err)
	}
	if err := c.Provide(func() interfaces.UserRepository { return users }); err != nil {
		t.Fatal(err)
	}
	storePath := filepath.Join(t.TempDir(), "formal-host-dir.sqlite")
	migrateSQLiteRevocationsForTest(t, storePath)
	cfg := FormalPlatformConfig{
		Enabled:                   true,
		StoreDriver:               "sqlite",
		StorePath:                 storePath,
		CognitiveURL:              "http://127.0.0.1:18081",
		ServiceToken:              "formal-dir-svc-token",
		SigningKey:                primaryKey,
		PreviousSigningKeys:       [][]byte{prevKey},
		DefaultScope:              "east",
		InternalListenAddr:        internalAddr,
		StartOutboxWorker:         false,
		allowHostIdentityForTests: true,
	}
	if err := RegisterFormalPlatform(c, cfg); err != nil {
		t.Fatalf("RegisterFormalPlatform: %v", err)
	}
	var sessions *host.ApplicationSessions
	if err := c.Invoke(func(s *host.ApplicationSessions) { sessions = s }); err != nil {
		t.Fatalf("dig invoke: %v", err)
	}
	t.Cleanup(func() { _ = cleaner.Cleanup(context.Background()) })

	router := gin.New()
	v1 := router.Group("/api/v1", func(ctx *gin.Context) {
		switch ctx.GetHeader("X-Test-User") {
		case "admin":
			reqCtx := types.WithPrincipal(ctx.Request.Context(), types.Principal{Type: types.PrincipalWebUser, ID: "host-admin"})
			reqCtx = context.WithValue(reqCtx, types.TenantIDContextKey, uint64(42))
			reqCtx = context.WithValue(reqCtx, types.TenantRoleContextKey, types.TenantRoleOwner)
			ctx.Request = ctx.Request.WithContext(reqCtx)
		case "alice":
			reqCtx := types.WithPrincipal(ctx.Request.Context(), types.Principal{Type: types.PrincipalWebUser, ID: "host-alice"})
			reqCtx = context.WithValue(reqCtx, types.TenantIDContextKey, uint64(42))
			reqCtx = context.WithValue(reqCtx, types.TenantRoleContextKey, types.TenantRoleViewer)
			ctx.Request = ctx.Request.WithContext(reqCtx)
		}
	})
	for _, method := range []string{http.MethodGet, http.MethodPost, http.MethodPut, http.MethodDelete} {
		v1.Handle(method, "/cognitive/*path", sessions.Serve)
	}

	call := func(user, method, path, body string) *httptest.ResponseRecorder {
		rec := httptest.NewRecorder()
		req := httptest.NewRequest(method, path, strings.NewReader(body))
		if user != "" {
			req.Header.Set("X-Test-User", user)
		}
		if body != "" {
			req.Header.Set("Content-Type", "application/json")
		}
		router.ServeHTTP(rec, req)
		return rec
	}

	// 1. /auth-mode reports shared_sso with WeKnora host directory source and demo disabled.
	authModeRec := call("admin", http.MethodGet, "/api/v1/cognitive/auth-mode", "")
	if authModeRec.Code != http.StatusOK {
		t.Fatalf("auth-mode status=%d body=%s", authModeRec.Code, authModeRec.Body.String())
	}
	var authMode map[string]any
	_ = json.Unmarshal(authModeRec.Body.Bytes(), &authMode)
	if authMode["auth_mode"] != "shared_sso" || authMode["demo_identities_enabled"] != false {
		t.Fatalf("unexpected auth-mode payload: %+v", authMode)
	}

	// 2. Governance directory lists real tenant-42 users and role groups (excluding tenant-43).
	usersRec := call("admin", http.MethodGet, "/api/v1/cognitive/governance/users", "")
	if usersRec.Code != http.StatusOK || !strings.Contains(usersRec.Body.String(), "host-alice") || strings.Contains(usersRec.Body.String(), "host-outsider") {
		t.Fatalf("unexpected governance users response: status=%d body=%s", usersRec.Code, usersRec.Body.String())
	}
	groupsRec := call("admin", http.MethodGet, "/api/v1/cognitive/governance/groups", "")
	if groupsRec.Code != http.StatusOK || !strings.Contains(groupsRec.Body.String(), HostGroupTenantBuilders) || strings.Contains(groupsRec.Body.String(), "all-users") {
		t.Fatalf("unexpected governance groups response: status=%d body=%s", groupsRec.Code, groupsRec.Body.String())
	}

	// 3. Rejects demo group "all-users" and cross-tenant user in grant creation.
	for _, bad := range []string{
		`{"subject_type":"GROUP","subject_id":"all-users","resource_type":"APPLICATION","resource_id":"channel-replenishment","action":"application.use","scope":"east"}`,
		`{"subject_type":"USER","subject_id":"host-outsider","resource_type":"APPLICATION","resource_id":"channel-replenishment","action":"application.use","scope":"east"}`,
	} {
		rec := call("admin", http.MethodPost, "/api/v1/cognitive/governance/grants", bad)
		if rec.Code != http.StatusBadRequest {
			t.Fatalf("expected 400 for invalid subject grant %s, got %d body=%s", bad, rec.Code, rec.Body.String())
		}
	}

	// 4. Grant to HostGroupTenantBuilders: viewer host-alice still gets 403 until promoted to contributor.
	grantRec := call("admin", http.MethodPost, "/api/v1/cognitive/governance/grants",
		`{"subject_type":"GROUP","subject_id":"tenant-builders","resource_type":"APPLICATION","resource_id":"channel-replenishment","action":"application.use","scope":"east"}`)
	if grantRec.Code != http.StatusOK {
		t.Fatalf("create group grant failed: status=%d body=%s", grantRec.Code, grantRec.Body.String())
	}
	if rec := call("alice", http.MethodPost, "/api/v1/cognitive/apps/channel-replenishment/sessions", `{"title":"Viewer Denied"}`); rec.Code != http.StatusForbidden {
		t.Fatalf("viewer alice should be denied before promotion, got %d body=%s", rec.Code, rec.Body.String())
	}

	// Promote alice to contributor in WeKnora repo -> immediate live group membership in tenant-builders -> 200!
	if err := members.UpdateRole(context.Background(), "host-alice", 42, types.TenantRoleContributor); err != nil {
		t.Fatal(err)
	}
	if rec := call("alice", http.MethodPost, "/api/v1/cognitive/apps/channel-replenishment/sessions", `{"title":"Promoted Builder"}`); rec.Code != http.StatusOK || !strings.Contains(rec.Body.String(), "session_") {
		t.Fatalf("promoted alice should create session, got %d body=%s", rec.Code, rec.Body.String())
	}

	// 5. Deactivate alice in WeKnora repo -> immediate fail-closed 401!
	if _, err := users.SetUserActive(context.Background(), "host-alice", "host-admin", false); err != nil {
		t.Fatal(err)
	}
	if rec := call("alice", http.MethodGet, "/api/v1/cognitive/me", ""); rec.Code != http.StatusUnauthorized {
		t.Fatalf("disabled alice must be rejected with 401, got %d body=%s", rec.Code, rec.Body.String())
	}

	// 6. PreviousSigningKeys verifies a delegation token signed by rotated previous key;
	// calling /api/v1/cognitive/logout revokes that subject's delegation tokens immediately.
	delegation := governance.Sign(governance.Principal{
		TenantID:      "42",
		UserID:        "host-admin",
		Role:          "admin",
		Scope:         "east",
		ApplicationID: "channel-replenishment",
		Audience:      "cognitive-business",
		Purpose:       "application_turn",
		IssuedAt:      time.Now().UTC().Add(-2 * time.Second).Unix(),
		Expires:       time.Now().UTC().Add(5 * time.Minute).Unix(),
	}, prevKey)
	introspectActive := func() bool {
		req, _ := http.NewRequest(http.MethodPost, "http://"+internalAddr+"/internal/v1/identity/introspect",
			strings.NewReader(`{"audience":"cognitive-business","purpose":"application_turn"}`))
		req.Header.Set("Authorization", "Bearer formal-dir-svc-token")
		req.Header.Set("X-Delegation-Token", delegation)
		req.Header.Set("Content-Type", "application/json")
		resp, err := http.DefaultClient.Do(req)
		if err != nil {
			t.Fatalf("introspect request failed: %v", err)
		}
		defer resp.Body.Close()
		if resp.StatusCode != http.StatusOK {
			t.Fatalf("introspect status=%d, want 200", resp.StatusCode)
		}
		var out map[string]any
		if err := json.NewDecoder(resp.Body).Decode(&out); err != nil {
			t.Fatalf("decode introspect: %v", err)
		}
		active, _ := out["active"].(bool)
		return active
	}
	if !introspectActive() {
		t.Fatal("previous-key delegation introspect before logout: got active=false, want true")
	}

	logoutRec := call("admin", http.MethodPost, "/api/v1/cognitive/logout", "")
	if logoutRec.Code != http.StatusOK || !strings.Contains(logoutRec.Body.String(), `"revoked":true`) {
		t.Fatalf("logout failed: status=%d body=%s", logoutRec.Code, logoutRec.Body.String())
	}
	if introspectActive() {
		t.Fatal("delegation introspect after logout must return active=false")
	}
}

func TestRegisterFormalPlatformWithExternalHTTPIdentityDirectory(t *testing.T) {
	gin.SetMode(gin.TestMode)
	extDir := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.Header.Get("Authorization") != "Bearer ext-dir-tok" {
			w.WriteHeader(http.StatusUnauthorized)
			return
		}
		tenant := r.Header.Get("X-Tenant-ID")
		switch r.URL.Path {
		case "/users/ext-admin":
			_ = json.NewEncoder(w).Encode(governance.DirectoryUser{
				ID: "ext-admin", TenantID: tenant, Name: "外部目录管理员", Role: "admin", Scope: "east",
				Groups: []string{"ext-ops"}, Status: governance.DirectoryStatusActive,
			})
		case "/users":
			_ = json.NewEncoder(w).Encode(map[string]any{"items": []governance.DirectoryUser{{
				ID: "ext-admin", TenantID: tenant, Name: "外部目录管理员", Role: "admin", Scope: "east",
				Groups: []string{"ext-ops"}, Status: governance.DirectoryStatusActive,
			}}})
		case "/groups/ext-ops":
			_ = json.NewEncoder(w).Encode(governance.DirectoryGroup{
				ID: "ext-ops", TenantID: tenant, Name: "外部运营组", Members: 1, Status: governance.DirectoryStatusActive,
			})
		case "/groups":
			_ = json.NewEncoder(w).Encode(map[string]any{"items": []governance.DirectoryGroup{{
				ID: "ext-ops", TenantID: tenant, Name: "外部运营组", Members: 1, Status: governance.DirectoryStatusActive,
			}}})
		default:
			w.WriteHeader(http.StatusNotFound)
		}
	}))
	defer extDir.Close()

	cleaner := &stubResourceCleaner{}
	c := dig.New()
	_ = c.Provide(func() interfaces.ResourceCleaner { return cleaner })
	// Provide empty host repos to prove COGNARA_IDENTITY_DIR_URL takes precedence over HostIdentityDirectory.
	_ = c.Provide(func() interfaces.TenantMemberRepository { return &stubHostTenantMemberRepo{} })
	_ = c.Provide(func() interfaces.UserRepository { return &stubHostUserRepo{users: map[string]*types.User{}} })

	storePath := filepath.Join(t.TempDir(), "formal-ext-dir.sqlite")
	migrateSQLiteRevocationsForTest(t, storePath)
	cfg := FormalPlatformConfig{
		Enabled:                      true,
		StoreDriver:                  "sqlite",
		StorePath:                    storePath,
		CognitiveURL:                 "http://127.0.0.1:18081",
		ServiceToken:                 "formal-ext-svc-token",
		SigningKey:                   []byte("0123456789abcdef0123456789abcdef"),
		DefaultScope:                 "east",
		IdentityDirURL:               extDir.URL,
		IdentityDirToken:             "ext-dir-tok",
		IdentityDirAllowInsecureHTTP: true,
		StartOutboxWorker:            false,
		allowHostIdentityForTests:    true,
	}
	if err := RegisterFormalPlatform(c, cfg); err != nil {
		t.Fatalf("RegisterFormalPlatform: %v", err)
	}
	var sessions *host.ApplicationSessions
	if err := c.Invoke(func(s *host.ApplicationSessions) { sessions = s }); err != nil {
		t.Fatalf("dig invoke: %v", err)
	}
	t.Cleanup(func() { _ = cleaner.Cleanup(context.Background()) })

	router := gin.New()
	v1 := router.Group("/api/v1", func(ctx *gin.Context) {
		reqCtx := types.WithPrincipal(ctx.Request.Context(), types.Principal{Type: types.PrincipalWebUser, ID: "ext-admin"})
		reqCtx = context.WithValue(reqCtx, types.TenantIDContextKey, uint64(42))
		reqCtx = context.WithValue(reqCtx, types.TenantRoleContextKey, types.TenantRoleAdmin)
		ctx.Request = ctx.Request.WithContext(reqCtx)
	})
	v1.GET("/cognitive/*path", sessions.Serve)

	rec := httptest.NewRecorder()
	router.ServeHTTP(rec, httptest.NewRequest(http.MethodGet, "/api/v1/cognitive/governance/groups", nil))
	if rec.Code != http.StatusOK || !strings.Contains(rec.Body.String(), "ext-ops") {
		t.Fatalf("expected external HTTP directory group ext-ops, got status=%d body=%s", rec.Code, rec.Body.String())
	}
}
