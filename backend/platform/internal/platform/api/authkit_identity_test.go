package api

import (
	"context"
	"encoding/json"
	"errors"
	"net/http"
	"net/http/httptest"
	"testing"

	app "github.com/Tencent/WeKnora/internal/platform/applications"
	"github.com/Tencent/WeKnora/internal/platform/authkit"
	"github.com/Tencent/WeKnora/internal/platform/governance"
)

type authKitAuthenticatorFake struct {
	user authkit.User
	err  error
}

func (f authKitAuthenticatorFake) Authenticate(*http.Request) (authkit.User, error) {
	return f.user, f.err
}

func TestAuthKitIdentityResolverMapsApplicationPrincipal(t *testing.T) {
	resolver := AuthKitIdentityResolver(authKitAuthenticatorFake{user: authkit.User{
		ID: "user-1", TenantID: "42", Name: "OIDC User", Role: "engineer",
		Scope: "east", Groups: []string{"builders"},
	}})
	principal, err := resolver(&http.Request{})
	if err != nil || principal.UserID != "user-1" || principal.TenantID != "42" ||
		principal.Role != "engineer" || principal.Audience != "cognitive-business" ||
		len(principal.Groups) != 1 {
		t.Fatalf("unexpected principal: %+v %v", principal, err)
	}
}

func TestAuthKitIdentityResolverFailsClosedAndDoesNotLeakProviderError(t *testing.T) {
	resolver := AuthKitIdentityResolver(authKitAuthenticatorFake{err: errors.New("upstream secret detail")})
	if _, err := resolver(&http.Request{}); err == nil || err.Error() != "AuthKit authentication failed" {
		t.Fatalf("unexpected resolver error: %v", err)
	}
}

func TestAuthKitRoutesArePublicAndAdvertiseSharedSSO(t *testing.T) {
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
	cfg := authkit.DefaultConfig()
	cfg.Enabled = true
	cfg.IssuerURL = issuer
	cfg.ClientID = "client"
	cfg.RedirectURL = "http://app.local/api/v1/authkit/oidc/callback"
	cfg.JWTKey = []byte("01234567890123456789012345678901")
	cfg.StateKey = []byte("abcdefghijklmnopqrstuvwxyz123456")
	cfg.CookieSecure = false
	cfg.AllowInsecureHTTP = true
	cfg.HTTPClient = idp.Client()
	store, err := authkit.NewFileStore("")
	if err != nil {
		t.Fatal(err)
	}
	kit, err := authkit.NewWithStore(context.Background(), cfg, store)
	if err != nil {
		t.Fatal(err)
	}
	server := &Server{
		AllowDemoIdentities: false, AuthKit: kit,
		ResolveBrowserIdentity: func(*http.Request) (governance.Principal, error) {
			return governance.Principal{}, errors.New("not authenticated")
		},
		AuthProviderName: kit.ProviderName(), AuthLoginURL: kit.LoginURL(),
		Store: &app.Store{},
	}

	configRequest := httptest.NewRequest(http.MethodGet, "/api/v1/authkit/config", nil)
	configResponse := httptest.NewRecorder()
	server.Handler().ServeHTTP(configResponse, configRequest)
	if configResponse.Code != http.StatusOK {
		t.Fatalf("public AuthKit config failed: %d %s", configResponse.Code, configResponse.Body.String())
	}

	authModeRequest := httptest.NewRequest(http.MethodGet, "/api/v1/cognitive/auth-mode", nil)
	authModeResponse := httptest.NewRecorder()
	server.Handler().ServeHTTP(authModeResponse, authModeRequest)
	if authModeResponse.Code != http.StatusOK {
		t.Fatalf("auth-mode failed: %d %s", authModeResponse.Code, authModeResponse.Body.String())
	}
	var mode map[string]any
	if err := json.Unmarshal(authModeResponse.Body.Bytes(), &mode); err != nil {
		t.Fatal(err)
	}
	if mode["auth_mode"] != "shared_sso" || mode["sso_login_url"] != "/api/v1/authkit/oidc/start" {
		t.Fatalf("unexpected auth-mode: %v", mode)
	}
}
