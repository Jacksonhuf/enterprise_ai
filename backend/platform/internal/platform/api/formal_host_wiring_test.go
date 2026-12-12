//go:build weknora_host_bridge

package api

import (
	"context"
	"encoding/json"
	"net"
	"net/http"
	"net/http/httptest"
	"path/filepath"
	"strings"
	"testing"

	"github.com/gin-gonic/gin"
	"go.uber.org/dig"

	"github.com/Tencent/WeKnora/internal/platform/adapters/host"
	app "github.com/Tencent/WeKnora/internal/platform/applications"
	"github.com/Tencent/WeKnora/internal/platform/governance"
	"github.com/Tencent/WeKnora/internal/types"
	"github.com/Tencent/WeKnora/internal/types/interfaces"
)

func migrateSQLiteRevocationsForTest(t *testing.T, storePath string) {
	t.Helper()
	st, err := app.OpenSQLite(storePath)
	if err != nil {
		t.Fatalf("open sqlite store for revocation migration: %v", err)
	}
	defer func() { _ = st.Close() }()
	db, dialect := st.SQLDB()
	if err := governance.MigrateSQLRevocationSchema(context.Background(), db, dialect); err != nil {
		t.Fatalf("MigrateSQLRevocationSchema(%s): %v", storePath, err)
	}
}

type stubResourceCleaner struct {
	names []string
	fns   []types.CleanupFunc
}

func (s *stubResourceCleaner) Register(cleanup types.CleanupFunc) {
	s.names = append(s.names, "")
	s.fns = append(s.fns, cleanup)
}

func (s *stubResourceCleaner) RegisterWithName(name string, cleanup types.CleanupFunc) {
	s.names = append(s.names, name)
	s.fns = append(s.fns, cleanup)
}

func (s *stubResourceCleaner) Promote(string) {}

func (s *stubResourceCleaner) Cleanup(context.Context) []error {
	var errs []error
	for i := len(s.fns) - 1; i >= 0; i-- {
		if err := s.fns[i](); err != nil {
			errs = append(errs, err)
		}
	}
	return errs
}

func (s *stubResourceCleaner) Reset() {
	s.names = nil
	s.fns = nil
}

func TestHostBrowserIdentityResolverFailClosedAndRoleMapping(t *testing.T) {
	resolver := HostBrowserIdentityResolver("north")

	// Missing principal and tenant must fail closed.
	if _, err := resolver(httptest.NewRequest(http.MethodGet, "/api/v1/cognitive/me", nil)); err == nil {
		t.Fatal("missing host principal should be rejected")
	}

	// Non-web principals (API key, IM, embed) must never map to browser identities.
	for _, pType := range []string{types.PrincipalAPITenant, types.PrincipalIMUser, types.PrincipalEmbedVisitor} {
		req := httptest.NewRequest(http.MethodGet, "/api/v1/cognitive/me", nil)
		ctx := types.WithPrincipal(req.Context(), types.Principal{Type: pType, ID: "caller-1"})
		ctx = context.WithValue(ctx, types.TenantIDContextKey, uint64(42))
		if _, err := resolver(req.WithContext(ctx)); err == nil {
			t.Fatalf("principal type %q should be rejected", pType)
		}
	}

	// Missing or zero tenant ID must fail closed even for web_user.
	{
		req := httptest.NewRequest(http.MethodGet, "/api/v1/cognitive/me", nil)
		ctx := types.WithPrincipal(req.Context(), types.Principal{Type: types.PrincipalWebUser, ID: "u-1"})
		if _, err := resolver(req.WithContext(ctx)); err == nil {
			t.Fatal("missing tenant id should be rejected")
		}
	}

	// Role mapping matrix.
	cases := []struct {
		name      string
		role      types.TenantRole
		sysAdmin  bool
		wantRole  string
		wantScope string
	}{
		{"system_admin_overrides_viewer", types.TenantRoleViewer, true, "admin", "north"},
		{"tenant_owner", types.TenantRoleOwner, false, "admin", "north"},
		{"tenant_admin", types.TenantRoleAdmin, false, "admin", "north"},
		{"tenant_contributor", types.TenantRoleContributor, false, "engineer", "north"},
		{"tenant_viewer", types.TenantRoleViewer, false, "user", "north"},
		{"absent_role_defaults_least_privilege", "", false, "user", "north"},
	}
	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			req := httptest.NewRequest(http.MethodGet, "/api/v1/cognitive/me", nil)
			ctx := types.WithPrincipal(req.Context(), types.Principal{Type: types.PrincipalWebUser, ID: "u-99"})
			ctx = context.WithValue(ctx, types.TenantIDContextKey, uint64(77))
			if tc.role != "" {
				ctx = context.WithValue(ctx, types.TenantRoleContextKey, tc.role)
			}
			if tc.sysAdmin {
				ctx = context.WithValue(ctx, types.SystemAdminContextKey, true)
			}
			p, err := resolver(req.WithContext(ctx))
			if err != nil {
				t.Fatalf("unexpected error: %v", err)
			}
			if p.TenantID != "77" || p.UserID != "u-99" || p.Role != tc.wantRole || p.Scope != tc.wantScope {
				t.Fatalf("got %+v; want tenant=77 user=u-99 role=%s scope=%s", p, tc.wantRole, tc.wantScope)
			}
		})
	}
}

