package api

import (
	"context"
	"net/http/httptest"
	"os"
	"path/filepath"
	"testing"
	"time"

	app "github.com/Tencent/WeKnora/internal/platform/applications"
	"github.com/Tencent/WeKnora/internal/platform/testsupport"
)

// mysqlSchema9FixtureLocal prepares MySQL schema9 and returns store + dsn (no httptest wrapper).
func mysqlSchema9FixtureLocal(t *testing.T) (*app.Store, string) {
	t.Helper()
	if os.Getenv("COGNARA_REQUIRE_MYSQL_TESTS") != "1" {
		t.Skip("MySQL gated")
	}
	ctx := context.Background()
	dsn := testsupport.MySQLDSN(t)
	if err := app.PrepareSchema9IntegrationDB(ctx, dsn); err != nil {
		t.Fatal(err)
	}
	store, err := app.OpenMySQL(dsn)
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { _ = store.Close() })
	return store, dsn
}

func TestMySQLDualHostOutboxWorkerLeaseSoak(t *testing.T) {
	if os.Getenv("COGNARA_REQUIRE_MYSQL_TESTS") != "1" {
		t.Skip("MySQL gated")
	}
	t.Setenv("COGNARA_OUTBOX_WORKER_MYSQL_LEASE", "1")
	t.Cleanup(func() { os.Unsetenv("COGNARA_OUTBOX_WORKER_MYSQL_LEASE") })

	storeA, dsn := mysqlSchema9FixtureLocal(t)
	storeB, err := app.OpenMySQL(dsn)
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { _ = storeB.Close() })

	token := "test-service-token"
	key := []byte("01234567890123456789012345678901")
	peerStore, err := app.Open(filepath.Join(t.TempDir(), "peer.json"))
	if err != nil {
		t.Fatal(err)
	}
	peer := &Server{Store: peerStore, ServiceToken: token, SigningKey: key}
	peerHost := httptest.NewServer(peer.Handler())
	defer peerHost.Close()

	hostA := &Server{Store: storeA, ServiceToken: token, SigningKey: key, PlatformURL: peerHost.URL, PeerDeliveryURL: peerHost.URL, workerInstanceID: "mysql-host-a"}
	hostB := &Server{Store: storeB, ServiceToken: token, SigningKey: key, PlatformURL: peerHost.URL, PeerDeliveryURL: peerHost.URL, workerInstanceID: "mysql-host-b"}

	// Seed pending outbox via session writer path
	ok, err := storeA.TryMutateSessionsV5(context.Background(), func(st *app.State) error {
		sid := app.ID("session")
		st.Sessions[sid] = app.Session{ID: sid, TenantID: "42", OwnerID: "demo-user", Title: "soak", UpdatedAt: app.Now()}
		ev := app.Event{
			TenantID: "42", ID: app.ID("event"), OccurredAt: app.Now(),
			ActorID: "demo-user", ClientID: "web", ResourceID: "channel-replenishment",
			Action: "application.turn", Outcome: "success",
		}
		st.Audit = append(st.Audit, ev)
		app.EnqueueAuditMirror(st, ev, "/internal/v1/audit-events")
		return nil
	})
	if err != nil || !ok {
		t.Fatal(ok, err)
	}

	ctx, cancel := context.WithCancel(context.Background())
	doneA := hostA.StartOutboxWorker(ctx, 25*time.Millisecond)
	doneB := hostB.StartOutboxWorker(ctx, 25*time.Millisecond)
	defer func() { cancel(); <-doneA; <-doneB }()

	deadline := time.Now().Add(6 * time.Second)
	var delivered, skippedA, skippedB float64
	for time.Now().Before(deadline) {
		snapA := hostA.outboxWorkerSnapshot()
		snapB := hostB.outboxWorkerSnapshot()
		skippedA = float64(snapA["skipped_ticks"].(int))
		skippedB = float64(snapB["skipped_ticks"].(int))
		lastDeliveredA := snapA["last_tick_delivered"].(int)
		lastDeliveredB := snapB["last_tick_delivered"].(int)
		if lastDeliveredA > 0 || lastDeliveredB > 0 {
			delivered = float64(max(lastDeliveredA, lastDeliveredB))
		}
		pending := app.CountPendingOutbox(storeA.ReadOperational())
		if pending == 0 && delivered >= 1 {
			break
		}
		time.Sleep(50 * time.Millisecond)
	}
	if delivered < 1 {
		stateA := storeA.Read()
		auditIDs := make([]string, 0, len(stateA.Audit))
		for _, event := range stateA.Audit {
			auditIDs = append(auditIDs, event.ID)
		}
		t.Logf("hostA audit=%v outbox=%+v", auditIDs, stateA.Outbox)
		t.Fatalf(
			"expected delivery: delivered=%v skippedA=%v skippedB=%v pending=%d peerAudit=%d hostA=%+v hostB=%+v",
			delivered,
			skippedA,
			skippedB,
			app.CountPendingOutbox(storeA.ReadOperational()),
			len(peerStore.Read().Audit),
			hostA.workerState,
			hostB.workerState,
		)
	}
	if skippedA+skippedB < 1 {
		t.Fatalf("expected lease skips a=%v b=%v", skippedA, skippedB)
	}
	if len(peerStore.Read().Audit) < 1 {
		t.Fatal("peer missing audit mirror")
	}
}
