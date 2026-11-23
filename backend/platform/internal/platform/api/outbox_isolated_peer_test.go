package api_test

import (
	"net/http/httptest"
	"path/filepath"
	"testing"

	api "github.com/Tencent/WeKnora/internal/platform/api"
	app "github.com/Tencent/WeKnora/internal/platform/applications"
)

func TestOutboxFlushDeliversToIsolatedPeerStore(t *testing.T) {
	f := setup(t)
	peerStore, err := app.Open(filepath.Join(t.TempDir(), "peer.json"))
	if err != nil {
		t.Fatal(err)
	}
	peer := &api.Server{
		Store: peerStore, Client: f.client, ServiceToken: f.server.ServiceToken, SigningKey: f.server.SigningKey,
	}
	peerHost := httptest.NewServer(peer.Handler())
	defer peerHost.Close()
	f.server.PlatformURL = peerHost.URL
	f.server.PeerDeliveryURL = peerHost.URL

	id := f.session()
	f.request("demo-user", "POST", "/api/v1/agent-chat/"+id, map[string]string{"query": "SO1002需求增加到350"}, 200)
	lastAudit := f.store.Read().Audit[len(f.store.Read().Audit)-1]
	out := decode(t, f.request("demo-admin", "POST", "/api/v1/cognitive/governance/outbox/flush", map[string]any{}, 200))
	if out["delivered"].(float64) < 1 {
		t.Fatal(out)
	}
	if app.IngressReceiptForAudit(f.store.Read(), lastAudit.ID) {
		t.Fatal("primary should not hold peer ingress receipt")
	}
	if !app.IngressReceiptForAudit(peerStore.Read(), lastAudit.ID) {
		t.Fatal("peer missing ingress receipt")
	}
	rec := decode(t, f.request("demo-admin", "POST", "/api/v1/cognitive/governance/outbox/reconcile", map[string]string{"peer_base_url": peerHost.URL}, 200))
	if rec["missing"].(float64) != 0 || rec["matched"].(float64) < 1 {
		t.Fatal(rec)
	}
}