func TestRefuseWeKnoraHostFormalMixing(t *testing.T) {
	t.Setenv("COGNARA_FORMAL_ENABLED", "")
	if err := RefuseWeKnoraHostFormalMixing(); err != nil {
		t.Fatalf("disabled formal must be allowed on WeKnora host: %v", err)
	}
	t.Setenv("COGNARA_FORMAL_ENABLED", "true")
	t.Setenv("COGNARA_STORE_DRIVER", "sqlite")
	t.Setenv("COGNARA_STORE_PATH", filepath.Join(t.TempDir(), "x.sqlite"))
	t.Setenv("COGNARA_COGNITIVE_URL", "http://127.0.0.1:18081")
	t.Setenv("COGNARA_SERVICE_TOKEN", "formal-svc-token")
	t.Setenv("COGNARA_SIGNING_KEY", "0123456789abcdef0123456789abcdef")
	err := RefuseWeKnoraHostFormalMixing()
	if err == nil || !strings.Contains(err.Error(), "cognara-server") {
		t.Fatalf("enabled formal must refuse WeKnora host mixing: %v", err)
	}
}

func TestBuildStandaloneFormalServerRequiresAuthKit(t *testing.T) {
	storePath := filepath.Join(t.TempDir(), "standalone.sqlite")
	migrateSQLiteRevocationsForTest(t, storePath)
	cfg := FormalPlatformConfig{
		Enabled:           true,
		StoreDriver:       "sqlite",
		StorePath:         storePath,
		CognitiveURL:      "http://127.0.0.1:18081",
		ServiceToken:      "formal-svc-token",
		SigningKey:        []byte("0123456789abcdef0123456789abcdef"),
		DefaultScope:      "east",
		ListenAddr:        "127.0.0.1:0",
		StartOutboxWorker: false,
	}
	t.Setenv("COGNARA_AUTHKIT_ENABLED", "false")
	if _, _, err := BuildStandaloneFormalServer(cfg); err == nil || !strings.Contains(err.Error(), "AuthKit") {
		t.Fatalf("standalone server must require AuthKit: %v", err)
	}
}

