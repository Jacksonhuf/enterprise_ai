package api_test

import (
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"net/http/httptest"
	"strings"
	"sync"
	"sync/atomic"
	"testing"
	"time"

	app "github.com/Tencent/WeKnora/internal/platform/applications"
)

func seedReconcileSnapshotRows(t *testing.T, f *fixture, rows ...app.OutboxEntry) {
	t.Helper()
	if err := f.store.UpdateOperational(func(st *app.State) error {
		st.Outbox = rows
		return nil
	}); err != nil {
		t.Fatal(err)
	}
}

func TestReconcileSummaryAndItemsShareOnePeerObservation(t *testing.T) {
	for _, tc := range []struct {
		name, peer                    string
		matched, missing, unreachable float64
	}{
		{"present-then-missing", "PRESENT", 1, 0, 0},
		{"missing-then-present", "MISSING", 0, 1, 0},
		{"invalid-then-present", "UNREACHABLE", 0, 0, 1},
	} {
		t.Run(tc.name, func(t *testing.T) {
			f := setup(t)
			seedReconcileSnapshotRows(t, f, app.OutboxEntry{ID: "row-one", TenantID: "42", Kind: "audit.mirror", Status: "DELIVERED", RefEventID: "event-one"})
			var calls atomic.Int32
			peer := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
				if r.Header.Get("Authorization") != "Bearer "+f.server.ServiceToken {
					t.Error("service identity changed")
				}
				n := calls.Add(1)
				if (n == 1 && tc.peer == "MISSING") || (n > 1 && tc.peer == "PRESENT") {
					w.WriteHeader(http.StatusNotFound)
					return
				}
				id := "event-one"
				if n == 1 && tc.peer == "UNREACHABLE" {
					id = "foreign-event"
				}
				json.NewEncoder(w).Encode(map[string]string{"event_id": id, "receipt_status": "PRESENT", "producer": "G"})
			}))
			defer peer.Close()
			f.server.PeerDeliveryURL = peer.URL
			result := decode(t, f.request("demo-admin", "POST", "/api/v1/cognitive/governance/outbox/reconcile", map[string]any{}, 200))
			if calls.Load() != 1 {
				t.Fatal("one row was probed more than once")
			}
			if result["checked"] != float64(1) || result["matched"] != tc.matched || result["missing"] != tc.missing || result["unreachable"] != tc.unreachable {
				t.Fatal("summary changed its observation", result)
			}
			items := result["items"].([]any)
			if len(items) != 1 || items[0].(map[string]any)["peer_receipt"] != tc.peer {
				t.Fatal("item disagrees with its summary", result)
			}
			if result["reconcile_alert"] != (tc.peer != "PRESENT") {
				t.Fatal("alert disagrees with observed receipt", result)
			}
		})
	}
}

func TestReconcileSnapshotFiltersRowsAndCountsEachEligibleRowOnce(t *testing.T) {
	f := setup(t)
	seedReconcileSnapshotRows(t, f,
		app.OutboxEntry{ID: "present", TenantID: "42", Kind: "audit.mirror", Status: "DELIVERED", RefEventID: "event-present"},
		app.OutboxEntry{ID: "missing", TenantID: "42", Kind: "audit.mirror", Status: "DELIVERED", RefEventID: "event-missing"},
		app.OutboxEntry{ID: "pending", TenantID: "42", Kind: "audit.mirror", Status: "PENDING", RefEventID: "event-pending"},
		app.OutboxEntry{ID: "no-reference", TenantID: "42", Kind: "audit.mirror", Status: "DELIVERED"},
		app.OutboxEntry{ID: "foreign", TenantID: "43", Kind: "audit.mirror", Status: "DELIVERED", RefEventID: "event-foreign"},
		app.OutboxEntry{ID: "other-kind", TenantID: "42", Kind: "other", Status: "DELIVERED", RefEventID: "event-other"},
	)
	var mu sync.Mutex
	queries := map[string]int{}
	peer := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		id := strings.TrimPrefix(r.URL.Path, "/internal/v1/delivery-receipts/")
		mu.Lock()
		queries[id]++
		mu.Unlock()
		if id == "event-missing" {
			w.WriteHeader(http.StatusNotFound)
			return
		}
		json.NewEncoder(w).Encode(map[string]string{"event_id": id, "receipt_status": "PRESENT", "producer": "G"})
	}))
	defer peer.Close()
	f.server.PeerDeliveryURL = peer.URL
	result := decode(t, f.request("demo-admin", "POST", "/api/v1/cognitive/governance/outbox/reconcile", map[string]any{}, 200))
	if result["checked"] != float64(2) || result["matched"] != float64(1) || result["missing"] != float64(1) || result["unreachable"] != float64(0) {
		t.Fatal("wrong filtered summary", result)
	}
	states := map[string]string{}
	for _, raw := range result["items"].([]any) {
		item := raw.(map[string]any)
		states[item["outbox_id"].(string)] = item["peer_receipt"].(string)
	}
	if len(states) != 4 || states["present"] != "PRESENT" || states["missing"] != "MISSING" || states["pending"] != "SKIPPED" || states["no-reference"] != "SKIPPED" {
		t.Fatal("wrong filtered items", states)
	}
	mu.Lock()
	defer mu.Unlock()
	if len(queries) != 2 || queries["event-present"] != 1 || queries["event-missing"] != 1 {
		t.Fatal("skipped/foreign rows probed or eligible rows duplicated", queries)
	}
}

