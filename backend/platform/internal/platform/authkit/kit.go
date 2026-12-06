package authkit

import (
	"context"
	"crypto/subtle"
	"encoding/json"
	"errors"
	"io"
	"net/http"
	"net/url"
	"strings"
	"time"

	"github.com/coreos/go-oidc/v3/oidc"
	"golang.org/x/oauth2"
)

const (
	backchannelLogoutEvent = "http://schemas.openid.net/event/backchannel-logout"
	logoutTokenMaxAge      = 5 * time.Minute
)

type Kit struct {
	cfg        Config
	store      Store
	provider   *oidc.Provider
	verifier   *oidc.IDTokenVerifier
	oauth      oauth2.Config
	now        func() time.Time
	httpClient *http.Client
}

func New(ctx context.Context, cfg Config) (*Kit, error) {
	if !cfg.Enabled {
		return nil, nil
	}
	if err := cfg.Validate(); err != nil {
		return nil, err
	}
	if strings.TrimSpace(cfg.StorePath) == "" {
		return nil, errors.New("authkit file store path is required")
	}
	store, err := NewFileStore(cfg.StorePath)
	if err != nil {
		return nil, err
	}
	return NewWithStore(ctx, cfg, store)
}

func NewWithStore(ctx context.Context, cfg Config, store Store) (*Kit, error) {
	if !cfg.Enabled {
		return nil, nil
	}
	if err := cfg.Validate(); err != nil {
		return nil, err
	}
	if store == nil {
		return nil, errors.New("authkit store is required")
	}
	httpClient := cfg.HTTPClient
	if httpClient == nil {
		httpClient = &http.Client{Timeout: 15 * time.Second}
	}
	discoveryContext := context.WithValue(ctx, oauth2.HTTPClient, httpClient)
	provider, err := oidc.NewProvider(discoveryContext, cfg.IssuerURL)
	if err != nil {
		return nil, err
	}
	return &Kit{
		cfg: cfg, store: store, provider: provider,
		verifier: provider.Verifier(&oidc.Config{ClientID: cfg.ClientID}),
		oauth: oauth2.Config{
			ClientID: cfg.ClientID, ClientSecret: cfg.ClientSecret,
			Endpoint: provider.Endpoint(), RedirectURL: cfg.RedirectURL,
			Scopes: append([]string(nil), cfg.Scopes...),
		},
		now: time.Now, httpClient: httpClient,
	}, nil
}

func (k *Kit) ProviderName() string {
	return k.cfg.ProviderName
}

func (k *Kit) LoginURL() string {
	return "/api/v1/authkit/oidc/start"
}

func (k *Kit) DirectoryUser(ctx context.Context, id string) (User, error) {
	return k.store.DirectoryUser(ctx, id)
}

func (k *Kit) DirectoryUsers(ctx context.Context) ([]User, error) {
	return k.store.ListUsers(ctx)
}

func (k *Kit) Handler() http.Handler {
	mux := http.NewServeMux()
	mux.HandleFunc("GET /api/v1/authkit/config", k.config)
	mux.HandleFunc("GET /api/v1/authkit/oidc/start", k.start)
	mux.HandleFunc("GET /api/v1/authkit/oidc/callback", k.callback)
	mux.HandleFunc("POST /api/v1/authkit/oidc/backchannel-logout", k.backchannelLogout)
	mux.HandleFunc("GET /api/v1/authkit/session", k.session)
	mux.HandleFunc("POST /api/v1/authkit/refresh", k.refresh)
	mux.HandleFunc("POST /api/v1/authkit/logout", k.logout)
	return mux
}

