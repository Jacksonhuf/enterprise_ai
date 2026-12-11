package api

import (
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"path/filepath"
	"strings"
	"testing"
)

func TestNewStandaloneRuntimeRequiresFormalEnabled(t *testing.T) {
	_, err := NewStandaloneRuntime(FormalPlatformConfig{Enabled: false})
	if err == nil || !strings.Contains(err.Error(), "COGNARA_FORMAL_ENABLED=true") {
		t.Fatalf("expected formal-enabled error, got %v", err)
	}
}

func TestNewStandaloneRuntimeRefusesHostIdentityFallback(t *testing.T) {
	_, err := NewStandaloneRuntime(FormalPlatformConfig{
		Enabled:                   true,
		allowHostIdentityForTests: true,
		StoreDriver:               "sqlite",
		StorePath:                 filepath.Join(t.TempDir(), "refuse-host.sqlite"),
		CognitiveURL:              "http://127.0.0.1:18081",
		ServiceToken:              "standalone-token",
		SigningKey:                []byte("0123456789abcdef0123456789abcdef"),
	})
	if err == nil || !strings.Contains(err.Error(), "host identity fallback") {
		t.Fatalf("expected host-identity refusal, got %v", err)
	}
}

func TestNewStandaloneRuntimeRequiresAuthKit(t *testing.T) {
	t.Setenv("COGNARA_AUTHKIT_ENABLED", "false")
	storePath := filepath.Join(t.TempDir(), "standalone-authkit.sqlite")
	cfg := FormalPlatformConfig{
		Enabled:           true,
		StoreDriver:       "sqlite",
		StorePath:         storePath,
		CognitiveURL:      "http://127.0.0.1:18083",
		ServiceToken:      "standalone-authkit-required",
		SigningKey:        []byte("0123456789abcdef0123456789abcdef"),
		StartOutboxWorker: false,
	}
	_, err := NewStandaloneRuntime(cfg)
	if err == nil || !strings.Contains(err.Error(), "COGNARA_AUTHKIT_ENABLED=true") {
		t.Fatalf("expected AuthKit requirement, got %v", err)
	}
}

func TestNewStandaloneRuntimeServesAuthKitWithoutWeKnoraHost(t *testing.T) {
	var issuer string
	idp := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path != "/.well-known/openid-configuration" {
			http.NotFound(w, r)
			return
		}
		_ = json.NewEncoder(w).Encode(map[string]any{
			"issuer": issuer, "authorization_endpoint": issuer + "/authorize",
			"token_endpoint": issuer + "/token", "jwks_uri": issuer + "/jwks",
			"response_types_supported":              []string{"code"},
			"subject_types_supported":               []string{"public"},
			"id_token_signing_alg_values_supported": []string{"RS256"},
		})
	}))
	issuer = idp.URL
	defer idp.Close()

	storePath := filepath.Join(t.TempDir(), "standalone-ok.sqlite")
	migrateSQLiteRevocationsForTest(t, storePath)
	authStore := filepath.Join(t.TempDir(), "authkit-state.json")

	t.Setenv("COGNARA_AUTHKIT_ENABLED", "true")
	t.Setenv("COGNARA_AUTHKIT_ISSUER_URL", issuer)
	t.Setenv("COGNARA_AUTHKIT_CLIENT_ID", "cognara")
	t.Setenv("COGNARA_AUTHKIT_REDIRECT_URL", "http://127.0.0.1:8080/api/v1/authkit/oidc/callback")
	t.Setenv("COGNARA_AUTHKIT_JWT_KEY", "01234567890123456789012345678901")
	t.Setenv("COGNARA_AUTHKIT_STATE_KEY", "abcdefghijklmnopqrstuvwxyz123456")
	t.Setenv("COGNARA_AUTHKIT_STORE_PATH", authStore)
	t.Setenv("COGNARA_AUTHKIT_ALLOW_INSECURE_HTTP", "true")
	t.Setenv("COGNARA_AUTHKIT_COOKIE_SECURE", "false")
	t.Setenv("COGNARA_AUTHKIT_PROVIDER_NAME", "Cognara Standalone")

	cfg := FormalPlatformConfig{
		Enabled:           true,
		StoreDriver:       "sqlite",
		StorePath:         storePath,
		CognitiveURL:      "http://127.0.0.1:18084",
		ServiceToken:      "standalone-ok-token",
		SigningKey:        []byte("0123456789abcdef0123456789abcdef"),
		StartOutboxWorker: false,
	}
	runtime, err := NewStandaloneRuntime(cfg)
	if err != nil {
		t.Fatalf("NewStandaloneRuntime: %v", err)
	}
	defer func() {
		if err := runtime.Cleanup(); err != nil {
			t.Fatalf("cleanup: %v", err)
		}
	}()

	authMode := httptest.NewRecorder()
	runtime.Handler.ServeHTTP(authMode, httptest.NewRequest(http.MethodGet, "/api/v1/cognitive/auth-mode", nil))
	if authMode.Code != http.StatusOK {
		t.Fatalf("auth-mode: %d %s", authMode.Code, authMode.Body.String())
	}
	var mode map[string]any
	if err := json.Unmarshal(authMode.Body.Bytes(), &mode); err != nil {
		t.Fatal(err)
	}
	if mode["auth_mode"] != "shared_sso" || mode["demo_identities_enabled"] != false {
		t.Fatalf("unexpected auth-mode payload: %v", mode)
	}

	config := httptest.NewRecorder()
	runtime.Handler.ServeHTTP(config, httptest.NewRequest(http.MethodGet, "/api/v1/authkit/config", nil))
	if config.Code != http.StatusOK {
		t.Fatalf("authkit config: %d %s", config.Code, config.Body.String())
	}
}

