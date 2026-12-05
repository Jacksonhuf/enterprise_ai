package api

import (
	"net/http"
	"net/url"
	"strings"
	"time"

	"github.com/Tencent/WeKnora/internal/platform/governance"
)

func safeAuthLoginURL(raw string) string {
	trimmed := strings.TrimSpace(raw)
	if trimmed == "" {
		return ""
	}
	if strings.HasPrefix(trimmed, "/") && !strings.HasPrefix(trimmed, "//") &&
		!strings.ContainsAny(trimmed, "\r\n") {
		return trimmed
	}
	parsed, err := url.Parse(trimmed)
	if err != nil || parsed.Host == "" {
		return ""
	}
	scheme := strings.ToLower(parsed.Scheme)
	if scheme != "https" && scheme != "http" {
		return ""
	}
	return trimmed
}

func (s *Server) authMode(w http.ResponseWriter, _ *http.Request) {
	mode := "unconfigured"
	demoEnabled := false
	providerName := ""
	ssoLoginURL := ""

	switch {
	case s.ResolveBrowserIdentity != nil:
		mode = "shared_sso"
		providerName = strings.TrimSpace(s.AuthProviderName)
		if providerName == "" {
			providerName = "企业共享身份源"
		}
		ssoLoginURL = safeAuthLoginURL(s.AuthLoginURL)
	case s.AllowDemoIdentities:
		mode = "demo"
		demoEnabled = true
		providerName = "本地验证身份"
	}

	Write(w, map[string]any{
		"auth_mode":               mode,
		"host_login_enabled":      mode == "shared_sso" && s.HostAuth != nil,
		"demo_identities_enabled": demoEnabled,
		"provider_name":           providerName,
		"sso_login_url":           ssoLoginURL,
	})
}

func (s *Server) logout(w http.ResponseWriter, r *http.Request) error {
	p := Principal(r)
	if s.AuthKit != nil {
		if err := s.AuthKit.Logout(r.Context(), w, r); err != nil {
			return fail(503, "CAPABILITY_UNAVAILABLE", "独立身份会话撤销暂不可用")
		}
	}
	if s.HostAuth != nil {
		values := r.Header.Values("Authorization")
		if len(values) != 1 {
			return fail(401, "AUTHENTICATION_REQUIRED", "请先登录")
		}
		scheme, token, ok := strings.Cut(values[0], " ")
		if !ok || !strings.EqualFold(scheme, "Bearer") || token == "" {
			return fail(401, "AUTHENTICATION_REQUIRED", "请先登录")
		}
		if err := s.HostAuth.Logout(r.Context(), token); err != nil {
			return fail(503, "CAPABILITY_UNAVAILABLE", "宿主会话撤销暂不可用")
		}
	}
	revoked := false
	now := time.Now().UTC()
	if s.Now != nil {
		now = s.Now().UTC()
	}
	cutoff := now
	if p.IssuedAt > 0 {
		if iat := time.Unix(p.IssuedAt, 0).UTC(); iat.After(cutoff) {
			cutoff = iat
		}
	}
	var exp time.Time
	if p.Expires > 0 {
		exp = time.Unix(p.Expires, 0).UTC()
	}

	if persistent, ok := s.RevocationChecker.(governance.PersistentTokenRevoker); ok && persistent != nil {
		if strings.TrimSpace(p.TokenID) != "" {
			if err := persistent.RevokeTokenContext(r.Context(), p.TokenID, exp); err != nil {
				s.event(p, "identity.logout", p.UserID, "failed", "")
				return fail(503, "CAPABILITY_UNAVAILABLE", "令牌撤销状态暂不可用")
			}
		}
		if err := persistent.RevokeSubjectBeforeContext(r.Context(), p.TenantID, p.UserID, cutoff); err != nil {
			s.event(p, "identity.logout", p.UserID, "failed", "")
			return fail(503, "CAPABILITY_UNAVAILABLE", "令牌撤销状态暂不可用")
		}
		revoked = true
	} else if revoker, ok := s.RevocationChecker.(governance.TokenRevoker); ok && revoker != nil {
		if strings.TrimSpace(p.TokenID) != "" {
			revoker.RevokeToken(p.TokenID, exp)
		}
		revoker.RevokeSubjectBefore(p.TenantID, p.UserID, cutoff)
		revoked = true
	}
	s.event(p, "identity.logout", p.UserID, "success", "")
	Write(w, map[string]any{
		"logged_out": true,
		"revoked":    revoked,
	})
	return nil
}
