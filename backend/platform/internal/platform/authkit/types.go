package authkit

import (
	"context"
	"errors"
	"time"
)

var (
	ErrIdentityDisabled   = errors.New("identity is disabled")
	ErrIdentityNotFound   = errors.New("identity is not provisioned")
	ErrIdentityNotAllowed = errors.New("identity is not allowed by tenant policy")
	ErrIdentityConflict   = errors.New("email is already linked to another identity")
	ErrInvalidRefresh     = errors.New("refresh token is invalid or expired")
	ErrInvalidState       = errors.New("login state is invalid or expired")
)

type Identity struct {
	Issuer   string
	Subject  string
	Email    string
	Name     string
	TenantID string
	Role     string
	Scope    string
	Groups   []string
}

type User struct {
	ID       string   `json:"id"`
	Issuer   string   `json:"issuer"`
	Subject  string   `json:"subject"`
	Email    string   `json:"email,omitempty"`
	Name     string   `json:"name"`
	TenantID string   `json:"tenant_id"`
	Role     string   `json:"role"`
	Scope    string   `json:"scope"`
	Groups   []string `json:"groups,omitempty"`
	Active   bool     `json:"active"`
	// SessionVersion invalidates every access JWT issued before a
	// subject-wide IdP logout without preventing the next login.
	SessionVersion uint64    `json:"session_version,omitempty"`
	CreatedAt      time.Time `json:"created_at"`
	UpdatedAt      time.Time `json:"updated_at"`
}

type RefreshRecord struct {
	Hash      string    `json:"hash"`
	UserID    string    `json:"user_id"`
	FamilyID  string    `json:"family_id"`
	ExpiresAt time.Time `json:"expires_at"`
	RevokedAt time.Time `json:"revoked_at,omitempty"`
	CreatedAt time.Time `json:"created_at"`
}

type LoginStateRecord struct {
	Hash      string    `json:"hash"`
	Nonce     string    `json:"nonce"`
	Verifier  string    `json:"verifier"`
	ExpiresAt time.Time `json:"expires_at"`
	CreatedAt time.Time `json:"created_at"`
}

// Store owns only AuthKit identity/session data. Implementations may be local
// files, SQL, or another application-specific persistence layer.
type Store interface {
	Find(context.Context, Identity) (User, error)
	FindOrProvision(context.Context, Identity) (User, error)
	User(context.Context, string) (User, error)
	DirectoryUser(context.Context, string) (User, error)
	ListUsers(context.Context) ([]User, error)
	CreateRefresh(context.Context, RefreshRecord) error
	RotateRefresh(context.Context, string, string, time.Time) (RefreshRecord, error)
	RevokeRefreshToken(context.Context, string, time.Time) (RefreshRecord, error)
	RevokeUserRefresh(context.Context, string, time.Time) error
	RevokeUserSessionsForLogout(context.Context, string, string, time.Time, time.Time) (bool, error)
	RevokeAccess(context.Context, string, time.Time) error
	AccessRevoked(context.Context, string, time.Time) (bool, error)
	SaveLoginState(context.Context, LoginStateRecord) error
	ConsumeLoginState(context.Context, string, time.Time) (LoginStateRecord, error)
}