func TestStandaloneListenAddrDefaultAndOverride(t *testing.T) {
	t.Setenv("COGNARA_LISTEN_ADDR", "")
	if got := StandaloneListenAddr(); got != "127.0.0.1:8080" {
		t.Fatalf("default listen = %q", got)
	}
	t.Setenv("COGNARA_LISTEN_ADDR", "0.0.0.0:18080")
	if got := StandaloneListenAddr(); got != "0.0.0.0:18080" {
		t.Fatalf("override listen = %q", got)
	}
}

func TestStandaloneRuntimeOwnsSessionRoutesWithoutHostDiversion(t *testing.T) {
	runtime := newStandaloneTestRuntime(t)
	defer func() {
		if err := runtime.Cleanup(); err != nil {
			t.Fatalf("cleanup: %v", err)
		}
	}()

	// Unauthenticated callers must hit F/G auth (401), not a missing host route (404).
	for _, path := range []string{
		"/api/v1/sessions",
		"/api/v1/sessions/session_0123456789abcdef01234567",
		"/api/v1/messages/session_0123456789abcdef01234567/load",
		"/api/v1/agent-chat/session_0123456789abcdef01234567",
		"/api/v1/sessions/continue-stream/session_0123456789abcdef01234567",
		"/api/v1/cognitive/apps",
	} {
		method := http.MethodGet
		if strings.Contains(path, "agent-chat") {
			method = http.MethodPost
		}
		rec := httptest.NewRecorder()
		req := httptest.NewRequest(method, path, strings.NewReader("{}"))
		if method == http.MethodPost {
			req.Header.Set("Content-Type", "application/json")
		}
		runtime.Handler.ServeHTTP(rec, req)
		if rec.Code == http.StatusNotFound {
			t.Fatalf("%s %s returned 404; session route missing on standalone Handler", method, path)
		}
		if rec.Code != http.StatusUnauthorized && rec.Code != http.StatusBadRequest {
			// Auth-required paths should fail closed before business work.
			body := rec.Body.String()
			if !strings.Contains(body, "AUTHENTICATION_REQUIRED") &&
				!strings.Contains(body, "请先登录") &&
				rec.Code != http.StatusMethodNotAllowed {
				t.Fatalf("%s %s: status=%d body=%s", method, path, rec.Code, body)
			}
		}
	}
}

func newStandaloneTestRuntime(t *testing.T) *StandaloneRuntime {
	t.Helper()
	var issuer string
	idp := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path != "/.well-known/openid-configuration" {
			http.NotFound(w, r)
			return
		}
		_ = json.NewEncoder(w).Encode(map[string]any{
			"issuer": issuer, "authorization_endpoint": issuer + "/authorize",
			"token_endpoint": issuer + "/token", "jwks_uri": issuer + "/jwks",
			"response_types_supported":              []string{"code"},
			"subject_types_supported":               []string{"public"},
			"id_token_signing_alg_values_supported": []string{"RS256"},
		})
	}))
	issuer = idp.URL
	t.Cleanup(idp.Close)

	storePath := filepath.Join(t.TempDir(), "standalone-sessions.sqlite")
	migrateSQLiteRevocationsForTest(t, storePath)
	authStore := filepath.Join(t.TempDir(), "authkit-state.json")

	t.Setenv("COGNARA_AUTHKIT_ENABLED", "true")
	t.Setenv("COGNARA_AUTHKIT_ISSUER_URL", issuer)
	t.Setenv("COGNARA_AUTHKIT_CLIENT_ID", "cognara")
	t.Setenv("COGNARA_AUTHKIT_REDIRECT_URL", "http://127.0.0.1:8080/api/v1/authkit/oidc/callback")
	t.Setenv("COGNARA_AUTHKIT_JWT_KEY", "01234567890123456789012345678901")
	t.Setenv("COGNARA_AUTHKIT_STATE_KEY", "abcdefghijklmnopqrstuvwxyz123456")
	t.Setenv("COGNARA_AUTHKIT_STORE_PATH", authStore)
	t.Setenv("COGNARA_AUTHKIT_ALLOW_INSECURE_HTTP", "true")
	t.Setenv("COGNARA_AUTHKIT_COOKIE_SECURE", "false")
	t.Setenv("COGNARA_AUTHKIT_PROVIDER_NAME", "Cognara Standalone")

	cfg := FormalPlatformConfig{
		Enabled:           true,
		StoreDriver:       "sqlite",
		StorePath:         storePath,
		CognitiveURL:      "http://127.0.0.1:18085",
		ServiceToken:      "standalone-session-token",
		SigningKey:        []byte("0123456789abcdef0123456789abcdef"),
		StartOutboxWorker: false,
	}
	runtime, err := NewStandaloneRuntime(cfg)
	if err != nil {
		t.Fatalf("NewStandaloneRuntime: %v", err)
	}
	return runtime
}
