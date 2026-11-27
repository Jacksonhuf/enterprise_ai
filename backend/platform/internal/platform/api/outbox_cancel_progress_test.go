package api

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"sync"
	"sync/atomic"
	"testing"
	"time"

	app "github.com/Tencent/WeKnora/internal/platform/applications"
)

type outboxCancelTransport func(*http.Request) (*http.Response, error)

func (f outboxCancelTransport) RoundTrip(r *http.Request) (*http.Response, error) { return f(r) }

type outboxCancelBody struct {
	io.ReadCloser
	onClose func()
}

func (b *outboxCancelBody) Close() error {
	err := b.ReadCloser.Close()
	b.onClose()
	return err
}

func TestOutboxFlushCancellationRetainsAttemptedOutcomesAfterReopen(t *testing.T) {
	for _, dialect := range []string{"json", "sqlite"} {
		for _, wrongReceipt := range []bool{false, true} {
			t.Run(fmt.Sprintf("%s/wrong-receipt-%v", dialect, wrongReceipt), func(t *testing.T) {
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
				t.Cleanup(func() { primary.Close() })
				event := func(id string) app.Event {
					return app.Event{ID: id, TenantID: "42", OccurredAt: app.Now(), ActorID: "demo-user", ClientID: "channel-replenishment", ResourceID: "channel-replenishment", Action: "application.turn", Outcome: "success"}
				}
				if err := primary.UpdateOperational(func(st *app.State) error {
					for _, id := range []string{"event-first", "event-second"} {
						ev := event(id)
						st.Audit = append(st.Audit, ev)
						app.EnqueueAuditMirror(st, ev, "")
					}
					app.EnqueueAuditMirror(st, event("event-no-audit"), "")
					return nil
				}); err != nil {
					t.Fatal(err)
				}
				original := primary.ReadOperational().Outbox
				receiver, err := app.Open(filepath.Join(t.TempDir(), "receiver.json"))
				if err != nil {
					t.Fatal(err)
				}
				defer receiver.Close()
				actual := (&Server{Store: receiver, ServiceToken: "fixture-service"}).InternalHandler()
				var received atomic.Int32
				peer := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
					n := received.Add(1)
					recorded := httptest.NewRecorder()
					actual.ServeHTTP(recorded, r)
					w.WriteHeader(recorded.Code)
					if n == 1 && wrongReceipt {
						json.NewEncoder(w).Encode(map[string]string{"event_id": "foreign-event", "receipt_status": "ACCEPTED"})
					} else {
						w.Write(recorded.Body.Bytes())
					}
				}))
				defer peer.Close()
				ctx, cancel := context.WithCancel(context.Background())
				defer cancel()
				var once sync.Once
				var transports atomic.Int32
				old := http.DefaultClient
				http.DefaultClient = &http.Client{Transport: outboxCancelTransport(func(r *http.Request) (*http.Response, error) {
					transports.Add(1)
					response, err := http.DefaultTransport.RoundTrip(r)
					if err == nil {
						response.Body = &outboxCancelBody{ReadCloser: response.Body, onClose: func() {
							once.Do(func() {
								// Cancellation occurs after receipt parsing, while new work also arrives.
								if err := primary.UpdateOperational(func(st *app.State) error {
									ev := event("event-arrival")
									st.Audit = append(st.Audit, ev)
									app.EnqueueAuditMirror(st, ev, "")
									return nil
								}); err != nil {
									t.Error(err)
								}
								cancel()
							})
						}}
					}
					return response, err
				})}
				defer func() { http.DefaultClient = old }()
				sender := &Server{Store: primary, PlatformURL: peer.URL, ServiceToken: "fixture-service"}
				n, err := sender.runOutboxFlush(ctx)
				want := 1
				if wrongReceipt {
					want = 0
				}
				if n != want || !errors.Is(err, context.Canceled) {
					t.Fatalf("progress=%d err=%v", n, err)
				}
				if transports.Load() != 1 || received.Load() != 1 {
					t.Fatal("canceled flush started another request")
				}
				sender.maybeReconcileAfterFlush(ctx, "42")
				if transports.Load() != 1 || received.Load() != 1 {
					t.Fatal("canceled worker started a reconcile request")
				}
				if err := primary.Close(); err != nil {
					t.Fatal(err)
				}
				reopened, err := open()
				if err != nil {
					t.Fatal(err)
				}
				primary = reopened
				rows := primary.ReadOperational().Outbox
				if len(rows) != 4 {
					t.Fatal("concurrent arrival was lost")
				}
				if rows[0].ID != original[0].ID || rows[0].RefEventID != "event-first" {
					t.Fatal("event identity changed")
				}
				if wrongReceipt {
					if rows[0].Status != "PENDING" || rows[0].Attempts != 1 || rows[0].NextAttemptAt == original[0].NextAttemptAt {
						t.Fatal("failed attempt/backoff was not committed")
					}
				} else if rows[0].Status != "DELIVERED" || rows[0].Attempts != 0 {
					t.Fatal("accepted receipt was not committed")
				}
				for i := 1; i < 3; i++ {
					if rows[i].ID != original[i].ID || rows[i].Status != "PENDING" || rows[i].Attempts != 0 || rows[i].NextAttemptAt != original[i].NextAttemptAt {
						t.Fatal("unattempted record changed")
					}
				}
				if rows[3].RefEventID != "event-arrival" || rows[3].Status != "PENDING" || rows[3].Attempts != 0 {
					t.Fatal("arrival was mutated")
				}
				if wrongReceipt { // Test-only retry deadline advancement, not a production reset.
					if err := primary.UpdateOperational(func(st *app.State) error {
						st.Outbox[0].NextAttemptAt = time.Now().Add(-time.Second).UTC().Format(time.RFC3339Nano)
						return nil
					}); err != nil {
						t.Fatal(err)
					}
				}
				sender = &Server{Store: primary, PlatformURL: peer.URL, ServiceToken: "fixture-service"}
				want = 2
				if wrongReceipt {
					want = 3
				}
				if n, err := sender.runOutboxFlush(context.Background()); err != nil || n != want {
					t.Fatalf("retry progress=%d err=%v", n, err)
				}
				if len(receiver.ReadOperational().Audit) != 3 || len(primary.ReadOperational().Audit) != 3 {
					t.Fatal("retry duplicated audit or lost arrival")
				}
				for _, row := range primary.ReadOperational().Outbox {
					if row.RefEventID != "event-no-audit" && row.Status != "DELIVERED" {
						t.Fatal("original retry did not complete")
					}
				}
			})
		}
	}
}