func TestReconcileConcurrentArrivalWaitsForNextLocalSnapshot(t *testing.T) {
	f := setup(t)
	seedReconcileSnapshotRows(t, f, app.OutboxEntry{ID: "row-one", TenantID: "42", Kind: "audit.mirror", Status: "DELIVERED", RefEventID: "event-one"})
	entered, release := make(chan struct{}), make(chan struct{})
	var once, releaseOnce sync.Once
	unblock := func() { releaseOnce.Do(func() { close(release) }) }
	defer unblock()
	var calls atomic.Int32
	peer := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		calls.Add(1)
		once.Do(func() {
			close(entered)
			<-release
		})
		id := strings.TrimPrefix(r.URL.Path, "/internal/v1/delivery-receipts/")
		json.NewEncoder(w).Encode(map[string]string{"event_id": id, "receipt_status": "PRESENT", "producer": "G"})
	}))
	defer func() { unblock(); peer.Close() }()
	f.server.PeerDeliveryURL = peer.URL
	type outcome struct {
		body []byte
		err  error
	}
	done := make(chan outcome, 1)
	req, _ := http.NewRequest("POST", f.host.URL+"/api/v1/cognitive/governance/outbox/reconcile", strings.NewReader("{}"))
	req.Header.Set("Authorization", "Bearer demo-admin")
	go func() {
		response, err := (&http.Client{Timeout: 5 * time.Second}).Do(req)
		if err != nil {
			done <- outcome{err: err}
			return
		}
		defer response.Body.Close()
		body, err := io.ReadAll(response.Body)
		if response.StatusCode != 200 && err == nil {
			err = fmt.Errorf("unexpected status %d", response.StatusCode)
		}
		done <- outcome{body: body, err: err}
	}()
	select {
	case <-entered:
	case <-time.After(2 * time.Second):
		t.Fatal("first probe did not start")
	}
	if err := f.store.UpdateOperational(func(st *app.State) error {
		st.Outbox = append(st.Outbox, app.OutboxEntry{ID: "row-two", TenantID: "42", Kind: "audit.mirror", Status: "DELIVERED", RefEventID: "event-two"})
		return nil
	}); err != nil {
		t.Fatal(err)
	}
	unblock()
	var first map[string]any
	select {
	case result := <-done:
		if result.err != nil {
			t.Fatal(result.err)
		}
		first = decode(t, result.body)
	case <-time.After(5 * time.Second):
		t.Fatal("reconcile did not finish")
	}
	if first["checked"] != float64(1) || first["matched"] != float64(1) || len(first["items"].([]any)) != 1 || calls.Load() != 1 {
		t.Fatal("concurrent arrival leaked into the first snapshot", first)
	}
	second := decode(t, f.request("demo-admin", "POST", "/api/v1/cognitive/governance/outbox/reconcile", map[string]any{}, 200))
	if second["checked"] != float64(2) || second["matched"] != float64(2) || len(second["items"].([]any)) != 2 || calls.Load() != 3 {
		t.Fatal("next snapshot did not include the arrival exactly once", second)
	}
}
