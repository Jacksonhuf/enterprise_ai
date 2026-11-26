package api

import (
	"context"
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"path/filepath"
	"sync"
	"testing"
	"time"

	app "github.com/Tencent/WeKnora/internal/platform/applications"
)

func TestOutboxMirrorWrongReceiptPersistsAndRetriesOriginalAfterReopen(t *testing.T) {
	for _, dialect := range []string{"json", "sqlite"} {
		t.Run(dialect, func(t *testing.T) {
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
			receiver, err := app.Open(filepath.Join(t.TempDir(), "receiver.json"))
			if err != nil {
				t.Fatal(err)
			}
			defer receiver.Close()
			event := app.Event{TenantID: "42", ID: "original-mirror-event", OccurredAt: app.Now(), ActorID: "demo-user", ClientID: "channel-replenishment", Action: "application.turn", ResourceID: "channel-replenishment", Outcome: "success", ExecutionID: "execution-mirror", RequestID: "turn-mirror"}
			if err := primary.UpdateOperational(func(st *app.State) error {
				st.Audit = append(st.Audit, event)
				app.EnqueueAuditMirror(st, event, "/internal/v1/audit-events")
				return nil
			}); err != nil {
				t.Fatal(err)
			}
			peer := (&Server{Store: receiver, ServiceToken: "fixture-service"}).InternalHandler()
			var mu sync.Mutex
			var keys, statuses []string
			host := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
				recorded := httptest.NewRecorder()
				peer.ServeHTTP(recorded, r)
				var receipt map[string]any
				if err := json.Unmarshal(recorded.Body.Bytes(), &receipt); err != nil {
					t.Error(err)
				}
				mu.Lock()
				first := len(keys) == 0
				keys = append(keys, r.Header.Get("Idempotency-Key"))
				status, _ := receipt["receipt_status"].(string)
				statuses = append(statuses, status)
				mu.Unlock()
				w.WriteHeader(recorded.Code)
				if first {
					// The actual receiver accepted it, but its acknowledgement is wrong.
					json.NewEncoder(w).Encode(map[string]string{"event_id": "foreign-event", "receipt_status": "ACCEPTED"})
				} else {
					w.Write(recorded.Body.Bytes())
				}
			}))
			defer host.Close()
			sender := &Server{Store: primary, PlatformURL: host.URL, ServiceToken: "fixture-service"}
			if n, err := sender.runOutboxFlush(context.Background()); err != nil || n != 0 {
				t.Fatalf("wrong receipt confirmed: %d %v", n, err)
			}
			before := primary.ReadOperational().Outbox[0]
			if before.Status != "PENDING" || before.Attempts != 1 || before.RefEventID != event.ID || before.NextAttemptAt == "" {
				t.Fatal("failure state/identity not preserved")
			}
			if err := primary.Close(); err != nil {
				t.Fatal(err)
			}
			reopened, err := open()
			if err != nil {
				t.Fatal(err)
			}
			primary = reopened
			after := primary.ReadOperational().Outbox[0]
			if after.ID != before.ID || after.Status != "PENDING" || after.Attempts != 1 || after.RefEventID != event.ID || after.NextAttemptAt != before.NextAttemptAt {
				t.Fatal("reopen changed durable retry state")
			}
			// Test-only time advancement; no production retry-reset endpoint is added.
			if err := primary.UpdateOperational(func(st *app.State) error {
				st.Outbox[0].NextAttemptAt = time.Now().Add(-time.Second).UTC().Format(time.RFC3339Nano)
				return nil
			}); err != nil {
				t.Fatal(err)
			}
			sender = &Server{Store: primary, PlatformURL: host.URL, ServiceToken: "fixture-service"}
			if n, err := sender.runOutboxFlush(context.Background()); err != nil || n != 1 {
				t.Fatalf("original retry not confirmed: %d %v", n, err)
			}
			if primary.ReadOperational().Outbox[0].Status != "DELIVERED" {
				t.Fatal("valid duplicate receipt not committed")
			}
			if got := receiver.ReadOperational().Audit; len(got) != 1 || got[0].ID != event.ID {
				t.Fatal("receiver did not deduplicate original event")
			}
			if len(primary.ReadOperational().Audit) != 1 {
				t.Fatal("sender audit unexpectedly recreated")
			}
			mu.Lock()
			defer mu.Unlock()
			if len(keys) != 2 || keys[0] != event.ID || keys[1] != event.ID || statuses[0] != "ACCEPTED" || statuses[1] != "DUPLICATE" {
				t.Fatal("retry changed identity or receipt semantics")
			}
		})
	}
}