func TestOutboxFlushAlreadyCanceledDoesNotAccessStorage(t *testing.T) {
	ctx, cancel := context.WithCancel(context.Background())
	cancel()
	// No Store intentionally: pre-canceled work must stop before reading or writing it.
	if n, err := (&Server{}).runOutboxFlush(ctx); n != 0 || !errors.Is(err, context.Canceled) {
		t.Fatal("pre-canceled flush was not rejected")
	}
}

func TestOutboxFlushCommitFailureDoesNotReportDelivered(t *testing.T) {
	path := filepath.Join(t.TempDir(), "state.json")
	primary, err := app.Open(path)
	if err != nil {
		t.Fatal(err)
	}
	defer primary.Close()
	event := app.Event{ID: "event-commit-fault", TenantID: "42", OccurredAt: app.Now(), ActorID: "demo-user", ClientID: "channel-replenishment", ResourceID: "channel-replenishment", Action: "application.turn", Outcome: "success"}
	if err := primary.UpdateOperational(func(st *app.State) error {
		st.Audit = append(st.Audit, event)
		app.EnqueueAuditMirror(st, event, "")
		return nil
	}); err != nil {
		t.Fatal(err)
	}
	receiver, err := app.Open(filepath.Join(t.TempDir(), "peer.json"))
	if err != nil {
		t.Fatal(err)
	}
	defer receiver.Close()
	actual := (&Server{Store: receiver, ServiceToken: "fixture-service"}).InternalHandler()
	peer := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		recorded := httptest.NewRecorder()
		actual.ServeHTTP(recorded, r)
		if recorded.Code != 200 {
			t.Error("peer did not accept the event")
		}
		// Owned temporary store only: force acknowledgement rename to fail.
		if err := os.Rename(path, path+".saved"); err != nil {
			t.Error(err)
		}
		if err := os.Mkdir(path, 0700); err != nil {
			t.Error(err)
		}
		w.WriteHeader(recorded.Code)
		w.Write(recorded.Body.Bytes())
	}))
	defer peer.Close()
	sender := &Server{Store: primary, PlatformURL: peer.URL, ServiceToken: "fixture-service"}
	if n, err := sender.runOutboxFlush(context.Background()); n != 0 || err == nil {
		t.Fatalf("uncommitted delivery reported: %d %v", n, err)
	}
	if primary.ReadOperational().Outbox[0].Status != "PENDING" || len(receiver.ReadOperational().Audit) != 1 {
		t.Fatal("commit failure hid pending state or peer acceptance")
	}
}

