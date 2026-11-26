package api_test

import (
	"encoding/json"
	"fmt"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"testing"
	"time"
)

func TestFGDEEventWorkerDrainsBacklogInBoundedBatches(t *testing.T) {
	if os.Getenv("COGNARA_REQUIRE_FG_DE_TESTS") != "1" {
		t.Skip("real bounded event worker")
	}
	t.Setenv("DE_FG_EVENT_OUTBOX_INTERVAL_SEC", "1")
	t.Setenv("DE_FG_EVENT_OUTBOX_BATCH_SIZE", "1")
	f := setup(t)
	times := make(chan time.Time, 10)
	receiver := f.server.InternalHandler()
	host := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.Method == "POST" && r.URL.Path == "/internal/v1/usage-events" {
			times <- time.Now()
		}
		receiver.ServeHTTP(w, r)
	}))
	defer host.Close()
	data := t.TempDir()
	var records []byte
	for i := 0; i < 3; i++ {
		records = append(records, []byte(fmt.Sprintf(`{"outbox_id":"batch-record-%d","kind":"usage-events","headers":{},"event":{"event_id":"batch-usage-%d","occurred_at":"2026-11-26T00:00:00Z","producer":"E","tenant_id":"42","capability":"svc-1","count":1,"unit":"CALL"},"attempts":0,"next_at":0}`+"\n", i, i))...)
	}
	if err := os.WriteFile(filepath.Join(data, "fg_event_outbox.jsonl"), records, 0600); err != nil {
		t.Fatal(err)
	}
	base, stop := startFgAPI(t, f.client.ServiceToken, host.URL, data, "rules")
	defer stop()
	deadline := time.Now().Add(8 * time.Second)
	for time.Now().Before(deadline) {
		response, err := http.Get(base + "/healthz")
		if err != nil {
			t.Fatal(err)
		}
		var health map[string]any
		err = json.NewDecoder(response.Body).Decode(&health)
		response.Body.Close()
		if err != nil {
			t.Fatal(err)
		}
		if health["outbox_total"] == float64(0) && len(f.store.Read().Usage) == 3 {
			first, second, third := <-times, <-times, <-times
			if second.Sub(first) < 900*time.Millisecond || third.Sub(second) < 900*time.Millisecond {
				t.Fatal("multiple callbacks consumed in a single configured one-event tick")
			}
			for i, event := range f.store.Read().Usage {
				if event["event_id"] != fmt.Sprintf("batch-usage-%d", i) {
					t.Fatal("event order/identity changed")
				}
			}
			return
		}
		time.Sleep(50 * time.Millisecond)
	}
	t.Fatal("bounded background batches did not drain the original backlog")
}
