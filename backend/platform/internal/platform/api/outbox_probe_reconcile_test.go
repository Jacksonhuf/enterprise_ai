package api_test

import (
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"path/filepath"
	"strings"
	"sync/atomic"
	"testing"

	api "github.com/Tencent/WeKnora/internal/platform/api"
	app "github.com/Tencent/WeKnora/internal/platform/applications"
)

func TestInvalidPeerReceiptCannotClearReconcileException(t *testing.T) {
	t.Setenv("COGNARA_OUTBOX_RECONCILE_FAIL_READY", "1")
	f := setup(t)
	store, err := app.Open(filepath.Join(t.TempDir(), "peer.json"))
	if err != nil {
		t.Fatal(err)
	}
	defer store.Close()
	actual := (&api.Server{Store: store, ServiceToken: f.server.ServiceToken}).InternalHandler()
	var mode atomic.Int32
	peer := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.Method == "GET" && strings.HasPrefix(r.URL.Path, "/internal/v1/delivery-receipts/") {
			switch mode.Load() {
			case 1:
				w.WriteHeader(404)
				return
			case 2:
				json.NewEncoder(w).Encode(map[string]string{"event_id": "foreign-event", "receipt_status": "PRESENT", "producer": "G"})
				return
			case 3:
				json.NewEncoder(w).Encode(map[string]string{"event_id": strings.TrimPrefix(r.URL.Path, "/internal/v1/delivery-receipts/"), "receipt_status": "PRESENT", "producer": "E"})
				return
			}
		}
		actual.ServeHTTP(w, r)
	}))
	defer peer.Close()
	f.server.PlatformURL, f.server.PeerDeliveryURL = peer.URL, peer.URL
	session := f.session()
	f.request("demo-user", "POST", "/api/v1/agent-chat/"+session, map[string]string{"query": "SO1002需求增加到350"}, 200)
	f.request("demo-admin", "POST", "/api/v1/cognitive/governance/outbox/flush", map[string]any{}, 200)
	for _, tc := range []struct {
		name                          string
		mode                          int32
		missing, unreachable, matched float64
		status, readiness             string
	}{
		{"missing", 1, 1, 0, 0, "OPEN", "DEGRADED"},
		{"foreign-id", 2, 0, 1, 0, "OPEN", "DEGRADED"},
		{"wrong-producer", 3, 0, 1, 0, "OPEN", "DEGRADED"},
		{"valid-restored", 0, 0, 0, 1, "RESOLVED", "UP"},
		{"missing-again", 1, 1, 0, 0, "OPEN", "DEGRADED"},
		{"valid-again", 0, 0, 0, 1, "RESOLVED", "UP"},
	} {
		t.Run(tc.name, func(t *testing.T) {
			mode.Store(tc.mode)
			result := decode(t, f.request("demo-admin", "POST", "/api/v1/cognitive/governance/outbox/reconcile", map[string]any{}, 200))
			if result["missing"] != tc.missing || result["unreachable"] != tc.unreachable || result["matched"] != tc.matched {
				t.Fatal("reconcile misclassified untrusted receipt", result)
			}
			found := false
			for _, item := range f.store.ReadOperational().Exceptions {
				if item["id"] == "gov-outbox-delivery-reconcile" {
					found = true
					if item["status"] != tc.status {
						t.Fatal("receipt cleared exception incorrectly", item)
					}
				}
			}
			if !found {
				t.Fatal("reconcile exception missing")
			}
			ready := decode(t, f.request("", "GET", "/ready", nil, 200))
			if ready["status"] != tc.readiness {
				t.Fatal("readiness incorrectly cleared", ready)
			}
		})
	}
	if len(store.ReadOperational().Audit) != 1 {
		t.Fatal("receipt observation changed peer audit")
	}
}
