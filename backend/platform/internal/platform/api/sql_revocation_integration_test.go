package api_test

import (
	"bytes"
	"context"
	"crypto/rand"
	"crypto/rsa"
	"encoding/json"
	"io"
	"net/http"
	"net/http/httptest"
	"path/filepath"
	"testing"
	"time"

	"github.com/Tencent/WeKnora/internal/platform/api"
	app "github.com/Tencent/WeKnora/internal/platform/applications"
	"github.com/Tencent/WeKnora/internal/platform/connectors/cognitive"
	"github.com/Tencent/WeKnora/internal/platform/governance"
	"github.com/Tencent/WeKnora/internal/platform/testsupport"
	"github.com/golang-jwt/jwt/v5"
)

func runDualInstanceSQLRevocationScenario(t *testing.T, openStore func() *app.Store) {
	t.Helper()
	ctx := context.Background()

	rsaKey, err := rsa.GenerateKey(rand.Reader, 2048)
	if err != nil {
		t.Fatal(err)
	}
	ring := governance.NewStaticKeyRing(map[string]any{"sso-k1": &rsaKey.PublicKey})
	dir := governance.NewMemoryIdentityDirectory("企业共享目录")
	if err := dir.UpsertUser(governance.DirectoryUser{
		ID: "corp-alice", TenantID: "42", Name: "Alice", Role: "admin", Scope: "east",
		Groups: []string{"tenant-admins"}, Status: governance.DirectoryStatusActive,
	}); err != nil {
		t.Fatal(err)
	}

	now := time.Now().UTC().Truncate(time.Second)
	clock := func() time.Time { return now }
	prevSigningKey := []byte("r09-r20-prev-signing-key-32bytes")
	currSigningKey := []byte("r09-r20-curr-signing-key-32bytes")

	// Explicit one-time migration before any runtime instances boot; verify unmigrated fails closed first.
	bootstrapStore := openStore()
	bootDB, bootDialect := bootstrapStore.SQLDB()
	if bootDB == nil || bootDialect == "" {
		t.Fatalf("expected SQL-backed store, got dialect=%q", bootDialect)
	}
	if _, err := governance.NewSQLRevocationStore(ctx, bootDB, bootDialect); err == nil {
		_ = bootstrapStore.Close()
		t.Fatalf("expected fail-closed error before explicit revocation migration (%s)", bootDialect)
	}
	if err := governance.MigrateSQLRevocationSchema(ctx, bootDB, bootDialect); err != nil {
		_ = bootstrapStore.Close()
		t.Fatalf("MigrateSQLRevocationSchema(%s): %v", bootDialect, err)
	}
	if err := bootstrapStore.Close(); err != nil {
		t.Fatalf("close bootstrapStore: %v", err)
	}

	newInstance := func() (*app.Store, *governance.SQLRevocationStore, *httptest.Server) {
		store := openStore()
		db, dialect := store.SQLDB()
		if db == nil || dialect == "" {
			t.Fatalf("expected SQL-backed store, got dialect=%q", dialect)
		}
		revStore, err := governance.NewSQLRevocationStore(ctx, db, dialect)
		if err != nil {
			t.Fatalf("NewSQLRevocationStore(%s): %v", dialect, err)
		}
		revStore.SetNow(clock)

		resolver, err := governance.NewJWTIdentityResolver(governance.JWTConfig{
			Issuer:     "https://sso.corp.example",
			Audience:   "cognara-api",
			KeySet:     ring,
			RequireJTI: true,
			Revocation: revStore,
			Directory:  dir,
			Now:        clock,
		})
		if err != nil {
			t.Fatalf("NewJWTIdentityResolver: %v", err)
		}

		srv := &api.Server{
			AllowDemoIdentities:    false,
			ResolveBrowserIdentity: resolver,
			IdentityDirectory:      dir,
			RevocationChecker:      revStore,
			Store:                  store,
			Client:                 &cognitive.Client{BaseURL: "http://127.0.0.1:18081"},
			ServiceToken:           "dual-inst-svc-token",
			SigningKey:             currSigningKey,
			PreviousSigningKeys:    [][]byte{prevSigningKey},
			Now:                    clock,
		}
		ts := httptest.NewServer(srv.Handler())
		return store, revStore, ts
	}

	storeA, _, tsA := newInstance()
	defer tsA.Close()
	defer storeA.Close()

	storeB, _, tsB := newInstance()
	defer tsB.Close()
	defer storeB.Close()

	issueJWT := func(jti string, iat time.Time) string {
		return signTestJWT(t, "sso-k1", rsaKey, jwt.MapClaims{
			"iss":       "https://sso.corp.example",
			"aud":       "cognara-api",
			"sub":       "corp-alice",
			"tenant_id": "42",
			"role":      "admin",
			"scope":     "east",
			"jti":       jti,
			"iat":       iat.Unix(),
			"exp":       iat.Add(30 * time.Minute).Unix(),
		})
	}

	callJSON := func(base, method, path, bearer, delegation string, body any) (int, map[string]any) {
		t.Helper()
		var reader io.Reader
		if body != nil {
			raw, _ := json.Marshal(body)
			reader = bytes.NewReader(raw)
		}
		req, _ := http.NewRequest(method, base+path, reader)
		if bearer != "" {
			req.Header.Set("Authorization", "Bearer "+bearer)
		}
		if delegation != "" {
			req.Header.Set("X-Delegation-Token", delegation)
		}
		if body != nil {
			req.Header.Set("Content-Type", "application/json")
		}
		resp, err := http.DefaultClient.Do(req)
		if err != nil {
			t.Fatalf("%s %s%s failed: %v", method, base, path, err)
		}
		defer resp.Body.Close()
		raw, _ := io.ReadAll(resp.Body)
		var out map[string]any
		_ = json.Unmarshal(raw, &out)
		return resp.StatusCode, out
	}

	jwt1 := issueJWT("jti-dual-1", now.Add(-2*time.Second))
	delegation := governance.Sign(governance.Principal{
		TenantID: "42",
		UserID:   "corp-alice",
		Role:     "admin",
		Scope:    "east",
		Audience: "cognitive-business",
		Purpose:  "application_configuration",
	}, prevSigningKey)
	introspectBody := map[string]any{"audience": "cognitive-business", "purpose": "application_configuration"}
	authzBody := map[string]any{
		"action":   "asset.context.read",
		"resource": map[string]any{"type": "ASSET", "id": "chip-gap-metric"},
		"context":  map[string]any{"entrypoint": "APPLICATION_CONFIGURATION"},
	}

	// 1. Before logout, BOTH instances accept the browser JWT and rotated-key delegation.
	for name, base := range map[string]string{"A": tsA.URL, "B": tsB.URL} {
		if code, _ := callJSON(base, http.MethodGet, "/api/v1/cognitive/me", jwt1, "", nil); code != http.StatusOK {
			t.Fatalf("instance %s /me before logout: got %d, want 200", name, code)
		}
		if code, body := callJSON(base, http.MethodPost, "/internal/v1/identity/introspect", "dual-inst-svc-token", delegation, introspectBody); code != http.StatusOK || body["active"] != true {
			t.Fatalf("instance %s introspect before logout: code=%d body=%v", name, code, body)
		}
		if code, body := callJSON(base, http.MethodPost, "/internal/v1/authorization/check", "dual-inst-svc-token", delegation, authzBody); code != http.StatusOK || body["decision"] != "ALLOW" {
			t.Fatalf("instance %s authz before logout: code=%d body=%v", name, code, body)
		}
	}

	// 2. Logout on Instance A persists revocation to shared SQL.
	// Advance clock slightly past delegation's time.Now() iat so cutoff >= delegation iat.
	now = time.Now().UTC().Add(2 * time.Second)
	code, logoutBody := callJSON(tsA.URL, http.MethodPost, "/api/v1/cognitive/logout", jwt1, "", nil)
	if code != http.StatusOK || logoutBody["logged_out"] != true || logoutBody["revoked"] != true {
		t.Fatalf("instance A logout: code=%d body=%v", code, logoutBody)
	}

	// 3. Instance B IMMEDIATELY rejects jwt1 and the delegation token with zero in-memory sharing!
	if code, _ := callJSON(tsB.URL, http.MethodGet, "/api/v1/cognitive/me", jwt1, "", nil); code != http.StatusUnauthorized {
		t.Fatalf("instance B /me after A logout: got %d, want 401", code)
	}
	if code, body := callJSON(tsB.URL, http.MethodPost, "/internal/v1/identity/introspect", "dual-inst-svc-token", delegation, introspectBody); code != http.StatusOK || body["active"] != false {
		t.Fatalf("instance B introspect after A logout: code=%d body=%v", code, body)
	}
	if code, _ := callJSON(tsB.URL, http.MethodPost, "/internal/v1/authorization/check", "dual-inst-svc-token", delegation, authzBody); code != http.StatusUnauthorized {
		t.Fatalf("instance B authz after A logout: got %d, want 401", code)
	}

	// 4. Fresh JWT minted AFTER the logout cutoff succeeds on BOTH A and B.
	now = now.Add(3 * time.Second)
	jwt2 := issueJWT("jti-dual-2", now)
	for name, base := range map[string]string{"A": tsA.URL, "B": tsB.URL} {
		if code, _ := callJSON(base, http.MethodGet, "/api/v1/cognitive/me", jwt2, "", nil); code != http.StatusOK {
			t.Fatalf("instance %s /me with fresh post-logout jwt2: got %d, want 200", name, code)
		}
	}

	// 5. Full restart: boot brand-new Instance C against the same DB -> jwt1 & delegation STAY revoked!
	storeC, _, tsC := newInstance()
	defer tsC.Close()
	if code, _ := callJSON(tsC.URL, http.MethodGet, "/api/v1/cognitive/me", jwt1, "", nil); code != http.StatusUnauthorized {
		t.Fatalf("restarted instance C /me with revoked jwt1: got %d, want 401", code)
	}
	if code, body := callJSON(tsC.URL, http.MethodPost, "/internal/v1/identity/introspect", "dual-inst-svc-token", delegation, introspectBody); code != http.StatusOK || body["active"] != false {
		t.Fatalf("restarted instance C introspect with revoked delegation: code=%d body=%v", code, body)
	}

	// 6. Fail-closed on DB outage: closing C's SQL handle must never disclose an active principal.
	if err := storeC.Close(); err != nil {
		t.Fatalf("close storeC: %v", err)
	}
	if code, body := callJSON(tsC.URL, http.MethodPost, "/internal/v1/identity/introspect", "dual-inst-svc-token", delegation, introspectBody); (code != http.StatusServiceUnavailable && !(code == http.StatusOK && body["active"] == false)) || body["active"] == true {
		t.Fatalf("closed-DB introspect must fail closed: code=%d body=%v", code, body)
	}
	// /me rejects when RevocationChecker errors (fail-closed 401).
	if code, _ := callJSON(tsC.URL, http.MethodGet, "/api/v1/cognitive/me", jwt2, "", nil); code != http.StatusUnauthorized {
		t.Fatalf("closed-DB /me must fail closed (401): got %d", code)
	}
}

