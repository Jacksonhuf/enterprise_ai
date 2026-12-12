package approval

import (
	"context"
	"crypto/rand"
	"encoding/hex"
	"fmt"
	"strings"
	"time"
)

type StateMachine struct {
	store  Store
	policy Policy
	config Config
	now    func() time.Time
}

func New(store Store, policy Policy, config Config) (*StateMachine, error) {
	if store == nil || policy == nil {
		return nil, fmt.Errorf("%w: store and policy are required", ErrInvalidRequest)
	}
	return &StateMachine{
		store: store, policy: policy, config: config.normalize(),
		now: time.Now,
	}, nil
}

func (m *StateMachine) Request(ctx context.Context, request CreateRequest) (Record, error) {
	requester := request.Requester.Normalize()
	fingerprint := strings.TrimSpace(request.ActionFingerprint)
	if !requester.Valid() || fingerprint == "" || request.RequiredApprovals < 1 ||
		request.RequiredApprovals > len(request.Approvers) {
		return Record{}, invalid("requester, action fingerprint and required approvers are required")
	}
	approvers := make([]Actor, 0, len(request.Approvers))
	seen := make(map[string]bool, len(request.Approvers))
	for _, raw := range request.Approvers {
		actor := raw.Normalize()
		key := actor.Type + "\x00" + actor.ID
		if !actor.Valid() || seen[key] {
			return Record{}, invalid("approvers must be valid and unique")
		}
		seen[key] = true
		approvers = append(approvers, actor)
	}
	ttl := request.TTL
	if ttl <= 0 {
		ttl = m.config.DefaultTTL
	}
	now := m.now()
	id, err := newID()
	if err != nil {
		return Record{}, err
	}
	record := Record{
		ID: id, Status: StatusPending, Generation: 1,
		ActionFingerprint: fingerprint, Requester: requester,
		Approvers: approvers, AllowSelfApproval: request.AllowSelfApproval,
		RequiredApprovals: request.RequiredApprovals,
		CreatedAt: now, UpdatedAt: now, ExpiresAt: now.Add(ttl), TTL: ttl,
	}
	return m.store.Create(ctx, record)
}

func (m *StateMachine) Get(ctx context.Context, id string) (Record, error) {
	return m.store.Get(ctx, strings.TrimSpace(id))
}

func (m *StateMachine) Approve(
	ctx context.Context, id string, request DecisionRequest,
) (Record, error) {
	return m.decide(ctx, id, request, DecisionApprove)
}

func (m *StateMachine) Deny(
	ctx context.Context, id string, request DecisionRequest,
) (Record, error) {
	return m.decide(ctx, id, request, DecisionDeny)
}

func (m *StateMachine) decide(
	ctx context.Context, id string, request DecisionRequest, kind DecisionKind,
) (Record, error) {
	actor := request.Actor.Normalize()
	if !actor.Valid() {
		return Record{}, invalid("approver is required")
	}
	record, err := m.update(ctx, id, func(current, next *Record) error {
		if current.Status == StatusPending && !m.now().Before(current.ExpiresAt) {
			next.Status = StatusExpired
			next.ResolvedAt = timePtr(m.now())
			return nil
		}
		if current.Status != StatusPending {
			return ErrInvalidTransition
		}
		if current.Requester.Equal(actor) && !current.AllowSelfApproval {
			return fmt.Errorf("%w: requester cannot approve its own action", ErrForbidden)
		}
		if !containsActor(current.Approvers, actor) {
			return ErrForbidden
		}
		for _, decision := range current.Decisions {
			if decision.Actor.Equal(actor) {
				return fmt.Errorf("%w: actor already decided", ErrInvalidTransition)
			}
		}
		allowed, err := m.policy.CanDecide(ctx, *current, actor, kind)
		if err != nil {
			return err
		}
		if !allowed {
			return ErrForbidden
		}
		next.Decisions = append(next.Decisions, Decision{
			Actor: actor, Kind: kind, Reason: strings.TrimSpace(request.Reason), CreatedAt: m.now(),
		})
		next.Reason = strings.TrimSpace(request.Reason)
		if kind == DecisionDeny {
			next.Status = StatusDenied
			next.ResolvedAt = timePtr(m.now())
			return nil
		}
		approvals := 0
		for _, decision := range next.Decisions {
			if decision.Kind == DecisionApprove {
				approvals++
			}
		}
		if approvals >= current.RequiredApprovals {
			next.Status = StatusApproved
			next.ResolvedAt = timePtr(m.now())
		}
		return nil
	})
	if err != nil {
		if record.Status == StatusExpired {
			return record, ErrExpired
		}
		return record, err
	}
	if record.Status == StatusExpired {
		return record, ErrExpired
	}
	if record.Status != StatusApproved && record.Status != StatusDenied {
		return record, ErrInvalidTransition
	}
	return record, nil
}

func (m *StateMachine) Cancel(
	ctx context.Context, id string, actor Actor,
) (Record, error) {
	actor = actor.Normalize()
	if !actor.Valid() {
		return Record{}, ErrForbidden
	}
	return m.update(ctx, id, func(current, next *Record) error {
		if !current.Requester.Equal(actor) {
			return ErrForbidden
		}
		if current.Status != StatusPending && current.Status != StatusApproved {
			return ErrInvalidTransition
		}
		next.Status = StatusCancelled
		next.ResolvedAt = timePtr(m.now())
		return nil
	})
}