func TestParseFormalPlatformConfigValidation(t *testing.T) {
	fromMap := func(m map[string]string) func(string) string {
		return func(k string) string { return m[k] }
	}

	if cfg, err := parseFormalPlatformConfig(fromMap(nil)); err != nil || cfg.Enabled {
		t.Fatalf("unset env: cfg=%+v err=%v", cfg, err)
	}
	if cfg, err := parseFormalPlatformConfig(fromMap(map[string]string{"COGNARA_FORMAL_ENABLED": "false"})); err != nil || cfg.Enabled {
		t.Fatalf("disabled env: cfg=%+v err=%v", cfg, err)
	}
	if _, err := parseFormalPlatformConfig(fromMap(map[string]string{"COGNARA_FORMAL_ENABLED": "maybe"})); err == nil {
		t.Fatal("invalid boolean should fail")
	}

	baseValid := map[string]string{
		"COGNARA_FORMAL_ENABLED": "true",
		"COGNARA_STORE_DRIVER":   "sqlite",
		"COGNARA_STORE_PATH":     filepath.Join(t.TempDir(), "fg.sqlite"),
		"COGNARA_COGNITIVE_URL":  "http://127.0.0.1:8081",
		"COGNARA_SERVICE_TOKEN":  "svc-token-secret",
		"COGNARA_SIGNING_KEY":    "0123456789abcdef0123456789abcdef",
	}
	if cfg, err := parseFormalPlatformConfig(fromMap(baseValid)); err != nil || !cfg.Enabled || cfg.DefaultScope != "east" || !cfg.StartOutboxWorker {
		t.Fatalf("valid sqlite config failed: cfg=%+v err=%v", cfg, err)
	}

	for _, bad := range []struct {
		name  string
		patch map[string]string
	}{
		{"missing_store_path", map[string]string{"COGNARA_STORE_PATH": ""}},
		{"bad_driver", map[string]string{"COGNARA_STORE_DRIVER": "redis"}},
		{"missing_mysql_dsn", map[string]string{"COGNARA_STORE_DRIVER": "mysql", "COGNARA_MYSQL_DSN": ""}},
		{"missing_pg_dsn", map[string]string{"COGNARA_STORE_DRIVER": "postgres", "COGNARA_POSTGRES_DSN": ""}},
		{"bad_cognitive_url", map[string]string{"COGNARA_COGNITIVE_URL": "ftp://example.com"}},
		{"missing_service_token", map[string]string{"COGNARA_SERVICE_TOKEN": ""}},
		{"short_signing_key", map[string]string{"COGNARA_SIGNING_KEY": "too-short"}},
		{"bad_outbox_flag", map[string]string{"COGNARA_OUTBOX_DELIVERY": "sometimes"}},
	} {
		t.Run(bad.name, func(t *testing.T) {
			env := make(map[string]string, len(baseValid))
			for k, v := range baseValid {
				env[k] = v
			}
			for k, v := range bad.patch {
				env[k] = v
			}
			if _, err := parseFormalPlatformConfig(fromMap(env)); err == nil {
				t.Fatalf("%s: expected validation error", bad.name)
			}
		})
	}
}

func TestRegisterFormalPlatformDisabledLeavesOptionalNil(t *testing.T) {
	c := dig.New()
	if err := RegisterFormalPlatform(c, FormalPlatformConfig{Enabled: false}); err != nil {
		t.Fatalf("disabled registration failed: %v", err)
	}
	type in struct {
		dig.In
		Sessions *host.ApplicationSessions `optional:"true"`
	}
	if err := c.Invoke(func(p in) {
		if p.Sessions != nil {
			t.Fatal("expected nil *host.ApplicationSessions when disabled")
		}
	}); err != nil {
		t.Fatalf("invoke failed: %v", err)
	}
}