func TestAutomaticReconcileAlreadyCanceledDoesNotAccessStorage(t *testing.T) {
	ctx, cancel := context.WithCancel(context.Background())
	cancel()
	(&Server{PlatformURL: "http://peer.invalid", ServiceToken: "fixture-service"}).maybeReconcileAfterFlush(ctx, "42")
}

func TestAutomaticReconcileCanceledObservationPreservesPreviousState(t *testing.T) {
	for _, invalid := range []bool{false, true} {
		t.Run(fmt.Sprint(invalid), func(t *testing.T) {
			store, err := app.Open(filepath.Join(t.TempDir(), "state.json"))
			if err != nil {
				t.Fatal(err)
			}
			defer store.Close()
			if err := store.UpdateOperational(func(st *app.State) error {
				st.Outbox = []app.OutboxEntry{{ID: "row-one", TenantID: "42", Kind: "audit.mirror", Status: "DELIVERED", RefEventID: "event-one"}}
				return nil
			}); err != nil {
				t.Fatal(err)
			}
			peer := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
				id := "event-one"
				if invalid {
					id = "foreign-event"
				}
				json.NewEncoder(w).Encode(map[string]string{"event_id": id, "receipt_status": "PRESENT", "producer": "G"})
			}))
			defer peer.Close()
			s := &Server{Store: store, PlatformURL: peer.URL, ServiceToken: "fixture-service"}
			previous := OutboxReconcileSnapshot{PeerBaseURL: peer.URL, TenantID: "42", SampledAt: "previous-observation", At: time.Now()}
			if !invalid {
				previous.Missing = 1
			}
			s.reconcileState.set(previous)
			s.syncReconcileException("42", previous)
			before, _ := json.Marshal(store.ReadOperational().Exceptions)
			ctx, cancel := context.WithCancel(context.Background())
			defer cancel()
			old := http.DefaultClient
			http.DefaultClient = &http.Client{Transport: outboxCancelTransport(func(r *http.Request) (*http.Response, error) {
				response, err := http.DefaultTransport.RoundTrip(r)
				if err == nil {
					response.Body = &outboxCancelBody{ReadCloser: response.Body, onClose: cancel}
				}
				return response, err
			})}
			defer func() { http.DefaultClient = old }()
			s.maybeReconcileAfterFlush(ctx, "42")
			if ctx.Err() == nil {
				t.Fatal("test did not reach the cancellation boundary")
			}
			after, _ := json.Marshal(store.ReadOperational().Exceptions)
			if s.reconcileState.get().SampledAt != previous.SampledAt || string(before) != string(after) {
				t.Fatal("canceled observation changed snapshot or exceptions")
			}
		})
	}
}