func (m *StateMachine) Expire(ctx context.Context, id string) (Record, error) {
	return m.update(ctx, id, func(current, next *Record) error {
		if current.Status != StatusPending && current.Status != StatusApproved {
			return nil
		}
		if m.now().Before(current.ExpiresAt) {
			return nil
		}
		next.Status = StatusExpired
		next.ResolvedAt = timePtr(m.now())
		return nil
	})
}

func (m *StateMachine) Reconfirm(
	ctx context.Context,
	id string,
	requester Actor,
	actionFingerprint string,
) (Record, error) {
	requester = requester.Normalize()
	fingerprint := strings.TrimSpace(actionFingerprint)
	if !requester.Valid() || fingerprint == "" {
		return Record{}, invalid("requester and action fingerprint are required")
	}
	now := m.now()
	return m.update(ctx, id, func(current, next *Record) error {
		if !current.Requester.Equal(requester) {
			return ErrForbidden
		}
		if current.ActionFingerprint != fingerprint {
			return ErrActionMismatch
		}
		switch current.Status {
		case StatusExpired, StatusDenied, StatusCancelled:
		default:
			return ErrInvalidTransition
		}
		next.Status = StatusPending
		next.Generation++
		next.Decisions = nil
		next.Reason = ""
		next.CreatedAt = now
		next.UpdatedAt = now
		ttl := current.TTL
		if ttl <= 0 {
			ttl = m.config.DefaultTTL
		}
		next.ExpiresAt = now.Add(ttl)
		next.ResolvedAt = nil
		return nil
	})
}

// Consume atomically resumes a one-time approved action. The action fingerprint
// must equal the one approved by the humans, preventing confirmation swapping.
func (m *StateMachine) Consume(
	ctx context.Context,
	id string,
	requester Actor,
	actionFingerprint string,
) (Record, error) {
	requester = requester.Normalize()
	fingerprint := strings.TrimSpace(actionFingerprint)
	if !requester.Valid() || fingerprint == "" {
		return Record{}, invalid("requester and action fingerprint are required")
	}
	record, err := m.update(ctx, id, func(current, next *Record) error {
		if !current.Requester.Equal(requester) {
			return ErrForbidden
		}
		if current.ActionFingerprint != fingerprint {
			return ErrActionMismatch
		}
		if current.Status == StatusResumed {
			return ErrAlreadyConsumed
		}
		if current.Status != StatusApproved {
			return ErrInvalidTransition
		}
		if !m.now().Before(current.ExpiresAt) {
			next.Status = StatusExpired
			next.ResolvedAt = timePtr(m.now())
			return nil
		}
		now := m.now()
		next.Status = StatusResumed
		next.ConsumedAt = &now
		next.ResumedBy = &requester
		return nil
	})
	if err != nil {
		return record, err
	}
	if record.Status == StatusExpired {
		return record, ErrExpired
	}
	return record, nil
}

func (m *StateMachine) Wait(ctx context.Context, id string) (Record, error) {
	for {
		record, err := m.Get(ctx, id)
		if err != nil {
			return Record{}, err
		}
		if record.Status != StatusPending {
			return record, nil
		}
		if !m.now().Before(record.ExpiresAt) {
			return m.Expire(ctx, id)
		}
		wait := m.config.WaitPoll
		if until := record.ExpiresAt.Sub(m.now()); until < wait {
			wait = max(until, time.Millisecond)
		}
		timer := time.NewTimer(wait)
		select {
		case <-ctx.Done():
			timer.Stop()
			return record, ctx.Err()
		case <-timer.C:
		}
	}
}

func (m *StateMachine) update(
	ctx context.Context,
	id string,
	mutate func(current, next *Record) error,
) (Record, error) {
	id = strings.TrimSpace(id)
	if id == "" {
		return Record{}, invalid("approval id is required")
	}
	for attempt := 0; attempt < m.config.MaxRetries; attempt++ {
		current, err := m.store.Get(ctx, id)
		if err != nil {
			return Record{}, err
		}
		next := current.Clone()
		if err := mutate(&current, &next); err != nil {
			return current, err
		}
		next.UpdatedAt = m.now()
		swapped, err := m.store.CompareAndSwap(ctx, id, current.Version, next)
		if err != nil {
			return Record{}, err
		}
		if swapped {
			next.Version = current.Version + 1
			return next, nil
		}
	}
	return Record{}, ErrConflict
}

func containsActor(actors []Actor, target Actor) bool {
	for _, actor := range actors {
		if actor.Equal(target) {
			return true
		}
	}
	return false
}

func timePtr(value time.Time) *time.Time {
	return &value
}

func newID() (string, error) {
	var raw [16]byte
	if _, err := rand.Read(raw[:]); err != nil {
		return "", fmt.Errorf("approval: generate id: %w", err)
	}
	return "approval_" + hex.EncodeToString(raw[:]), nil
}
