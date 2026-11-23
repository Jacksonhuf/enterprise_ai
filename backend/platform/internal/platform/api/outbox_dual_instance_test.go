package api_test

import (
	"net/http/httptest"
	"testing"

	api "github.com/Tencent/WeKnora/internal/platform/api"
)

func TestOutboxFlushDeliversToSecondInstanceSharedStore(t *testing.T) {
	f := setup(t)
	peer := &api.Server{
		Store:        f.store,
		Client:       f.client,
		ServiceToken: f.server.ServiceToken,
		SigningKey:   f.server.SigningKey,
	}
	peerHost := httptest.NewServer(peer.Handler())
	defer peerHost.Close()
	f.server.PlatformURL = peerHost.URL

	id := f.session()
	f.request("demo-user", "POST", "/api/v1/agent-chat/"+id, map[string]string{"query": "SO1002需求增加到350"}, 200)
	lastAudit := f.store.Read().Audit[len(f.store.Read().Audit)-1]
	out := decode(t, f.request("demo-admin", "POST", "/api/v1/cognitive/governance/outbox/flush", map[string]any{}, 200))
	if out["delivered"].(float64) < 1 {
		t.Fatal(out)
	}
	receiptKey := "42:audit-events:G:" + lastAudit.ID
	if _, ok := f.store.Read().Receipts[receiptKey]; !ok {
		t.Fatal("peer instance did not record ingress receipt")
	}
}