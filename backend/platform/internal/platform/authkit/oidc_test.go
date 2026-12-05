package authkit

import (
	"context"
	"crypto/rand"
	"crypto/rsa"
	"encoding/base64"
	"math/big"
	"net/http"
	"net/http/httptest"
	"net/url"
	"path/filepath"
	"strings"
	"testing"
	"time"

	"github.com/golang-jwt/jwt/v5"
)

type testOIDCProvider struct {
	key            *rsa.PrivateKey
	rotatedKey     *rsa.PrivateKey
	invalidKey     *rsa.PrivateKey
	includeRotated bool
	expectedNonce  string
	challenge      string
}

func (p *testOIDCProvider) handler(issuer *string) http.Handler {
	mux := http.NewServeMux()
	mux.HandleFunc("/.well-known/openid-configuration", func(w http.ResponseWriter, _ *http.Request) {
		writeJSON(w, http.StatusOK, map[string]any{
			"issuer": *issuer, "authorization_endpoint": *issuer + "/authorize",
			"token_endpoint": *issuer + "/token", "jwks_uri": *issuer + "/jwks",
			"response_types_supported":              []string{"code"},
			"subject_types_supported":               []string{"public"},
			"id_token_signing_alg_values_supported": []string{"RS256"},
			"scopes_supported":                      []string{"openid", "profile", "email"},
		})
	})
	mux.HandleFunc("/jwks", func(w http.ResponseWriter, _ *http.Request) {
		keys := []any{map[string]any{
			"kty": "RSA", "kid": "test-key", "use": "sig", "alg": "RS256",
			"n": base64.RawURLEncoding.EncodeToString(p.key.N.Bytes()),
			"e": base64.RawURLEncoding.EncodeToString(big.NewInt(int64(p.key.E)).Bytes()),
		}}
		if p.includeRotated {
			keys = append(keys, map[string]any{
				"kty": "RSA", "kid": "rotated-key", "use": "sig", "alg": "RS256",
				"n": base64.RawURLEncoding.EncodeToString(p.rotatedKey.N.Bytes()),
				"e": base64.RawURLEncoding.EncodeToString(big.NewInt(int64(p.rotatedKey.E)).Bytes()),
			})
		}
		writeJSON(w, http.StatusOK, map[string]any{"keys": keys})
	})
	mux.HandleFunc("/token", func(w http.ResponseWriter, r *http.Request) {
		if err := r.ParseForm(); err != nil {
			http.Error(w, "bad form", http.StatusBadRequest)
			return
		}
		challenge := pkceChallenge(r.Form.Get("code_verifier"))
		if !secureEqual(challenge, p.challenge) {
			http.Error(w, "bad pkce", http.StatusBadRequest)
			return
		}
		code := r.Form.Get("code")
		now := time.Now().UTC()
		claims := jwt.MapClaims{
			"iss": *issuer, "aud": "client", "sub": "subject-1",
			"iat": now.Unix(), "exp": now.Add(5 * time.Minute).Unix(),
			"nonce": p.expectedNonce, "email": "user@example.test",
			"name": "Example User", "tenant_id": "42", "role": "engineer",
			"groups": []string{"builders"},
		}
		signingKey := p.key
		keyID := "test-key"
		switch code {
		case "bad-aud":
			claims["aud"] = "other-client"
		case "bad-iss":
			claims["iss"] = "https://attacker.example"
		case "bad-signature":
			signingKey = p.invalidKey
		case "expired":
			claims["exp"] = now.Add(-time.Minute).Unix()
		case "rotated":
			signingKey = p.rotatedKey
			keyID = "rotated-key"
		}
		token := jwt.NewWithClaims(jwt.SigningMethodRS256, claims)
		token.Header["kid"] = keyID
		signed, err := token.SignedString(signingKey)
		if err != nil {
			http.Error(w, err.Error(), http.StatusInternalServerError)
			return
		}
		writeJSON(w, http.StatusOK, map[string]any{
			"access_token": "idp-access-token", "token_type": "Bearer",
			"id_token": signed,
		})
	})
	return mux
}

