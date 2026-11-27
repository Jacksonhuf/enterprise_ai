package api

import (
	"context"
	"errors"
	"path/filepath"
	"testing"

	app "github.com/Tencent/WeKnora/internal/platform/applications"
)

func TestOutboxWorkerLeaseAcquisitionFaultIsNotBusy(t *testing.T) {
	fault := errors.New("fixture connection or acquisition fault")
	s := &Server{} // No Store: failure must not execute a flush.
	n, skipped, reason, err := s.runOutboxFlushUnderLease(context.Background(), func(_ context.Context, _ func() error) (bool, error) {
		return false, fault
	})
	if n != 0 || skipped || reason != "" || !errors.Is(err, fault) {
		t.Fatalf("acquisition failure hidden: n=%d skipped=%v reason=%s err=%v", n, skipped, reason, err)
	}
	if s.outboxWorkerSnapshot()["skipped_ticks"] != 0 {
		t.Fatal("database failure recorded as contention")
	}
}

func TestOutboxWorkerLeaseKnownContentionIsSkip(t *testing.T) {
	s := &Server{}
	n, skipped, reason, err := s.runOutboxFlushUnderLease(context.Background(), func(_ context.Context, _ func() error) (bool, error) {
		return false, nil
	})
	if n != 0 || !skipped || reason != "mysql_lease_busy" || err != nil {
		t.Fatal(n, skipped, reason, err)
	}
	if s.outboxWorkerSnapshot()["skipped_ticks"] != 1 {
		t.Fatal("known contention skip not recorded")
	}
}

func TestOutboxWorkerLeaseReleaseFaultRetainsCommittedCount(t *testing.T) {
	path := filepath.Join(t.TempDir(), "state.json")
	store, err := app.Open(path)
	if err != nil {
		t.Fatal(err)
	}
	defer store.Close()
	if err := store.UpdateOperational(func(st *app.State) error {
		ev := app.Event{ID: "lease-event", TenantID: "42", OccurredAt: app.Now(), Action: "fixture"}
		st.Audit = append(st.Audit, ev)
		app.EnqueueAuditMirror(st, ev, "")
		return nil
	}); err != nil {
		t.Fatal(err)
	}
	s := &Server{Store: store}
	fault := errors.New("fixture release fault")
	n, skipped, reason, err := s.runOutboxFlushUnderLease(context.Background(), func(_ context.Context, flush func() error) (bool, error) {
		return true, errors.Join(flush(), fault)
	})
	if n != 1 || skipped || reason != "" || !errors.Is(err, fault) {
		t.Fatal(n, skipped, reason, err)
	}
	// This is the local validation flush, not a claim of MySQL or peer acceptance.
	reopened, err := app.Open(path)
	if err != nil {
		t.Fatal(err)
	}
	defer reopened.Close()
	if reopened.ReadOperational().Outbox[0].Status != "DELIVERED" {
		t.Fatal("committed progress was lost on lease cleanup failure")
	}
}

func TestOutboxWorkerLeasePreservesCallbackCancellation(t *testing.T) {
	ctx, cancel := context.WithCancel(context.Background())
	cancel()
	s := &Server{}
	n, skipped, reason, err := s.runOutboxFlushUnderLease(ctx, func(_ context.Context, flush func() error) (bool, error) {
		return true, flush()
	})
	if n != 0 || skipped || reason != "" || !errors.Is(err, context.Canceled) {
		t.Fatal(n, skipped, reason, err)
	}
}
