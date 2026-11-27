package api_test

import (
	"context"
	"net/http/httptest"
	"path/filepath"
	"testing"
	"time"

	api "github.com/Tencent/WeKnora/internal/platform/api"
	app "github.com/Tencent/WeKnora/internal/platform/applications"
)

func TestGovernanceOutboxShowsReconcileAfterFlush(t *testing.T) {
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
	f.request("demo-admin", "POST", "/api/v1/cognitive/governance/outbox/flush", map[string]any{}, 200)
	out := decode(t, f.request("demo-admin", "GET", "/api/v1/cognitive/governance/outbox", nil, 200))
	dr, ok := out["delivery_reconcile"].(map[string]any)
	if !ok || dr["reconcile_alert"] != false {
		t.Fatal(out)
	}
}

func TestOutboxWorkerUpdatesReconcileSnapshot(t *testing.T) {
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
	ctx, cancel := context.WithCancel(context.Background())
	workerDone := f.server.StartOutboxWorker(ctx, 30*time.Millisecond)
	defer func() { cancel(); <-workerDone }()
	deadline := time.Now().Add(3 * time.Second)
	for time.Now().Before(deadline) {
		out := decode(t, f.request("demo-admin", "GET", "/api/v1/cognitive/governance/outbox", nil, 200))
		if dr, ok := out["delivery_reconcile"].(map[string]any); ok && dr["matched"].(float64) >= 1 {
			rt := decode(t, f.request("demo-user", "GET", "/api/v1/cognitive/runtime-status", nil, 200))
			obs := rt["observability"].(map[string]any)
			worker := obs["outbox_worker"].(map[string]any)
			if worker["last_tick_delivered"].(float64) >= 1 {
				return
			}
		}
		time.Sleep(40 * time.Millisecond)
	}
	t.Fatal("worker did not record reconcile snapshot")
}