func TestOIDCLoginRefreshLogoutAndReplayProtection(t *testing.T) {
	privateKey, err := rsa.GenerateKey(rand.Reader, 2048)
	if err != nil {
		t.Fatal(err)
	}
	rotatedKey, err := rsa.GenerateKey(rand.Reader, 2048)
	if err != nil {
		t.Fatal(err)
	}
	invalidKey, err := rsa.GenerateKey(rand.Reader, 2048)
	if err != nil {
		t.Fatal(err)
	}
	var issuer string
	provider := &testOIDCProvider{key: privateKey, rotatedKey: rotatedKey, invalidKey: invalidKey}
	idp := httptest.NewServer(provider.handler(&issuer))
	defer idp.Close()
	issuer = idp.URL

	cfg := DefaultConfig()
	cfg.Enabled = true
	cfg.IssuerURL = issuer
	cfg.ClientID = "client"
	cfg.ClientSecret = "secret"
	cfg.RedirectURL = "http://app.local/api/v1/authkit/oidc/callback"
	cfg.StorePath = filepath.Join(t.TempDir(), "authkit.json")
	cfg.JWTKey = []byte(strings.Repeat("j", 32))
	cfg.StateKey = []byte(strings.Repeat("s", 32))
	cfg.CookieSecure = false
	cfg.AllowInsecureHTTP = true
	cfg.HTTPClient = idp.Client()
	kit, err := New(context.Background(), cfg)
	if err != nil {
		t.Fatal(err)
	}
	configResponse := httptest.NewRecorder()
	kit.Handler().ServeHTTP(configResponse,
		httptest.NewRequest(http.MethodGet, "http://app.local/api/v1/authkit/config", nil))
	if configResponse.Code != http.StatusOK ||
		!strings.Contains(configResponse.Body.String(), `"login_url":"/api/v1/authkit/oidc/start"`) {
		t.Fatalf("config route failed: %d %s", configResponse.Code, configResponse.Body.String())
	}

	start := func(t *testing.T, returnTo string) (*httptest.ResponseRecorder, string, []*http.Cookie) {
		t.Helper()
		request := httptest.NewRequest(http.MethodGet,
			"http://app.local/api/v1/authkit/oidc/start?return_to="+url.QueryEscape(returnTo), nil)
		response := httptest.NewRecorder()
		kit.Handler().ServeHTTP(response, request)
		if response.Code != http.StatusFound {
			t.Fatalf("start status=%d body=%s", response.Code, response.Body.String())
		}
		location, err := url.Parse(response.Header().Get("Location"))
		if err != nil {
			t.Fatal(err)
		}
		state := location.Query().Get("state")
		provider.expectedNonce = location.Query().Get("nonce")
		provider.challenge = location.Query().Get("code_challenge")
		return response, state, response.Result().Cookies()
	}
	callback := func(t *testing.T, code, state string, cookies []*http.Cookie) *httptest.ResponseRecorder {
		t.Helper()
		request := httptest.NewRequest(http.MethodGet,
			"http://app.local/api/v1/authkit/oidc/callback?code="+url.QueryEscape(code)+"&state="+url.QueryEscape(state), nil)
		for _, cookie := range cookies {
			request.AddCookie(cookie)
		}
		response := httptest.NewRecorder()
		kit.Handler().ServeHTTP(response, request)
		return response
	}
	findCookie := func(cookies []*http.Cookie, name string) *http.Cookie {
		for _, cookie := range cookies {
			if cookie.Name == name {
				return cookie
			}
		}
		return nil
	}
	sessionResponse := func(access *http.Cookie) *httptest.ResponseRecorder {
		request := httptest.NewRequest(http.MethodGet, "http://app.local/api/v1/authkit/session", nil)
		if access != nil {
			request.AddCookie(access)
		}
		response := httptest.NewRecorder()
		kit.Handler().ServeHTTP(response, request)
		return response
	}

	_, state, startCookies := start(t, "/apps/orders")
	nonceCookie := findCookie(startCookies, nonceCookieName)
	pkceCookie := findCookie(startCookies, pkceCookieName)
	if nonceCookie == nil || pkceCookie == nil || !nonceCookie.HttpOnly || !pkceCookie.HttpOnly {
		t.Fatal("state or PKCE cookies are missing or not HttpOnly")
	}
	login := callback(t, "good", state, startCookies)
	if login.Code != http.StatusSeeOther || login.Header().Get("Location") != "/apps/orders" {
		t.Fatalf("callback status=%d location=%s body=%s", login.Code, login.Header().Get("Location"), login.Body.String())
	}
	access := findCookie(login.Result().Cookies(), accessCookieName)
	refresh := findCookie(login.Result().Cookies(), refreshCookieName)
	if access == nil || refresh == nil || !access.HttpOnly || !refresh.HttpOnly {
		t.Fatal("login cookies are missing or not HttpOnly")
	}
	session := sessionResponse(access)
	if session.Code != http.StatusOK || !strings.Contains(session.Body.String(), `"role":"engineer"`) {
		t.Fatalf("session failed: %d %s", session.Code, session.Body.String())
	}

	replay := callback(t, "good", state, startCookies)
	if replay.Code != http.StatusSeeOther || !strings.Contains(replay.Header().Get("Location"), "auth_error=") {
		t.Fatal("callback replay was accepted")
	}

	_, badState, badCookies := start(t, "/apps")
	for _, cookie := range badCookies {
		if cookie.Name == nonceCookieName {
			cookie.Value = "wrong-nonce"
		}
	}
	if rejected := callback(t, "good", badState, badCookies); !strings.Contains(rejected.Header().Get("Location"), "auth_error=") {
		t.Fatal("wrong nonce was accepted")
	}

	for _, code := range []string{"bad-aud", "bad-iss", "bad-signature", "expired"} {
		_, badTokenState, badTokenCookies := start(t, "/apps")
		if rejected := callback(t, code, badTokenState, badTokenCookies); !strings.Contains(rejected.Header().Get("Location"), "auth_error=") {
			t.Fatalf("invalid ID token %q was accepted", code)
		}
	}

	provider.includeRotated = true
	_, rotatedState, rotatedCookies := start(t, "/apps")
	rotatedLogin := callback(t, "rotated", rotatedState, rotatedCookies)
	if rotatedLogin.Code != http.StatusSeeOther || rotatedLogin.Header().Get("Location") != "/apps" {
		t.Fatalf("rotated JWKS key was not accepted: %d %s", rotatedLogin.Code, rotatedLogin.Header().Get("Location"))
	}

	refreshRequest := httptest.NewRequest(http.MethodPost, "http://app.local/api/v1/authkit/refresh", strings.NewReader("{}"))
	refreshRequest.AddCookie(refresh)
	refreshResponse := httptest.NewRecorder()
	kit.Handler().ServeHTTP(refreshResponse, refreshRequest)
	if refreshResponse.Code != http.StatusOK {
		t.Fatalf("refresh failed: %d %s", refreshResponse.Code, refreshResponse.Body.String())
	}
	newAccess := findCookie(refreshResponse.Result().Cookies(), accessCookieName)
	newRefresh := findCookie(refreshResponse.Result().Cookies(), refreshCookieName)
	if newAccess == nil || newRefresh == nil || newRefresh.Value == refresh.Value {
		t.Fatal("refresh cookies were not rotated")
	}

	oldRefreshRequest := httptest.NewRequest(http.MethodPost, "http://app.local/api/v1/authkit/refresh", strings.NewReader("{}"))
	oldRefreshRequest.AddCookie(refresh)
	oldRefreshResponse := httptest.NewRecorder()
	kit.Handler().ServeHTTP(oldRefreshResponse, oldRefreshRequest)
	if oldRefreshResponse.Code != http.StatusUnauthorized {
		t.Fatal("old refresh token was reusable")
	}

	logoutRequest := httptest.NewRequest(http.MethodPost, "http://app.local/api/v1/authkit/logout", strings.NewReader("{}"))
	logoutRequest.AddCookie(newAccess)
	logoutRequest.AddCookie(newRefresh)
	logoutResponse := httptest.NewRecorder()
	kit.Handler().ServeHTTP(logoutResponse, logoutRequest)
	if logoutResponse.Code != http.StatusOK {
		t.Fatalf("logout failed: %d %s", logoutResponse.Code, logoutResponse.Body.String())
	}
	if after := sessionResponse(newAccess); after.Code != http.StatusUnauthorized {
		t.Fatalf("access cookie survived logout: %d %s", after.Code, after.Body.String())
	}
}

