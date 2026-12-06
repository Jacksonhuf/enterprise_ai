package authkit

import (
	"context"
	"errors"
	"fmt"
	"net/http"
	"strings"
	"time"

	"github.com/golang-jwt/jwt/v5"
)

const (
	accessCookieName  = "cognara_authkit_access"
	refreshCookieName = "cognara_authkit_refresh"
	nonceCookieName   = "cognara_authkit_nonce"
	pkceCookieName    = "cognara_authkit_pkce"
)

type accessClaims struct {
	TenantID       string   `json:"tenant_id"`
	Role           string   `json:"role"`
	Scope          string   `json:"scope"`
	Groups         []string `json:"groups,omitempty"`
	SessionVersion uint64   `json:"session_version"`
	TokenUse       string   `json:"token_use"`
	jwt.RegisteredClaims
}

func (k *Kit) issueAccess(user User) (string, time.Time, string, error) {
	now := k.now().UTC()
	expiresAt := now.Add(k.cfg.AccessTTL)
	tokenID, err := randomID("jti")
	if err != nil {
		return "", time.Time{}, "", err
	}
	claims := accessClaims{
		TenantID: user.TenantID, Role: user.Role, Scope: user.Scope,
		Groups:         append([]string(nil), user.Groups...),
		SessionVersion: user.SessionVersion, TokenUse: "access",
		RegisteredClaims: jwt.RegisteredClaims{
			Issuer: k.cfg.JWTIssuer, Subject: user.ID,
			Audience:  jwt.ClaimStrings{k.cfg.JWTAudienceValue()},
			ExpiresAt: jwt.NewNumericDate(expiresAt),
			IssuedAt:  jwt.NewNumericDate(now),
			NotBefore: jwt.NewNumericDate(now.Add(-5 * time.Second)),
			ID:        tokenID,
		},
	}
	signed, err := jwt.NewWithClaims(jwt.SigningMethodHS256, claims).SignedString(k.cfg.JWTKey)
	return signed, expiresAt, tokenID, err
}

func (k *Kit) verifyAccess(ctx context.Context, raw string) (User, accessClaims, error) {
	claims, err := k.parseAccessClaims(raw, false)
	if err != nil {
		return User{}, accessClaims{}, err
	}
	revoked, err := k.store.AccessRevoked(ctx, claims.ID, k.now())
	if err != nil {
		return User{}, accessClaims{}, err
	}
	if revoked {
		return User{}, accessClaims{}, errors.New("access token is revoked")
	}
	user, err := k.store.User(ctx, claims.Subject)
	if err != nil {
		return User{}, accessClaims{}, err
	}
	if claims.SessionVersion != user.SessionVersion {
		return User{}, accessClaims{}, errors.New("access token session is revoked")
	}
	return user, claims, nil
}

func (k *Kit) parseAccessClaims(raw string, allowExpired bool) (accessClaims, error) {
	var claims accessClaims
	parser := jwt.NewParser(
		jwt.WithoutClaimsValidation(),
		jwt.WithValidMethods([]string{jwt.SigningMethodHS256.Alg()}),
	)
	token, err := parser.ParseWithClaims(raw, &claims, func(token *jwt.Token) (any, error) {
		if token.Method != jwt.SigningMethodHS256 {
			return nil, errors.New("unsupported access token algorithm")
		}
		return k.cfg.JWTKey, nil
	})
	if err != nil || token == nil || !token.Valid || claims.TokenUse != "access" ||
		claims.Subject == "" || claims.ID == "" || claims.Issuer != k.cfg.JWTIssuer {
		return accessClaims{}, errors.New("invalid access token")
	}
	validAudience := false
	for _, audience := range claims.Audience {
		if audience == k.cfg.JWTAudienceValue() {
			validAudience = true
			break
		}
	}
	if !validAudience {
		return accessClaims{}, errors.New("invalid access token audience")
	}
	now := k.now().UTC()
	if claims.ExpiresAt == nil || (!allowExpired && !claims.ExpiresAt.After(now)) {
		return accessClaims{}, errors.New("expired access token")
	}
	if claims.IssuedAt == nil || claims.IssuedAt.After(now.Add(5*time.Second)) {
		return accessClaims{}, errors.New("invalid access token issue time")
	}
	return claims, nil
}