func (k *Kit) backchannelLogout(w http.ResponseWriter, r *http.Request) {
	r.Body = http.MaxBytesReader(w, r.Body, 16<<10)
	if err := r.ParseForm(); err != nil {
		writeError(w, http.StatusBadRequest, "INVALID_LOGOUT_TOKEN", "退出通知格式无效")
		return
	}
	raw := strings.TrimSpace(r.Form.Get("logout_token"))
	if raw == "" {
		writeError(w, http.StatusBadRequest, "INVALID_LOGOUT_TOKEN", "缺少 logout_token")
		return
	}
	logoutToken, err := k.verifier.Verify(r.Context(), raw)
	if err != nil {
		writeError(w, http.StatusBadRequest, "INVALID_LOGOUT_TOKEN", "退出令牌校验失败")
		return
	}
	var claims oidcClaims
	if err := logoutToken.Claims(&claims); err != nil || logoutToken.Subject == "" ||
		!hasBackchannelLogoutEvent(claims) {
		writeError(w, http.StatusBadRequest, "INVALID_LOGOUT_TOKEN", "退出令牌声明不完整")
		return
	}
	if _, present := claims["nonce"]; present {
		writeError(w, http.StatusBadRequest, "INVALID_LOGOUT_TOKEN", "退出令牌不得包含 nonce")
		return
	}
	now := k.now().UTC()
	if logoutToken.IssuedAt.IsZero() || logoutToken.IssuedAt.Before(now.Add(-logoutTokenMaxAge)) ||
		logoutToken.IssuedAt.After(now.Add(5*time.Second)) {
		writeError(w, http.StatusBadRequest, "INVALID_LOGOUT_TOKEN", "退出令牌签发时间无效")
		return
	}
	user, err := k.store.Find(r.Context(), Identity{
		Issuer: k.cfg.IssuerURL, Subject: logoutToken.Subject,
	})
	if errors.Is(err, ErrIdentityNotFound) || errors.Is(err, ErrIdentityDisabled) {
		w.Header().Set("Cache-Control", "no-store")
		w.WriteHeader(http.StatusOK)
		return
	}
	if err != nil {
		writeError(w, http.StatusServiceUnavailable, "IDENTITY_PROVIDER_UNAVAILABLE", "退出状态暂不可用")
		return
	}
	replayUntil := now.Add(logoutTokenMaxAge)
	if !logoutToken.Expiry.IsZero() && logoutToken.Expiry.Before(replayUntil) {
		replayUntil = logoutToken.Expiry.UTC()
	}
	if _, err := k.store.RevokeUserSessionsForLogout(
		r.Context(), user.ID, hashToken(raw), replayUntil, now,
	); err != nil {
		writeError(w, http.StatusServiceUnavailable, "IDENTITY_PROVIDER_UNAVAILABLE", "退出状态暂不可用")
		return
	}
	w.Header().Set("Cache-Control", "no-store")
	w.WriteHeader(http.StatusOK)
}

func (k *Kit) config(w http.ResponseWriter, _ *http.Request) {
	writeJSON(w, http.StatusOK, map[string]any{
		"enabled": true, "provider_name": k.ProviderName(),
		"login_url": k.LoginURL(), "callback_url": k.cfg.RedirectURL,
		"backchannel_logout_url": "/api/v1/authkit/oidc/backchannel-logout",
	})
}

func (k *Kit) start(w http.ResponseWriter, r *http.Request) {
	nonce, err := randomToken(24)
	if err != nil {
		k.redirectError(w, r, "IDENTITY_PROVIDER_UNAVAILABLE")
		return
	}
	verifier, err := randomToken(32)
	if err != nil {
		k.redirectError(w, r, "IDENTITY_PROVIDER_UNAVAILABLE")
		return
	}
	returnTo := sanitizeReturnTo(r.URL.Query().Get("return_to"), k.cfg.PostLoginURL)
	payload := statePayload{
		Nonce: nonce, RedirectURI: k.cfg.RedirectURL, ReturnTo: returnTo,
		IssuedAt: k.now().UTC().Unix(),
	}
	state, err := signState(k.cfg.StateKey, payload, k.now().UTC())
	if err != nil {
		k.redirectError(w, r, "IDENTITY_PROVIDER_UNAVAILABLE")
		return
	}
	if err := k.store.SaveLoginState(r.Context(), LoginStateRecord{
		Hash: hashToken(state), Nonce: nonce, Verifier: verifier,
		ExpiresAt: k.now().UTC().Add(k.cfg.StateTTL),
	}); err != nil {
		k.redirectError(w, r, "IDENTITY_PROVIDER_UNAVAILABLE")
		return
	}
	k.setTransientCookies(w, nonce, verifier)
	w.Header().Set("Cache-Control", "no-store")
	http.Redirect(w, r, k.oauth.AuthCodeURL(
		state, oidc.Nonce(nonce), oauth2.S256ChallengeOption(verifier),
	), http.StatusFound)
}