func TestWrongAudienceAndSignatureAccessTokensAreRejected(t *testing.T) {
	kit := testKit(t)
	user, err := kit.store.FindOrProvision(context.Background(), Identity{
		Issuer: kit.cfg.IssuerURL, Subject: "subject", Name: "User",
		TenantID: "42", Role: "user", Scope: "east",
	})
	if err != nil {
		t.Fatal(err)
	}
	access, _, _, err := kit.issueAccess(user)
	if err != nil {
		t.Fatal(err)
	}
	claims, _ := kit.parseAccessClaims(access, true)
	claims.Audience = jwt.ClaimStrings{"attacker"}
	badAudience, _ := jwt.NewWithClaims(jwt.SigningMethodHS256, claims).SignedString(kit.cfg.JWTKey)
	if _, _, err := kit.verifyAccess(context.Background(), badAudience); err == nil {
		t.Fatal("wrong audience accepted")
	}
	parts := strings.Split(access, ".")
	parts[2] = strings.Repeat("x", len(parts[2]))
	if _, _, err := kit.verifyAccess(context.Background(), strings.Join(parts, ".")); err == nil {
		t.Fatal("tampered signature accepted")
	}
}

func TestStartupFailsClosedWhenIdentityProviderIsUnavailable(t *testing.T) {
	unavailable := httptest.NewServer(http.NotFoundHandler())
	issuer := unavailable.URL
	unavailable.Close()

	cfg := DefaultConfig()
	cfg.Enabled = true
	cfg.IssuerURL = issuer
	cfg.ClientID = "client"
	cfg.RedirectURL = "http://app.local/api/v1/authkit/oidc/callback"
	cfg.StorePath = filepath.Join(t.TempDir(), "authkit.json")
	cfg.JWTKey = []byte(strings.Repeat("j", 32))
	cfg.StateKey = []byte(strings.Repeat("s", 32))
	cfg.CookieSecure = false
	cfg.AllowInsecureHTTP = true
	if _, err := New(context.Background(), cfg); err == nil {
		t.Fatal("AuthKit started without a reachable OIDC provider")
	}
}
