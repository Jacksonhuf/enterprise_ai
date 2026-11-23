package api_test

import (
	"net/http/httptest"
	"path/filepath"
	"testing"

	app "github.com/Tencent/WeKnora/internal/platform/applications"

	api "github.com/Tencent/WeKnora/internal/platform/api"
)

func TestReconcileGapOpensGovernanceException(t *testing.T) {
	f := setup(t)
	peerStore, err := app.Open(filepath.Join(t.TempDir(), "peer.json"))
	if err != nil {
		t.Fatal(err)
	}
	peer := &api.Server{Store: peerStore, Client: f.client, ServiceToken: f.server.ServiceToken, SigningKey: f.server.SigningKey}
	peerHost := httptest.NewServer(peer.Handler())
	defer peerHost.Close()
	f.server.PlatformURL = peerHost.URL
	f.server.PeerDeliveryURL = peerHost.URL

	id := f.session()
	f.request("demo-user", "POST", "/api/v1/agent-chat/"+id, map[string]string{"query": "SO1002需求增加到350"}, 200)
	lastAudit := f.store.Read().Audit[len(f.store.Read().Audit)-1]
	f.request("demo-admin", "POST", "/api/v1/cognitive/governance/outbox/flush", map[string]any{}, 200)

	receiptKey := "42:audit-events:G:" + lastAudit.ID
	_ = peerStore.UpdateOperational(func(st *app.State) error {
		delete(st.Receipts, receiptKey)
		return nil
	})

	rec := decode(t, f.request("demo-admin", "POST", "/api/v1/cognitive/governance/outbox/reconcile", map[string]string{"peer_base_url": peerHost.URL}, 200))
	if rec["missing"].(float64) < 1 {
		t.Fatal(rec)
	}
	list := decode(t, f.request("demo-admin", "GET", "/api/v1/cognitive/governance/exceptions?status=OPEN", nil, 200))
	var found bool
	for _, raw := range list["items"].([]any) {
		item := raw.(map[string]any)
		if item["id"] == "gov-outbox-delivery-reconcile" {
			found = true
			if item["code"] != "DELIVERY_RECEIPT_GAP" {
				t.Fatal(item)
			}
			break
		}
	}
	if !found {
		t.Fatal(list)
	}

	decode(t, f.request("demo-admin", "POST", "/api/v1/cognitive/governance/outbox/reconcile", map[string]string{"peer_base_url": peerHost.URL}, 200))
	_ = peerStore.UpdateOperational(func(st *app.State) error {
		st.Receipts[receiptKey] = "restored"
		return nil
	})
	decode(t, f.request("demo-admin", "POST", "/api/v1/cognitive/governance/outbox/reconcile", map[string]string{"peer_base_url": peerHost.URL}, 200))
	for _, raw := range decode(t, f.request("demo-admin", "GET", "/api/v1/cognitive/governance/exceptions", nil, 200))["items"].([]any) {
		item := raw.(map[string]any)
		if item["id"] == "gov-outbox-delivery-reconcile" && item["status"] == "OPEN" {
			t.Fatal("exception should resolve after receipts recover")
		}
	}
}