func (k *Kit) callback(w http.ResponseWriter, r *http.Request) {
	if authError := strings.TrimSpace(r.URL.Query().Get("error")); authError != "" {
		k.redirectError(w, r, "IDENTITY_NOT_ALLOWED")
		return
	}
	state := strings.TrimSpace(r.URL.Query().Get("state"))
	code := strings.TrimSpace(r.URL.Query().Get("code"))
	payload, err := verifyState(k.cfg.StateKey, state, k.now().UTC(), k.cfg.StateTTL)
	if err != nil || code == "" || payload.RedirectURI != k.cfg.RedirectURL {
		k.redirectError(w, r, "AUTHENTICATION_REQUIRED")
		return
	}
	nonce := cookieValue(r, nonceCookieName)
	verifier := cookieValue(r, pkceCookieName)
	if !secureEqual(nonce, payload.Nonce) || verifier == "" {
		k.redirectError(w, r, "AUTHENTICATION_REQUIRED")
		return
	}
	loginState, err := k.store.ConsumeLoginState(r.Context(), hashToken(state), k.now().UTC())
	if err != nil || !secureEqual(loginState.Nonce, nonce) || !secureEqual(loginState.Verifier, verifier) {
		k.redirectError(w, r, "AUTHENTICATION_REQUIRED")
		return
	}
	exchangeContext, cancel := context.WithTimeout(
		context.WithValue(r.Context(), oauth2.HTTPClient, k.httpClient), 15*time.Second,
	)
	defer cancel()
	token, err := k.oauth.Exchange(exchangeContext, code, oauth2.VerifierOption(verifier))
	if err != nil {
		k.redirectError(w, r, "IDENTITY_PROVIDER_UNAVAILABLE")
		return
	}
	rawIDToken, _ := token.Extra("id_token").(string)
	if rawIDToken == "" {
		k.redirectError(w, r, "AUTHENTICATION_REQUIRED")
		return
	}
	idToken, err := k.verifier.Verify(exchangeContext, rawIDToken)
	if err != nil || !secureEqual(idToken.Nonce, nonce) {
		k.redirectError(w, r, "AUTHENTICATION_REQUIRED")
		return
	}
	var claims oidcClaims
	if err := idToken.Claims(&claims); err != nil {
		k.redirectError(w, r, "AUTHENTICATION_REQUIRED")
		return
	}
	identity, err := mapIdentity(k.cfg, k.cfg.IssuerURL, idToken.Subject, claims)
	if err != nil {
		k.redirectError(w, r, "IDENTITY_NOT_ALLOWED")
		return
	}
	var user User
	if k.cfg.AllowProvisioning {
		user, err = k.store.FindOrProvision(r.Context(), identity)
	} else {
		user, err = k.store.Find(r.Context(), identity)
		if errors.Is(err, ErrIdentityNotFound) {
			err = ErrIdentityNotAllowed
		}
	}
	if err != nil {
		k.redirectError(w, r, "IDENTITY_NOT_ALLOWED")
		return
	}
	access, accessExpires, _, err := k.issueAccess(user)
	if err != nil {
		k.redirectError(w, r, "IDENTITY_PROVIDER_UNAVAILABLE")
		return
	}
	refresh, err := k.issueRefresh(r.Context(), user, "")
	if err != nil {
		k.redirectError(w, r, "IDENTITY_PROVIDER_UNAVAILABLE")
		return
	}
	k.setTokenCookies(w, access, accessExpires, refresh)
	k.clearTransientCookies(w)
	w.Header().Set("Cache-Control", "no-store")
	http.Redirect(w, r, sanitizeReturnTo(payload.ReturnTo, k.cfg.PostLoginURL), http.StatusSeeOther)
}

func (k *Kit) session(w http.ResponseWriter, r *http.Request) {
	user, err := k.Authenticate(r)
	if err != nil {
		writeError(w, http.StatusUnauthorized, "AUTHENTICATION_REQUIRED", "请先登录")
		return
	}
	writeJSON(w, http.StatusOK, publicUser(user))
}

func (k *Kit) refresh(w http.ResponseWriter, r *http.Request) {
	raw := ""
	bodyToken := false
	if r.ContentLength > 0 {
		var body struct {
			RefreshToken string `json:"refreshToken"`
		}
		decoder := json.NewDecoder(io.LimitReader(r.Body, 8<<10))
		decoder.DisallowUnknownFields()
		if err := decoder.Decode(&body); err == nil {
			raw = strings.TrimSpace(body.RefreshToken)
			bodyToken = raw != ""
		}
	}
	if raw == "" {
		raw = cookieValue(r, refreshCookieName)
	}
	if raw == "" {
		writeError(w, http.StatusUnauthorized, "SESSION_EXPIRED", "刷新会话不存在")
		return
	}
	user, nextRefresh, _, err := k.rotateRefresh(r.Context(), raw)
	if err != nil {
		writeError(w, http.StatusUnauthorized, "SESSION_EXPIRED", "刷新会话已失效")
		return
	}
	access, accessExpires, _, err := k.issueAccess(user)
	if err != nil {
		writeError(w, http.StatusServiceUnavailable, "IDENTITY_PROVIDER_UNAVAILABLE", "登录服务暂不可用")
		return
	}
	k.setTokenCookies(w, access, accessExpires, nextRefresh)
	response := map[string]any{"refreshed": true, "expires_at": accessExpires}
	if bodyToken {
		response["access_token"] = access
		response["refresh_token"] = nextRefresh
	}
	writeJSON(w, http.StatusOK, response)
}

