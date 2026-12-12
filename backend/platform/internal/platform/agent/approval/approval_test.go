package approval

import (
	"context"
	"errors"
	"sync"
	"sync/atomic"
	"testing"
	"time"
)

type testClock struct {
	mu  sync.Mutex
	now time.Time
}

func (c *testClock) Now() time.Time {
	c.mu.Lock()
	defer c.mu.Unlock()
	return c.now
}

func (c *testClock) Advance(duration time.Duration) {
	c.mu.Lock()
	c.now = c.now.Add(duration)
	c.mu.Unlock()
}

func allowPolicy(context.Context, Record, Actor, DecisionKind) (bool, error) {
	return true, nil
}

func testMachine(t *testing.T, clock *testClock) *StateMachine {
	t.Helper()
	machine, err := New(NewMemoryStore(), PolicyFunc(allowPolicy), Config{
		DefaultTTL: time.Minute, WaitPoll: 5 * time.Millisecond,
	})
	if err != nil {
		t.Fatal(err)
	}
	machine.now = clock.Now
	return machine
}

func createRequest(t *testing.T, machine *StateMachine) Record {
	t.Helper()
	record, err := machine.Request(context.Background(), CreateRequest{
		ActionFingerprint: "plan-v1:tool-write:tenant-a",
		Requester:         Actor{Type: "user", ID: "alice"},
		Approvers:         []Actor{{Type: "user", ID: "manager"}},
		RequiredApprovals: 1,
		TTL:               time.Minute,
	})
	if err != nil {
		t.Fatal(err)
	}
	return record
}

func TestApproveWaitAndOneTimeConsume(t *testing.T) {
	clock := &testClock{now: time.Date(2026, 12, 12, 0, 0, 0, 0, time.UTC)}
	machine := testMachine(t, clock)
	record := createRequest(t, machine)
	approved, err := machine.Approve(context.Background(), record.ID, DecisionRequest{
		Actor: Actor{Type: "user", ID: "manager"}, Reason: "reviewed",
	})
	if err != nil || approved.Status != StatusApproved {
		t.Fatalf("approve failed: %+v %v", approved, err)
	}
	waited, err := machine.Wait(context.Background(), record.ID)
	if err != nil || waited.Status != StatusApproved {
		t.Fatalf("wait failed: %+v %v", waited, err)
	}
	resumed, err := machine.Consume(
		context.Background(), record.ID,
		Actor{Type: "user", ID: "alice"}, record.ActionFingerprint,
	)
	if err != nil || resumed.Status != StatusResumed || resumed.ConsumedAt == nil {
		t.Fatalf("consume failed: %+v %v", resumed, err)
	}
	if _, err := machine.Consume(
		context.Background(), record.ID,
		Actor{Type: "user", ID: "alice"}, record.ActionFingerprint,
	); !errors.Is(err, ErrAlreadyConsumed) {
		t.Fatalf("second consume should fail closed, got %v", err)
	}
}

func TestDenyThenRequesterReconfirms(t *testing.T) {
	clock := &testClock{now: time.Now().UTC()}
	machine := testMachine(t, clock)
	record := createRequest(t, machine)
	denied, err := machine.Deny(context.Background(), record.ID, DecisionRequest{
		Actor: Actor{Type: "user", ID: "manager"}, Reason: "scope too broad",
	})
	if err != nil || denied.Status != StatusDenied {
		t.Fatalf("deny failed: %+v %v", denied, err)
	}
	reconfirmed, err := machine.Reconfirm(
		context.Background(), record.ID,
		Actor{Type: "user", ID: "alice"}, record.ActionFingerprint,
	)
	if err != nil {
		t.Fatal(err)
	}
	if reconfirmed.Status != StatusPending || reconfirmed.Generation != 2 ||
		len(reconfirmed.Decisions) != 0 {
		t.Fatalf("unexpected reconfirmation: %+v", reconfirmed)
	}
	approved, err := machine.Approve(context.Background(), record.ID, DecisionRequest{
		Actor: Actor{Type: "user", ID: "manager"},
	})
	if err != nil || approved.Status != StatusApproved {
		t.Fatalf("approval after reconfirmation failed: %+v %v", approved, err)
	}
}