func TestDualInstanceSQLRevocationSQLiteAndFailClosedLogout(t *testing.T) {
	dbPath := filepath.Join(t.TempDir(), "dual-revocation.sqlite")
	runDualInstanceSQLRevocationScenario(t, func() *app.Store {
		st, err := app.OpenSQLite(dbPath)
		if err != nil {
			t.Fatalf("OpenSQLite: %v", err)
		}
		return st
	})

	// Explicitly verify POST /api/v1/cognitive/logout returns 503 when revocation persistence fails
	// (using a host-style browser resolver that authenticates before logout hits SQL revocation).
	st, err := app.OpenSQLite(filepath.Join(t.TempDir(), "logout-fail.sqlite"))
	if err != nil {
		t.Fatal(err)
	}
	db, dialect := st.SQLDB()
	if err := governance.MigrateSQLRevocationSchema(context.Background(), db, dialect); err != nil {
		t.Fatal(err)
	}
	revStore, err := governance.NewSQLRevocationStore(context.Background(), db, dialect)
	if err != nil {
		t.Fatal(err)
	}
	srv := &api.Server{
		AllowDemoIdentities: false,
		ResolveBrowserIdentity: func(r *http.Request) (governance.Principal, error) {
			return governance.Principal{TenantID: "42", UserID: "host-admin", Role: "admin", Scope: "east"}, nil
		},
		RevocationChecker: revStore,
		Store:             st,
		Client:            &cognitive.Client{BaseURL: "http://127.0.0.1:18081"},
	}
	// Close the SQL handle so persistent revocation write fails.
	if err := st.Close(); err != nil {
		t.Fatal(err)
	}
	rec := httptest.NewRecorder()
	req := httptest.NewRequest(http.MethodPost, "/api/v1/cognitive/logout", nil)
	srv.Handler().ServeHTTP(rec, req)
	if rec.Code != http.StatusServiceUnavailable {
		t.Fatalf("logout with broken SQL revocation store must fail closed with 503, got %d body=%s", rec.Code, rec.Body.String())
	}
}

func TestDualInstanceSQLRevocationMySQL(t *testing.T) {
	dsn := testsupport.MySQLDSN(t)
	runDualInstanceSQLRevocationScenario(t, func() *app.Store {
		st, err := app.OpenMySQL(dsn)
		if err != nil {
			t.Fatalf("OpenMySQL: %v", err)
		}
		return st
	})
}
