package authkit

import (
	"crypto/hmac"
	"crypto/sha256"
	"encoding/base64"
	"encoding/json"
	"errors"
	"strings"
	"time"
)

type statePayload struct {
	Nonce       string `json:"nonce"`
	RedirectURI string `json:"redirect_uri"`
	ReturnTo    string `json:"return_to"`
	IssuedAt    int64  `json:"iat"`
}

func signState(key []byte, payload statePayload, now time.Time) (string, error) {
	if len(key) < 32 {
		return "", errors.New("state signing key is unavailable")
	}
	if payload.IssuedAt == 0 {
		payload.IssuedAt = now.Unix()
	}
	raw, err := json.Marshal(payload)
	if err != nil {
		return "", err
	}
	mac := hmac.New(sha256.New, key)
	_, _ = mac.Write(raw)
	return base64.RawURLEncoding.EncodeToString(raw) + "." +
		base64.RawURLEncoding.EncodeToString(mac.Sum(nil)), nil
}

func verifyState(key []byte, raw string, now time.Time, maxAge time.Duration) (statePayload, error) {
	var payload statePayload
	parts := strings.Split(strings.TrimSpace(raw), ".")
	if len(parts) != 2 {
		return payload, ErrInvalidState
	}
	body, err := base64.RawURLEncoding.DecodeString(parts[0])
	if err != nil {
		return payload, ErrInvalidState
	}
	signature, err := base64.RawURLEncoding.DecodeString(parts[1])
	if err != nil {
		return payload, ErrInvalidState
	}
	mac := hmac.New(sha256.New, key)
	_, _ = mac.Write(body)
	if !hmac.Equal(signature, mac.Sum(nil)) {
		return payload, ErrInvalidState
	}
	if err := json.Unmarshal(body, &payload); err != nil {
		return payload, ErrInvalidState
	}
	if payload.Nonce == "" || payload.RedirectURI == "" || !safeRelativePath(payload.ReturnTo) ||
		payload.IssuedAt == 0 {
		return payload, ErrInvalidState
	}
	issuedAt := time.Unix(payload.IssuedAt, 0)
	if now.Sub(issuedAt) > maxAge || issuedAt.Sub(now) > time.Minute {
		return payload, ErrInvalidState
	}
	return payload, nil
}

func pkceChallenge(verifier string) string {
	sum := sha256.Sum256([]byte(verifier))
	return base64.RawURLEncoding.EncodeToString(sum[:])
}