func TestExpiryAndActionFingerprintMismatch(t *testing.T) {
	clock := &testClock{now: time.Now().UTC()}
	machine := testMachine(t, clock)
	record := createRequest(t, machine)
	clock.Advance(2 * time.Minute)
	expired, err := machine.Expire(context.Background(), record.ID)
	if err != nil || expired.Status != StatusExpired {
		t.Fatalf("expire failed: %+v %v", expired, err)
	}
	if _, err := machine.Approve(context.Background(), record.ID, DecisionRequest{
		Actor: Actor{Type: "user", ID: "manager"},
	}); !errors.Is(err, ErrExpired) {
		t.Fatalf("expired request approval should fail with ErrExpired, got %v", err)
	}

	record = createRequest(t, machine)
	if _, err := machine.Approve(context.Background(), record.ID, DecisionRequest{
		Actor: Actor{Type: "user", ID: "manager"},
	}); err != nil {
		t.Fatal(err)
	}
	if _, err := machine.Consume(
		context.Background(), record.ID,
		Actor{Type: "user", ID: "alice"}, "different-action",
	); !errors.Is(err, ErrActionMismatch) {
		t.Fatalf("changed action should be rejected, got %v", err)
	}
}

func TestPolicySelfApprovalAndCancellationAreFailClosed(t *testing.T) {
	clock := &testClock{now: time.Now().UTC()}
	store := NewMemoryStore()
	var deniedByPolicy atomic.Bool
	machine, err := New(store, PolicyFunc(func(context.Context, Record, Actor, DecisionKind) (bool, error) {
		return !deniedByPolicy.Load(), nil
	}), Config{DefaultTTL: time.Minute, WaitPoll: 5 * time.Millisecond})
	if err != nil {
		t.Fatal(err)
	}
	machine.now = clock.Now
	record, err := machine.Request(context.Background(), CreateRequest{
		ActionFingerprint: "action",
		Requester:         Actor{Type: "user", ID: "alice"},
		Approvers:         []Actor{{Type: "user", ID: "alice"}, {Type: "user", ID: "manager"}},
		RequiredApprovals: 1,
		TTL:               time.Minute,
	})
	if err != nil {
		t.Fatal(err)
	}
	if _, err := machine.Approve(context.Background(), record.ID, DecisionRequest{
		Actor: Actor{Type: "user", ID: "alice"},
	}); !errors.Is(err, ErrForbidden) {
		t.Fatalf("self approval was not rejected: %v", err)
	}
	deniedByPolicy.Store(true)
	if _, err := machine.Approve(context.Background(), record.ID, DecisionRequest{
		Actor: Actor{Type: "user", ID: "manager"},
	}); !errors.Is(err, ErrForbidden) {
		t.Fatalf("G1 policy denial was not enforced: %v", err)
	}
	if _, err := machine.Cancel(context.Background(), record.ID, Actor{Type: "user", ID: "manager"}); !errors.Is(err, ErrForbidden) {
		t.Fatalf("non-requester cancelled request: %v", err)
	}
	cancelled, err := machine.Cancel(context.Background(), record.ID, Actor{Type: "user", ID: "alice"})
	if err != nil || cancelled.Status != StatusCancelled {
		t.Fatalf("requester cancellation failed: %+v %v", cancelled, err)
	}
}

func TestConcurrentConsumeHasExactlyOneWinner(t *testing.T) {
	clock := &testClock{now: time.Now().UTC()}
	machine := testMachine(t, clock)
	record := createRequest(t, machine)
	if _, err := machine.Approve(context.Background(), record.ID, DecisionRequest{
		Actor: Actor{Type: "user", ID: "manager"},
	}); err != nil {
		t.Fatal(err)
	}
	start := make(chan struct{})
	errs := make(chan error, 2)
	for range 2 {
		go func() {
			<-start
			_, err := machine.Consume(
				context.Background(), record.ID,
				Actor{Type: "user", ID: "alice"}, record.ActionFingerprint,
			)
			errs <- err
		}()
	}
	close(start)
	first, second := <-errs, <-errs
	successes := 0
	for _, err := range []error{first, second} {
		if err == nil {
			successes++
		} else if !errors.Is(err, ErrAlreadyConsumed) {
			t.Fatalf("unexpected concurrent consume error: %v", err)
		}
	}
	if successes != 1 {
		t.Fatalf("expected exactly one consume winner, got %d", successes)
	}
}

func TestWaitDoesNotChangeStateWhenCallerCancels(t *testing.T) {
	clock := &testClock{now: time.Now().UTC()}
	machine := testMachine(t, clock)
	record := createRequest(t, machine)
	ctx, cancel := context.WithTimeout(context.Background(), 20*time.Millisecond)
	defer cancel()
	if _, err := machine.Wait(ctx, record.ID); !errors.Is(err, context.DeadlineExceeded) {
		t.Fatalf("expected wait deadline, got %v", err)
	}
	current, err := machine.Get(context.Background(), record.ID)
	if err != nil || current.Status != StatusPending {
		t.Fatalf("caller cancellation changed approval state: %+v %v", current, err)
	}
}