func (k *Kit) issueRefresh(ctx context.Context, user User, familyID string) (string, error) {
	raw, err := randomToken(32)
	if err != nil {
		return "", err
	}
	if familyID == "" {
		if familyID, err = randomID("family"); err != nil {
			return "", err
		}
	}
	record := RefreshRecord{
		Hash: hashToken(raw), UserID: user.ID, FamilyID: familyID,
		ExpiresAt: k.now().UTC().Add(k.cfg.RefreshTTL),
	}
	if err := k.store.CreateRefresh(ctx, record); err != nil {
		return "", err
	}
	return raw, nil
}

func (k *Kit) rotateRefresh(ctx context.Context, raw string) (User, string, string, error) {
	oldHash := hashToken(strings.TrimSpace(raw))
	recordHash, err := randomToken(32)
	if err != nil {
		return User{}, "", "", err
	}
	rotated, err := k.store.RotateRefresh(
		ctx, oldHash, hashToken(recordHash), k.now().UTC().Add(k.cfg.RefreshTTL),
	)
	if err != nil {
		return User{}, "", "", err
	}
	user, err := k.store.User(ctx, rotated.UserID)
	if err != nil {
		return User{}, "", "", err
	}
	return user, recordHash, rotated.FamilyID, nil
}

func (k *Kit) setTokenCookies(w http.ResponseWriter, access string, accessExpires time.Time, refresh string) {
	http.SetCookie(w, &http.Cookie{
		Name: accessCookieName, Value: access, Path: "/", HttpOnly: true,
		Secure: k.cfg.CookieSecure, SameSite: http.SameSiteLaxMode,
		Expires: accessExpires, MaxAge: max(1, int(time.Until(accessExpires).Seconds())),
	})
	http.SetCookie(w, &http.Cookie{
		Name: refreshCookieName, Value: refresh, Path: "/", HttpOnly: true,
		Secure: k.cfg.CookieSecure, SameSite: http.SameSiteLaxMode,
		Expires: k.now().UTC().Add(k.cfg.RefreshTTL), MaxAge: max(1, int(k.cfg.RefreshTTL.Seconds())),
	})
}

func (k *Kit) clearTokenCookies(w http.ResponseWriter) {
	for _, name := range []string{accessCookieName, refreshCookieName, nonceCookieName, pkceCookieName} {
		http.SetCookie(w, &http.Cookie{
			Name: name, Value: "", Path: "/", HttpOnly: true,
			Secure: k.cfg.CookieSecure, SameSite: http.SameSiteLaxMode,
			MaxAge: -1, Expires: time.Unix(1, 0),
		})
	}
}

func bearerToken(r *http.Request) string {
	values := r.Header.Values("Authorization")
	if len(values) != 1 {
		return ""
	}
	scheme, token, ok := strings.Cut(strings.TrimSpace(values[0]), " ")
	if !ok || !strings.EqualFold(scheme, "Bearer") {
		return ""
	}
	return strings.TrimSpace(token)
}

func cookieValue(r *http.Request, name string) string {
	cookie, err := r.Cookie(name)
	if err != nil {
		return ""
	}
	return strings.TrimSpace(cookie.Value)
}

func (k *Kit) Authenticate(r *http.Request) (User, error) {
	raw := bearerToken(r)
	if raw == "" {
		raw = cookieValue(r, accessCookieName)
	}
	if raw == "" {
		return User{}, errors.New("authentication required")
	}
	user, _, err := k.verifyAccess(r.Context(), raw)
	if err != nil {
		return User{}, fmt.Errorf("authenticate access token: %w", err)
	}
	return user, nil
}
