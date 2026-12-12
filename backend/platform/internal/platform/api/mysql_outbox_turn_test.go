package api_test

import (
	"context"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"

	api "github.com/Tencent/WeKnora/internal/platform/api"
	app "github.com/Tencent/WeKnora/internal/platform/applications"
	"github.com/Tencent/WeKnora/internal/platform/testsupport"
)

func mysqlSchema9Fixture(t *testing.T) (*fixture, *app.Store, string) {
	t.Helper()
	if os.Getenv("COGNARA_REQUIRE_MYSQL_TESTS") != "1" {
		t.Skip("MySQL gated")
	}
	dsn := testsupport.MySQLDSN(t)
	if err := app.PrepareSchema9IntegrationDB(context.Background(), dsn); err != nil {
		t.Fatal(err)
	}
	store, err := app.OpenMySQL(dsn)
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { _ = store.Close() })
	f := setup(t)
	f.store = store
	f.server.Store = store
	// OpenMySQL re-seeds the published default model; keep these turn/outbox
	// harnesses on the deterministic validation-only chat branch.
	forceValidationOnlyModel(t, f)
	return f, store, dsn
}

func TestTurnPersistCreatesAuditOutboxMySQLSchema9(t *testing.T) {
	f, _, _ := mysqlSchema9Fixture(t)
	before := f.store.Read()
	id := f.session()
	f.request("demo-user", "POST", "/api/v1/agent-chat/"+id, map[string]string{"query": "SO1002需求增加到350"}, 200)
	after := f.store.Read()
	if len(after.Sessions[id].Messages) < 2 {
		t.Fatal("turn not persisted")
	}
	if len(after.Audit) <= len(before.Audit) {
		t.Fatal("audit not committed with turn")
	}
	last := after.Audit[len(after.Audit)-1]
	if last.Action != "application.turn" || last.Outcome != "success" {
		t.Fatal(last)
	}
	if len(after.Outbox) <= len(before.Outbox) {
		t.Fatalf("outbox entries before=%d after=%d", len(before.Outbox), len(after.Outbox))
	}
	ob := after.Outbox[len(after.Outbox)-1]
	if ob.Status != "PENDING" || ob.RefEventID != last.ID || !strings.Contains(ob.TargetPath, "audit-events") {
		t.Fatal(ob)
	}
}

// TestMySQLTurnCoCommitOutboxWorkerE2E exercises HTTP turn → schema9 audit/outbox co-commit → background worker → peer mirror (R13 v1.124).
func TestMySQLTurnCoCommitOutboxWorkerE2E(t *testing.T) {
	f, _, _ := mysqlSchema9Fixture(t)
	peerStore, err := app.Open(filepath.Join(t.TempDir(), "peer-ingest.json"))
	if err != nil {
		t.Fatal(err)
	}
	peer := &api.Server{Store: peerStore, Client: f.client, ServiceToken: f.server.ServiceToken, SigningKey: f.server.SigningKey}
	peerHost := httptest.NewServer(peer.Handler())
	t.Cleanup(peerHost.Close)
	f.server.PlatformURL = peerHost.URL
	f.server.PeerDeliveryURL = peerHost.URL

	ctx, cancel := context.WithCancel(context.Background())
	workerDone := f.server.StartOutboxWorker(ctx, 25*time.Millisecond)
	t.Cleanup(func() { cancel(); <-workerDone })

	id := f.session()
	f.request("demo-user", "POST", "/api/v1/agent-chat/"+id, map[string]string{"query": "SO1002需求增加到350"}, 200)
	st := f.store.Read()
	if len(st.Outbox) == 0 || st.Outbox[len(st.Outbox)-1].Status != "PENDING" {
		t.Fatal("expected pending outbox after co-committed turn", st.Outbox)
	}
	eventID := st.Outbox[len(st.Outbox)-1].RefEventID

	deadline := time.Now().Add(5 * time.Second)
	for time.Now().Before(deadline) {
		st = f.store.Read()
		ok := false
		for _, row := range st.Outbox {
			if row.RefEventID == eventID && row.Status == "DELIVERED" {
				ok = true
				break
			}
		}
		if ok && len(peerStore.Read().Audit) > 0 {
			return
		}
		time.Sleep(40 * time.Millisecond)
	}
	t.Fatal("worker did not deliver mysql co-commit outbox", f.store.Read().Outbox, peerStore.Read().Audit)
}

