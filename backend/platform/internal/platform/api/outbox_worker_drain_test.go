package api

import (
	"context"
	"fmt"
	"net/http"
	"net/http/httptest"
	"path/filepath"
	"sync"
	"sync/atomic"
	"testing"
	"time"

	app "github.com/Tencent/WeKnora/internal/platform/applications"
)

func awaitOutboxWorker(t *testing.T, done <-chan struct{}) {
	t.Helper()
	select {
	case <-done:
	case <-time.After(3 * time.Second):
		t.Fatal("outbox worker did not complete")
	}
}

func TestOutboxWorkerInactiveCompletion(t *testing.T) {
	for _, tc := range []struct {
		name     string
		url      string
		interval time.Duration
		canceled bool
	}{
		{"disabled", "http://peer.invalid", 0, false},
		{"missing-peer", "", time.Millisecond, false},
		{"already-canceled", "http://peer.invalid", time.Millisecond, true},
	} {
		t.Run(tc.name, func(t *testing.T) {
			ctx, cancel := context.WithCancel(context.Background())
			defer cancel()
			if tc.canceled {
				cancel()
			}
			// No Store: inactive workers must not read or write persistence.
			done := (&Server{PlatformURL: tc.url}).StartOutboxWorker(ctx, tc.interval)
			select {
			case <-done:
			default:
				t.Fatal("inactive worker completion was not closed on return")
			}
		})
	}
}

func TestOutboxWorkerIdleCancellationCompletes(t *testing.T) {
	ctx, cancel := context.WithCancel(context.Background())
	done := (&Server{PlatformURL: "http://peer.invalid"}).StartOutboxWorker(ctx, time.Hour)
	cancel()
	awaitOutboxWorker(t, done)
}

func TestOutboxWorkerDrainWaitsForDurableReceipt(t *testing.T) {
	for _, dialect := range []string{"json", "sqlite"} {
		t.Run(dialect, func(t *testing.T) {
			t.Setenv("COGNARA_OUTBOX_WORKER_LEADER_ID", "")
			path := filepath.Join(t.TempDir(), "sender.data")
			open := func() (*app.Store, error) {
				if dialect == "sqlite" {
					return app.OpenSQLite(path)
				}
				return app.Open(path)
			}
			primary, err := open()
			if err != nil {
				t.Fatal(err)
			}
			defer func() { primary.Close() }()
			if err := primary.UpdateOperational(func(st *app.State) error {
				for i := 0; i < 2; i++ {
					ev := app.Event{ID: fmt.Sprintf("drain-%d", i), TenantID: "42", OccurredAt: app.Now(), ActorID: "demo-user", ClientID: "channel-replenishment", ResourceID: "channel-replenishment", Action: "application.turn", Outcome: "success"}
					st.Audit = append(st.Audit, ev)
					app.EnqueueAuditMirror(st, ev, "")
				}
				return nil
			}); err != nil {
				t.Fatal(err)
			}
			receiver, err := app.Open(filepath.Join(t.TempDir(), "receiver.json"))
			if err != nil {
				t.Fatal(err)
			}
			defer receiver.Close()
			peer := httptest.NewServer((&Server{Store: receiver, ServiceToken: "fixture-service"}).InternalHandler())
			defer peer.Close()
			parsed, release := make(chan struct{}), make(chan struct{})
			var unblock, observed sync.Once
			var requests atomic.Int32
			old := http.DefaultClient
			http.DefaultClient = &http.Client{Transport: outboxCancelTransport(func(r *http.Request) (*http.Response, error) {
				requests.Add(1)
				response, err := http.DefaultTransport.RoundTrip(r)
				if err == nil {
					response.Body = &outboxCancelBody{ReadCloser: response.Body, onClose: func() {
						observed.Do(func() { close(parsed) }) // Receipt decoded, acknowledgement not yet persisted.
						<-release
					}}
				}
				return response, err
			})}
			defer func() { http.DefaultClient = old }()
			ctx, cancel := context.WithCancel(context.Background())
			s := &Server{Store: primary, PlatformURL: peer.URL, ServiceToken: "fixture-service"}
			done := s.StartOutboxWorker(ctx, 10*time.Millisecond)
			defer func() {
				cancel()
				unblock.Do(func() { close(release) })
				awaitOutboxWorker(t, done)
			}()
			select {
			case <-parsed:
			case <-time.After(3 * time.Second):
				t.Fatal("worker did not reach receipt boundary")
			}
			cancel()
			select {
			case <-done:
				t.Fatal("worker completed before acknowledgement persistence")
			case <-time.After(30 * time.Millisecond): // Leave a tick pending during cancellation.
			}
			unblock.Do(func() { close(release) })
			awaitOutboxWorker(t, done)
			if requests.Load() != 1 {
				t.Fatal("canceled worker dispatched new work or reconciled")
			}
			snap := s.outboxWorkerSnapshot()
			if snap["last_tick_delivered"] != 1 || snap["last_tick_error"] != true {
				t.Fatalf("final tick lost partial progress: %v", snap)
			}
			// Completion permits storage shutdown. Reopen to check durable, not cached, state.
			if err := primary.Close(); err != nil {
				t.Fatal(err)
			}
			reopened, err := open()
			if err != nil {
				t.Fatal(err)
			}
			primary = reopened
			rows := primary.ReadOperational().Outbox
			if len(rows) != 2 || rows[0].Status != "DELIVERED" || rows[1].Status != "PENDING" || rows[1].Attempts != 0 {
				t.Fatalf("drained receipt or untouched work changed: %v", rows)
			}
			if len(receiver.ReadOperational().Audit) != 1 {
				t.Fatal("peer received extra events")
			}
		})
	}
}
