package api_test

import (
	"bytes"
	"encoding/json"
	"io"
	"net/http"
	"net/http/httptest"
	"path/filepath"
	"strings"
	"testing"

	api "github.com/Tencent/WeKnora/internal/platform/api"
	app "github.com/Tencent/WeKnora/internal/platform/applications"
)

func TestOutboxMetricsAfterFlush(t *testing.T) {
	f := setup(t)
	peerStore, err := app.Open(filepath.Join(t.TempDir(), "peer.json"))
	if err != nil {
		t.Fatal(err)
	}
	peer := &api.Server{Store: peerStore, ServiceToken: f.server.ServiceToken, SigningKey: f.server.SigningKey}
	peerHost := httptest.NewServer(peer.Handler())
	defer peerHost.Close()
	f.server.PlatformURL = peerHost.URL

	id := f.session()
	f.request("demo-user", "POST", "/api/v1/agent-chat/"+id, map[string]string{"query": "SO1002需求增加到350"}, 200)
	f.request("demo-admin", "POST", "/api/v1/cognitive/governance/outbox/flush", map[string]any{}, 200)

	req, _ := http.NewRequest("GET", f.host.URL+"/internal/v1/outbox-metrics", nil)
	req.Header.Set("Authorization", "Bearer "+f.server.ServiceToken)
	resp, err := http.DefaultClient.Do(req)
	if err != nil {
		t.Fatal(err)
	}
	defer resp.Body.Close()
	metrics := decode(t, mustReadBody(resp))
	if metrics["outbox_delivered"].(float64) < 1 {
		t.Fatal(metrics)
	}
	if metrics["ingress_receipts_g"].(float64) != 0 {
		t.Fatalf("primary ingress receipts want 0 got %v", metrics)
	}
}

func TestOutboxMetricsPrometheusText(t *testing.T) {
	f := setup(t)
	id := f.session()
	f.request("demo-user", "POST", "/api/v1/agent-chat/"+id, map[string]string{"query": "SO1002需求增加到350"}, 200)
	req, _ := http.NewRequest("GET", f.host.URL+"/internal/v1/outbox-metrics?format=prometheus", nil)
	req.Header.Set("Authorization", "Bearer "+f.server.ServiceToken)
	resp, err := http.DefaultClient.Do(req)
	if err != nil {
		t.Fatal(err)
	}
	defer resp.Body.Close()
	body, _ := io.ReadAll(resp.Body)
	if resp.Header.Get("Content-Type") == "" || !strings.Contains(string(body), "cognara_outbox_pending") {
		t.Fatalf("%s %s", resp.Header.Get("Content-Type"), body)
	}
}

func TestProducerGMirrorDedupOnIsolatedPeer(t *testing.T) {
	f := setup(t)
	peerStore, err := app.Open(filepath.Join(t.TempDir(), "peer.json"))
	if err != nil {
		t.Fatal(err)
	}
	peer := &api.Server{Store: peerStore, ServiceToken: f.server.ServiceToken, SigningKey: f.server.SigningKey}
	peerHost := httptest.NewServer(peer.Handler())
	defer peerHost.Close()

	id := f.session()
	f.request("demo-user", "POST", "/api/v1/agent-chat/"+id, map[string]string{"query": "SO1002需求增加到350"}, 200)
	lastAudit := f.store.Read().Audit[len(f.store.Read().Audit)-1]

	beforeAudit := len(peerStore.Read().Audit)
	body := app.BuildAuditMirrorInboundEvent(lastAudit)
	raw, _ := json.Marshal(body)
	postMirror := func() map[string]any {
		req, _ := http.NewRequest("POST", peerHost.URL+"/internal/v1/audit-events", bytes.NewReader(raw))
		req.Header.Set("Authorization", "Bearer "+f.server.ServiceToken)
		req.Header.Set("Idempotency-Key", lastAudit.ID)
		req.Header.Set("Content-Type", "application/json")
		resp, err := http.DefaultClient.Do(req)
		if err != nil {
			t.Fatal(err)
		}
		defer resp.Body.Close()
		out, _ := io.ReadAll(resp.Body)
		if resp.StatusCode != 200 {
			t.Fatalf("status %d: %s", resp.StatusCode, out)
		}
		return decode(t, out)
	}
	if postMirror()["receipt_status"] != "ACCEPTED" {
		t.Fatal("first mirror not accepted")
	}
	if postMirror()["receipt_status"] != "DUPLICATE" {
		t.Fatal("second mirror not duplicate")
	}
	if len(peerStore.Read().Audit) != beforeAudit+1 {
		t.Fatalf("peer audit rows=%d want %d", len(peerStore.Read().Audit), beforeAudit+1)
	}
}

func mustReadBody(resp *http.Response) []byte {
	b, err := io.ReadAll(resp.Body)
	if err != nil {
		panic(err)
	}
	return b
}