func TestRegisterFormalPlatformFullLifecycleAndRoutes(t *testing.T) {
	gin.SetMode(gin.TestMode)
	cleaner := &stubResourceCleaner{}
	c := dig.New()
	if err := c.Provide(func() interfaces.ResourceCleaner { return cleaner }); err != nil {
		t.Fatal(err)
	}
	storePath := filepath.Join(t.TempDir(), "formal-host.sqlite")
	// Under R10 explicit group/user authorization, ungranted host principals do not
	// implicitly inherit the demo "all-users" group; persist an explicit USER grant
	// for host-admin before booting the formal runtime.
	seedStore, err := app.OpenSQLite(storePath)
	if err != nil {
		t.Fatalf("open seed store: %v", err)
	}
	if err := seedStore.Update(func(st *app.State) error {
		st.Grants = append(st.Grants, app.Grant{
			ID:           "grant-host-admin-app",
			TenantID:     "42",
			SubjectType:  "USER",
			SubjectID:    "host-admin",
			ResourceType: "APPLICATION",
			ResourceID:   "channel-replenishment",
			Action:       "application.use",
			Scope:        "east",
			Active:       true,
		})
		return nil
	}); err != nil {
		_ = seedStore.Close()
		t.Fatalf("seed host-admin grant: %v", err)
	}
	if err := seedStore.Close(); err != nil {
		t.Fatalf("close seed store: %v", err)
	}
	migrateSQLiteRevocationsForTest(t, storePath)

	cfg := FormalPlatformConfig{
		Enabled:                   true,
		StoreDriver:               "sqlite",
		StorePath:                 storePath,
		CognitiveURL:              "http://127.0.0.1:18081",
		ServiceToken:              "formal-svc-token",
		SigningKey:                []byte("0123456789abcdef0123456789abcdef"),
		DefaultScope:              "east",
		InternalListenAddr:        "127.0.0.1:0",
		StartOutboxWorker:         true,
		allowHostIdentityForTests: true,
	}
	if err := RegisterFormalPlatform(c, cfg); err != nil {
		t.Fatalf("RegisterFormalPlatform failed: %v", err)
	}

	var sessions *host.ApplicationSessions
	if err := c.Invoke(func(s *host.ApplicationSessions) {
		sessions = s
	}); err != nil {
		t.Fatalf("dig invoke *host.ApplicationSessions failed: %v", err)
	}
	if sessions == nil || sessions.Handler == nil {
		t.Fatal("expected non-nil formal ApplicationSessions")
	}
	if len(cleaner.names) != 1 || cleaner.names[0] != "cognara-formal-platform" {
		t.Fatalf("expected ResourceCleaner registration, got %v", cleaner.names)
	}
	t.Cleanup(func() {
		if errs := cleaner.Cleanup(context.Background()); len(errs) > 0 {
			t.Errorf("cleanup returned errors: %v", errs)
		}
	})

	nativeHits := 0
	router := gin.New()
	v1 := router.Group("/api/v1", func(c *gin.Context) {
		switch c.GetHeader("X-Test-User") {
		case "admin":
			ctx := types.WithPrincipal(c.Request.Context(), types.Principal{Type: types.PrincipalWebUser, ID: "host-admin"})
			ctx = context.WithValue(ctx, types.TenantIDContextKey, uint64(42))
			ctx = context.WithValue(ctx, types.TenantRoleContextKey, types.TenantRoleAdmin)
			c.Request = c.Request.WithContext(ctx)
		case "viewer":
			ctx := types.WithPrincipal(c.Request.Context(), types.Principal{Type: types.PrincipalWebUser, ID: "host-viewer"})
			ctx = context.WithValue(ctx, types.TenantIDContextKey, uint64(42))
			ctx = context.WithValue(ctx, types.TenantRoleContextKey, types.TenantRoleViewer)
			c.Request = c.Request.WithContext(ctx)
		case "demo-only":
			// Deliberately no verified host principal even if Authorization carries demo token.
		}
	})
	native := func(c *gin.Context) {
		nativeHits++
		c.Status(http.StatusTeapot)
	}
	for _, method := range []string{http.MethodGet, http.MethodPost, http.MethodPut, http.MethodDelete} {
		v1.Handle(method, "/cognitive/*path", sessions.Serve)
	}
	v1.GET("/sessions/:id", sessions.Dispatch("id"), native)

	// 1. /api/v1/cognitive/me maps verified WeKnora admin role -> F/G admin.
	{
		rec := httptest.NewRecorder()
		req := httptest.NewRequest(http.MethodGet, "/api/v1/cognitive/me", nil)
		req.Header.Set("X-Test-User", "admin")
		router.ServeHTTP(rec, req)
		if rec.Code != http.StatusOK {
			t.Fatalf("GET /api/v1/cognitive/me admin: status=%d body=%s", rec.Code, rec.Body.String())
		}
		var me map[string]any
		if err := json.Unmarshal(rec.Body.Bytes(), &me); err != nil {
			t.Fatal(err)
		}
		if me["actor_user_id"] != "host-admin" || me["tenant_id"] != "42" || me["role"] != "admin" || me["scope"] != "east" {
			t.Fatalf("unexpected /me payload: %+v", me)
		}
	}

	// 2. Demo token without verified host principal is rejected with 401.
	{
		rec := httptest.NewRecorder()
		req := httptest.NewRequest(http.MethodGet, "/api/v1/cognitive/me", nil)
		req.Header.Set("X-Test-User", "demo-only")
		req.Header.Set("Authorization", "Bearer demo-admin")
		router.ServeHTTP(rec, req)
		if rec.Code != http.StatusUnauthorized {
			t.Fatalf("demo token without host principal: status=%d; want 401", rec.Code)
		}
	}

	// 3. Viewer cannot access admin governance routes (403), proving F/G RBAC stays enforced.
	{
		rec := httptest.NewRecorder()
		req := httptest.NewRequest(http.MethodGet, "/api/v1/cognitive/governance/audit", nil)
		req.Header.Set("X-Test-User", "viewer")
		router.ServeHTTP(rec, req)
		if rec.Code != http.StatusForbidden {
			t.Fatalf("viewer governance audit: status=%d; want 403", rec.Code)
		}
	}

	// 4. Unknown cognitive session ID returns 404 from F/G and NEVER falls back to native handler.
	{
		rec := httptest.NewRecorder()
		req := httptest.NewRequest(http.MethodGet, "/api/v1/sessions/session_deadbeef0123456789abcdef", nil)
		req.Header.Set("X-Test-User", "admin")
		router.ServeHTTP(rec, req)
		if rec.Code != http.StatusNotFound {
			t.Fatalf("unknown cognitive session: status=%d body=%s; want 404", rec.Code, rec.Body.String())
		}
		if nativeHits != 0 {
			t.Fatalf("native handler hit %d times for cognitive session; want 0", nativeHits)
		}
	}

	// 5. Native UUID still routes to native handler.
	{
		rec := httptest.NewRecorder()
		req := httptest.NewRequest(http.MethodGet, "/api/v1/sessions/11111111-2222-3333-4444-555555555555", nil)
		req.Header.Set("X-Test-User", "admin")
		router.ServeHTTP(rec, req)
		if rec.Code != http.StatusTeapot || nativeHits != 1 {
			t.Fatalf("native session: status=%d nativeHits=%d; want 418 and 1", rec.Code, nativeHits)
		}
	}

	// 6. Ungrouped/ungranted viewer is denied (403) while explicitly granted admin creates a session (200).
	{
		rec := httptest.NewRecorder()
		req := httptest.NewRequest(http.MethodPost, "/api/v1/cognitive/apps/channel-replenishment/sessions", strings.NewReader(`{"title":"Denied Session"}`))
		req.Header.Set("X-Test-User", "viewer")
		req.Header.Set("Content-Type", "application/json")
		router.ServeHTTP(rec, req)
		if rec.Code != http.StatusForbidden {
			t.Fatalf("ungranted viewer POST /api/v1/cognitive/apps/.../sessions: status=%d body=%s; want 403", rec.Code, rec.Body.String())
		}
	}
	{
		rec := httptest.NewRecorder()
		req := httptest.NewRequest(http.MethodPost, "/api/v1/cognitive/apps/channel-replenishment/sessions", strings.NewReader(`{"title":"Wired Session"}`))
		req.Header.Set("X-Test-User", "admin")
		req.Header.Set("Content-Type", "application/json")
		router.ServeHTTP(rec, req)
		if rec.Code != http.StatusOK || !strings.Contains(rec.Body.String(), "session_") {
			t.Fatalf("POST /api/v1/cognitive/apps/.../sessions: status=%d body=%s", rec.Code, rec.Body.String())
		}
	}
}

