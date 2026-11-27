package api_test

import (
	"context"
	"net/http/httptest"
	"testing"
	"time"

	api "github.com/Tencent/WeKnora/internal/platform/api"
)

func TestOutboxWorkerFlushesPendingMirror(t *testing.T) {
	f := setup(t)
	peer := &api.Server{Store: f.store, Client: f.client, ServiceToken: f.server.ServiceToken, SigningKey: f.server.SigningKey}
	peerHost := httptest.NewServer(peer.Handler())
	defer peerHost.Close()
	f.server.PlatformURL = peerHost.URL

	id := f.session()
	f.request("demo-user", "POST", "/api/v1/agent-chat/"+id, map[string]string{"query": "SO1002需求增加到350"}, 200)
	if f.store.Read().Outbox[0].Status != "PENDING" {
		t.Fatal("expected pending outbox before worker")
	}
	ctx, cancel := context.WithCancel(context.Background())
	workerDone := f.server.StartOutboxWorker(ctx, 25*time.Millisecond)
	defer func() { cancel(); <-workerDone }()
	deadline := time.Now().Add(2 * time.Second)
	for time.Now().Before(deadline) {
		done := true
		for _, row := range f.store.Read().Outbox {
			if row.Status == "PENDING" {
				done = false
				break
			}
		}
		if done {
			return
		}
		time.Sleep(30 * time.Millisecond)
	}
	t.Fatal("worker did not deliver outbox in time", f.store.Read().Outbox)
}