// TestMySQLOutboxFlushPreservesFutureBackoff verifies operational flush commits
// do not treat planner-skipped (not-due) rows as missing-audit and inflate Attempts.
func TestMySQLOutboxFlushPreservesFutureBackoff(t *testing.T) {
	f, _, _ := mysqlSchema9Fixture(t)
	peerStore, err := app.Open(filepath.Join(t.TempDir(), "peer-backoff.json"))
	if err != nil {
		t.Fatal(err)
	}
	peer := &api.Server{Store: peerStore, Client: f.client, ServiceToken: f.server.ServiceToken, SigningKey: f.server.SigningKey}
	peerHost := httptest.NewServer(peer.Handler())
	t.Cleanup(peerHost.Close)
	f.server.PlatformURL = peerHost.URL
	f.server.PeerDeliveryURL = peerHost.URL

	id := f.session()
	f.request("demo-user", "POST", "/api/v1/agent-chat/"+id, map[string]string{"query": "SO1002需求增加到350"}, 200)
	future := time.Now().Add(45 * time.Second).UTC().Format(time.RFC3339Nano)
	if err := f.store.UpdateOperational(func(st *app.State) error {
		for i := range st.Outbox {
			if st.Outbox[i].Status != "PENDING" {
				continue
			}
			st.Outbox[i].Attempts = 1
			st.Outbox[i].NextAttemptAt = future
		}
		return nil
	}); err != nil {
		t.Fatal(err)
	}
	before := f.store.Read().Outbox
	if len(before) == 0 || before[len(before)-1].Attempts != 1 || before[len(before)-1].NextAttemptAt != future {
		t.Fatal("backoff seed missing", before)
	}
	for i := 0; i < 8; i++ {
		f.request("demo-admin", "POST", "/api/v1/cognitive/governance/outbox/flush", map[string]any{}, 200)
	}
	after := f.store.Read().Outbox
	last := after[len(after)-1]
	if last.Status != "PENDING" || last.Attempts != 1 || last.NextAttemptAt != future {
		t.Fatal("not-due outbox mutated by operational flush", last)
	}
	if len(peerStore.Read().Audit) != 0 {
		t.Fatal("not-due outbox was delivered")
	}
}

// TestMySQLTurnCoCommitOutboxWorkerReconcileE2E extends the worker path with peer delivery-receipt reconcile (R13 v1.125).
func TestMySQLTurnCoCommitOutboxWorkerReconcileE2E(t *testing.T) {
	f, _, _ := mysqlSchema9Fixture(t)
	peerStore, err := app.Open(filepath.Join(t.TempDir(), "peer-ingest.json"))
	if err != nil {
		t.Fatal(err)
	}
	peer := &api.Server{Store: peerStore, Client: f.client, ServiceToken: f.server.ServiceToken, SigningKey: f.server.SigningKey}
	peerHost := httptest.NewServer(peer.Handler())
	t.Cleanup(peerHost.Close)
	f.server.PlatformURL = peerHost.URL
	f.server.PeerDeliveryURL = peerHost.URL

	ctx, cancel := context.WithCancel(context.Background())
	workerDone := f.server.StartOutboxWorker(ctx, 25*time.Millisecond)
	t.Cleanup(func() { cancel(); <-workerDone })

	id := f.session()
	f.request("demo-user", "POST", "/api/v1/agent-chat/"+id, map[string]string{"query": "SO1002需求增加到350"}, 200)

	deadline := time.Now().Add(6 * time.Second)
	var delivered bool
	for time.Now().Before(deadline) {
		for _, row := range f.store.Read().Outbox {
			if row.Status == "DELIVERED" {
				delivered = true
				break
			}
		}
		if delivered {
			break
		}
		time.Sleep(40 * time.Millisecond)
	}
	if !delivered {
		t.Fatal("outbox not delivered before reconcile")
	}

	rec := decode(t, f.request("demo-admin", "POST", "/api/v1/cognitive/governance/outbox/reconcile", map[string]string{"peer_base_url": peerHost.URL}, 200))
	matched, _ := rec["matched"].(float64)
	if matched < 1 {
		t.Fatal(rec)
	}
	if miss, ok := rec["missing"]; ok {
		if n, _ := miss.(float64); n > 0 {
			t.Fatal("reconcile missing after worker delivery", rec)
		}
	}
}