func TestFormalPlatformInternalCallbackListenerAuthAndShutdown(t *testing.T) {
	probe, err := net.Listen("tcp", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	addr := probe.Addr().String()
	_ = probe.Close()

	storePath := filepath.Join(t.TempDir(), "internal-cb.sqlite")
	migrateSQLiteRevocationsForTest(t, storePath)
	cfg := FormalPlatformConfig{
		Enabled:                   true,
		StoreDriver:               "sqlite",
		StorePath:                 storePath,
		CognitiveURL:              "http://127.0.0.1:18082",
		ServiceToken:              "internal-cb-token",
		SigningKey:                []byte("0123456789abcdef0123456789abcdef"),
		InternalListenAddr:        addr,
		StartOutboxWorker:         false,
		allowHostIdentityForTests: true,
	}
	sessions, cleanup, err := buildFormalPlatformRuntime(cfg)
	if err != nil {
		t.Fatalf("buildFormalPlatformRuntime failed: %v", err)
	}
	if sessions == nil || cleanup == nil {
		t.Fatal("expected non-nil sessions and cleanup")
	}

	base := "http://" + addr
	// Without service token -> 401.
	resp, err := http.Get(base + "/internal/v1/outbox-metrics")
	if err != nil {
		t.Fatalf("GET without token failed: %v", err)
	}
	_ = resp.Body.Close()
	if resp.StatusCode != http.StatusUnauthorized {
		t.Fatalf("unauthenticated internal callback status=%d; want 401", resp.StatusCode)
	}

	// With valid service bearer token -> 200.
	req, err := http.NewRequest(http.MethodGet, base+"/internal/v1/outbox-metrics", nil)
	if err != nil {
		t.Fatal(err)
	}
	req.Header.Set("Authorization", "Bearer internal-cb-token")
	resp, err = http.DefaultClient.Do(req)
	if err != nil {
		t.Fatalf("GET with token failed: %v", err)
	}
	_ = resp.Body.Close()
	if resp.StatusCode != http.StatusOK {
		t.Fatalf("authenticated internal callback status=%d; want 200", resp.StatusCode)
	}

	// Cleanup cleanly closes the listener and store.
	if err := cleanup(); err != nil {
		t.Fatalf("cleanup failed: %v", err)
	}
	if resp, err := http.Get(base + "/internal/v1/outbox-metrics"); err == nil {
		_ = resp.Body.Close()
		t.Fatal("expected internal listener to be closed after cleanup")
	}
}

func TestFormalPlatformFailsClosedWithoutExplicitRevocationMigration(t *testing.T) {
	storePath := filepath.Join(t.TempDir(), "unmigrated-formal.sqlite")
	cfg := FormalPlatformConfig{
		Enabled:                   true,
		StoreDriver:               "sqlite",
		StorePath:                 storePath,
		CognitiveURL:              "http://127.0.0.1:18082",
		ServiceToken:              "formal-unmigrated-token",
		SigningKey:                []byte("0123456789abcdef0123456789abcdef"),
		StartOutboxWorker:         false,
		allowHostIdentityForTests: true,
	}
	if _, _, err := buildFormalPlatformRuntime(cfg); err == nil {
		t.Fatal("expected formal platform startup to fail closed when cognara_fg_revocations is unmigrated")
	} else if !strings.Contains(err.Error(), "cognara-migrate-revocations") {
		t.Fatalf("expected error mentioning cognara-migrate-revocations, got %v", err)
	}

	// Verify startup did NOT implicitly execute DDL to create cognara_fg_revocations.
	st, err := app.OpenSQLite(storePath)
	if err != nil {
		t.Fatalf("open sqlite store to inspect tables: %v", err)
	}
	db, _ := st.SQLDB()
	var tableCount int
	if err := db.QueryRow(`SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name='cognara_fg_revocations'`).Scan(&tableCount); err != nil {
		_ = st.Close()
		t.Fatalf("inspect sqlite_master: %v", err)
	}
	_ = st.Close()
	if tableCount != 0 {
		t.Fatalf("formal runtime startup must not auto-create cognara_fg_revocations; tableCount=%d", tableCount)
	}

	// After explicit migration, formal runtime startup succeeds cleanly.
	migrateSQLiteRevocationsForTest(t, storePath)
	sessions, cleanup, err := buildFormalPlatformRuntime(cfg)
	if err != nil {
		t.Fatalf("buildFormalPlatformRuntime after explicit migration failed: %v", err)
	}
	if sessions == nil || cleanup == nil {
		t.Fatal("expected non-nil sessions and cleanup after explicit migration")
	}
	if err := cleanup(); err != nil {
		t.Fatalf("cleanup failed: %v", err)
	}
}

func TestFormalPlatformRequiresStandaloneAuthKit(t *testing.T) {
	t.Setenv("COGNARA_AUTHKIT_ENABLED", "false")
	cfg := FormalPlatformConfig{
		Enabled:           true,
		StoreDriver:       "sqlite",
		StorePath:         filepath.Join(t.TempDir(), "authkit-required.sqlite"),
		CognitiveURL:      "http://127.0.0.1:18082",
		ServiceToken:      "formal-authkit-required-token",
		SigningKey:        []byte("0123456789abcdef0123456789abcdef"),
		StartOutboxWorker: false,
	}
	if _, _, err := buildFormalPlatformRuntime(cfg); err == nil {
		t.Fatal("expected formal runtime to fail closed without standalone AuthKit")
	} else if !strings.Contains(err.Error(), "COGNARA_AUTHKIT_ENABLED=true") {
		t.Fatalf("expected actionable standalone AuthKit error, got %v", err)
	}
}
