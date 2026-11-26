package api

import (
	"context"
	"io"
	"net/http"
	"net/http/httptest"
	"path/filepath"
	"strings"
	"sync/atomic"
	"testing"

	app "github.com/Tencent/WeKnora/internal/platform/applications"
)

func TestPeerReceiptProbeBindsEventProducerAndSingleResponse(t *testing.T) {
	valid := `{"event_id":"original-event","receipt_status":"PRESENT","producer":"G"}`
	for _, tc := range []struct {
		name             string
		status           int
		body             string
		present, invalid bool
	}{
		{"present", 200, valid, true, false},
		{"reordered", 200, " \n{\"producer\":\"G\",\"receipt_status\":\"PRESENT\",\"event_id\":\"original-event\"}\n", true, false},
		{"missing", 404, "", false, false},
		{"foreign-id", 200, `{"event_id":"foreign","receipt_status":"PRESENT","producer":"G"}`, false, true},
		{"missing-id", 200, `{"receipt_status":"PRESENT","producer":"G"}`, false, true},
		{"null-id", 200, `{"event_id":null,"receipt_status":"PRESENT","producer":"G"}`, false, true},
		{"number-id", 200, `{"event_id":1,"receipt_status":"PRESENT","producer":"G"}`, false, true},
		{"wrong-producer", 200, `{"event_id":"original-event","receipt_status":"PRESENT","producer":"E"}`, false, true},
		{"missing-producer", 200, `{"event_id":"original-event","receipt_status":"PRESENT"}`, false, true},
		{"null-producer", 200, `{"event_id":"original-event","receipt_status":"PRESENT","producer":null}`, false, true},
		{"number-producer", 200, `{"event_id":"original-event","receipt_status":"PRESENT","producer":1}`, false, true},
		{"missing-status", 200, `{"event_id":"original-event","producer":"G"}`, false, true},
		{"null-status", 200, `{"event_id":"original-event","receipt_status":null,"producer":"G"}`, false, true},
		{"number-status", 200, `{"event_id":"original-event","receipt_status":1,"producer":"G"}`, false, true},
		{"wrong-status", 200, `{"event_id":"original-event","receipt_status":"ACCEPTED","producer":"G"}`, false, true},
		{"fake-missing", 200, `{"event_id":"original-event","receipt_status":"MISSING","producer":"G"}`, false, true},
		{"extra-field", 200, `{"event_id":"original-event","receipt_status":"PRESENT","producer":"G","extra":"private-peer-body"}`, false, true},
		{"duplicate-id", 200, `{"event_id":"foreign","event_id":"original-event","receipt_status":"PRESENT","producer":"G"}`, false, true},
		{"duplicate-producer", 200, `{"event_id":"original-event","receipt_status":"PRESENT","producer":"E","producer":"G"}`, false, true},
		{"duplicate-status", 200, `{"event_id":"original-event","receipt_status":"MISSING","receipt_status":"PRESENT","producer":"G"}`, false, true},
		{"trailing-value", 200, valid + `{}`, false, true},
		{"trailing-garbage", 200, valid + "private-peer-body", false, true},
		{"array", 200, "[" + valid + "]", false, true},
		{"null", 200, "null", false, true},
		{"empty", 200, "", false, true},
		{"created", 201, valid, false, true},
		{"queued", 202, valid, false, true},
		{"no-content", 204, "", false, true},
		{"forbidden", 403, "private-peer-body", false, true},
		{"error", 500, "private-peer-body", false, true},
		{"exact-limit", 200, valid + strings.Repeat(" ", (1<<20)-len(valid)), true, false},
		{"over-limit", 200, valid + strings.Repeat(" ", (1<<20)-len(valid)+1), false, true},
		{"truncated-prefix", 200, valid + strings.Repeat(" ", (1<<20)-len(valid)) + "x", false, true},
	} {
		t.Run(tc.name, func(t *testing.T) {
			peer := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
				if r.Header.Get("Authorization") != "Bearer fixture-service" {
					t.Error("service identity changed")
				}
				w.WriteHeader(tc.status)
				io.WriteString(w, tc.body)
			}))
			defer peer.Close()
			s := &Server{ServiceToken: "fixture-service"}
			present, err := s.probePeerReceipt(context.Background(), peer.URL, "original-event")
			if present != tc.present || (err != nil) != tc.invalid {
				t.Fatalf("present=%v err=%v", present, err)
			}
			if err != nil && strings.Contains(err.Error(), "private-peer-body") {
				t.Fatal("peer content leaked")
			}
		})
	}
}

func TestPeerReceiptProbeDoesNotFollowRedirect(t *testing.T) {
	var calls atomic.Int32
	target := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		calls.Add(1)
		io.WriteString(w, `{"event_id":"original-event","receipt_status":"PRESENT","producer":"G"}`)
	}))
	defer target.Close()
	peer := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		http.Redirect(w, r, target.URL, http.StatusTemporaryRedirect)
	}))
	defer peer.Close()
	s := &Server{ServiceToken: "fixture-service"}
	if present, err := s.probePeerReceipt(context.Background(), peer.URL, "original-event"); present || err == nil {
		t.Fatal("redirect became a receipt match")
	}
	if calls.Load() != 0 {
		t.Fatal("probe forwarded service request to redirect target")
	}
}

func TestReconcileGapReopensResolvedButPreservesAcknowledgement(t *testing.T) {
	for _, status := range []string{"OPEN", "ACKNOWLEDGED", "RESOLVED"} {
		t.Run(status, func(t *testing.T) {
			store, err := app.Open(filepath.Join(t.TempDir(), "state.json"))
			if err != nil {
				t.Fatal(err)
			}
			defer store.Close()
			if err := store.UpdateOperational(func(st *app.State) error {
				st.Exceptions = []map[string]any{
					{"id": reconcileExceptionID, "tenant_id": "42", "status": status, "revision": "original-revision", "occurred_at": "original-time"},
					{"id": reconcileExceptionID, "tenant_id": "43", "status": "RESOLVED", "revision": "foreign-revision"},
				}
				return nil
			}); err != nil {
				t.Fatal(err)
			}
			snap := OutboxReconcileSnapshot{Missing: 1, SampledAt: "2026-11-27T00:00:00Z", PeerBaseURL: "http://peer.invalid"}
			(&Server{Store: store}).syncReconcileException("42", snap)
			items := store.ReadOperational().Exceptions
			if len(items) != 2 || items[1]["revision"] != "foreign-revision" || items[1]["status"] != "RESOLVED" {
				t.Fatal("exception update crossed tenant or duplicated rows")
			}
			if status == "ACKNOWLEDGED" {
				if items[0]["status"] != status || items[0]["revision"] != "original-revision" {
					t.Fatal("manual acknowledgement was overwritten")
				}
			} else {
				if items[0]["status"] != "OPEN" || items[0]["revision"] == "original-revision" {
					t.Fatal("gap did not become current open exception")
				}
				if status == "RESOLVED" && items[0]["occurred_at"] != snap.SampledAt {
					t.Fatal("new gap occurrence was not recorded")
				}
			}
		})
	}
}
