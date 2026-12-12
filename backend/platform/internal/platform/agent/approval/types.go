// Package approval implements a host-independent human confirmation state
// machine for controlled writes. Permission decisions and persistence are
// injected by Cognara's G1/G2 adapters.
package approval

import (
	"context"
	"errors"
	"fmt"
	"strings"
	"time"
)

type Status string

const (
	StatusPending   Status = "PENDING"
	StatusApproved  Status = "APPROVED"
	StatusDenied    Status = "DENIED"
	StatusExpired   Status = "EXPIRED"
	StatusCancelled Status = "CANCELLED"
	StatusResumed   Status = "RESUMED"
)

var (
	ErrNotFound           = errors.New("approval: request not found")
	ErrInvalidRequest     = errors.New("approval: invalid request")
	ErrInvalidTransition  = errors.New("approval: invalid state transition")
	ErrForbidden          = errors.New("approval: actor is not authorized")
	ErrExpired            = errors.New("approval: request expired")
	ErrActionMismatch     = errors.New("approval: action fingerprint changed")
	ErrAlreadyConsumed    = errors.New("approval: confirmation was already consumed")
	ErrConflict           = errors.New("approval: concurrent update conflict")
	ErrUnknownDecision    = errors.New("approval: unknown decision")
)

type Actor struct {
	Type string
	ID   string
}

func (a Actor) Normalize() Actor {
	return Actor{Type: strings.TrimSpace(a.Type), ID: strings.TrimSpace(a.ID)}
}

func (a Actor) Valid() bool {
	a = a.Normalize()
	return a.Type != "" && a.ID != ""
}

func (a Actor) Equal(other Actor) bool {
	a, other = a.Normalize(), other.Normalize()
	return a.Type == other.Type && a.ID == other.ID
}

type DecisionKind string

const (
	DecisionApprove DecisionKind = "APPROVE"
	DecisionDeny    DecisionKind = "DENY"
)

type Decision struct {
	Actor     Actor         `json:"actor"`
	Kind      DecisionKind  `json:"kind"`
	Reason    string        `json:"reason,omitempty"`
	CreatedAt time.Time     `json:"created_at"`
}

type Record struct {
	ID                string
	Version           uint64
	Status            Status
	Generation        int
	ActionFingerprint string
	Requester         Actor
	Approvers         []Actor
	AllowSelfApproval bool
	RequiredApprovals int
	Decisions         []Decision
	Reason            string
	CreatedAt         time.Time
	UpdatedAt         time.Time
	ExpiresAt         time.Time
	TTL               time.Duration
	ResolvedAt        *time.Time
	ConsumedAt        *time.Time
	ResumedBy         *Actor
}

func (r Record) Clone() Record {
	r.Approvers = append([]Actor(nil), r.Approvers...)
	r.Decisions = append([]Decision(nil), r.Decisions...)
	if r.ResolvedAt != nil {
		value := *r.ResolvedAt
		r.ResolvedAt = &value
	}
	if r.ConsumedAt != nil {
		value := *r.ConsumedAt
		r.ConsumedAt = &value
	}
	if r.ResumedBy != nil {
		value := *r.ResumedBy
		r.ResumedBy = &value
	}
	return r
}

type CreateRequest struct {
	ActionFingerprint string
	Requester         Actor
	Approvers         []Actor
	RequiredApprovals int
	AllowSelfApproval bool
	TTL               time.Duration
}

type DecisionRequest struct {
	Actor  Actor
	Reason string
}

type Policy interface {
	CanDecide(context.Context, Record, Actor, DecisionKind) (bool, error)
}

type PolicyFunc func(context.Context, Record, Actor, DecisionKind) (bool, error)

func (f PolicyFunc) CanDecide(ctx context.Context, record Record, actor Actor, kind DecisionKind) (bool, error) {
	return f(ctx, record, actor, kind)
}

type Store interface {
	Create(context.Context, Record) (Record, error)
	Get(context.Context, string) (Record, error)
	CompareAndSwap(context.Context, string, uint64, Record) (bool, error)
}

type Config struct {
	DefaultTTL time.Duration
	WaitPoll   time.Duration
	MaxRetries int
}

func (c Config) normalize() Config {
	if c.DefaultTTL <= 0 {
		c.DefaultTTL = 5 * time.Minute
	}
	if c.WaitPoll <= 0 {
		c.WaitPoll = 100 * time.Millisecond
	}
	if c.MaxRetries <= 0 {
		c.MaxRetries = 8
	}
	return c
}

func invalid(format string, args ...any) error {
	return fmt.Errorf("%w: %s", ErrInvalidRequest, fmt.Sprintf(format, args...))
}