func (k *Kit) logout(w http.ResponseWriter, r *http.Request) {
	if err := k.Logout(r.Context(), w, r); err != nil {
		writeError(w, http.StatusServiceUnavailable, "IDENTITY_PROVIDER_UNAVAILABLE", "退出时撤销登录状态失败")
		return
	}
	writeJSON(w, http.StatusOK, map[string]any{"logged_out": true})
}

func (k *Kit) Logout(ctx context.Context, w http.ResponseWriter, r *http.Request) error {
	raw := bearerToken(r)
	if raw == "" {
		raw = cookieValue(r, accessCookieName)
	}
	refresh := cookieValue(r, refreshCookieName)
	k.clearTokenCookies(w)
	if raw == "" {
		return k.revokeRefreshCookie(ctx, refresh)
	}
	claims, err := k.parseAccessClaims(raw, true)
	if err != nil {
		return k.revokeRefreshCookie(ctx, refresh)
	}
	expiresAt := k.now().UTC()
	if claims.ExpiresAt != nil {
		expiresAt = claims.ExpiresAt.Time.UTC()
	}
	if err := k.store.RevokeAccess(ctx, claims.ID, expiresAt); err != nil {
		return err
	}
	return k.store.RevokeUserRefresh(ctx, claims.Subject, k.now().UTC())
}

func (k *Kit) revokeRefreshCookie(ctx context.Context, refresh string) error {
	if refresh == "" {
		return nil
	}
	record, err := k.store.RevokeRefreshToken(ctx, hashToken(refresh), k.now().UTC())
	if errors.Is(err, ErrInvalidRefresh) {
		return nil
	}
	if err != nil {
		return err
	}
	return k.store.RevokeUserRefresh(ctx, record.UserID, k.now().UTC())
}

func (k *Kit) setTransientCookies(w http.ResponseWriter, nonce, verifier string) {
	for _, cookie := range []*http.Cookie{
		{Name: nonceCookieName, Value: nonce},
		{Name: pkceCookieName, Value: verifier},
	} {
		cookie.Path = "/api/v1/authkit/oidc/"
		cookie.HttpOnly = true
		cookie.Secure = k.cfg.CookieSecure
		cookie.SameSite = http.SameSiteLaxMode
		cookie.MaxAge = int(k.cfg.StateTTL.Seconds())
		cookie.Expires = k.now().UTC().Add(k.cfg.StateTTL)
		http.SetCookie(w, cookie)
	}
}

func (k *Kit) clearTransientCookies(w http.ResponseWriter) {
	for _, name := range []string{nonceCookieName, pkceCookieName} {
		http.SetCookie(w, &http.Cookie{
			Name: name, Value: "", Path: "/api/v1/authkit/oidc/",
			HttpOnly: true, Secure: k.cfg.CookieSecure, SameSite: http.SameSiteLaxMode,
			MaxAge: -1, Expires: time.Unix(1, 0),
		})
	}
}

func (k *Kit) redirectError(w http.ResponseWriter, r *http.Request, code string) {
	k.clearTransientCookies(w)
	target := k.cfg.ErrorRedirectURL
	separator := "?"
	if strings.Contains(target, "?") {
		separator = "&"
	}
	http.Redirect(w, r, target+separator+"auth_error="+url.QueryEscape(code), http.StatusSeeOther)
}

func sanitizeReturnTo(raw, fallback string) string {
	if safeRelativePath(raw) {
		return raw
	}
	if safeRelativePath(fallback) {
		return fallback
	}
	return "/"
}

func secureEqual(left, right string) bool {
	if len(left) != len(right) || left == "" {
		return false
	}
	return subtle.ConstantTimeCompare([]byte(left), []byte(right)) == 1
}

func hasBackchannelLogoutEvent(claims oidcClaims) bool {
	events, ok := claims["events"].(map[string]any)
	if !ok {
		return false
	}
	_, ok = events[backchannelLogoutEvent]
	return ok
}

func publicUser(user User) map[string]any {
	return map[string]any{
		"user_id": user.ID, "tenant_id": user.TenantID, "name": user.Name,
		"email": user.Email, "role": user.Role, "scope": user.Scope,
		"groups": append([]string(nil), user.Groups...),
	}
}

func writeJSON(w http.ResponseWriter, status int, value any) {
	w.Header().Set("Content-Type", "application/json; charset=utf-8")
	w.Header().Set("Cache-Control", "no-store")
	w.WriteHeader(status)
	_ = json.NewEncoder(w).Encode(value)
}

func writeError(w http.ResponseWriter, status int, code, message string) {
	writeJSON(w, status, map[string]any{
		"error": map[string]any{"code": code, "message": message, "retryable": false},
	})
}
