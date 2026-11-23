package api

import (
	"context"
	"os"
	"sync/atomic"
	"testing"
	"time"

	app "github.com/Tencent/WeKnora/internal/platform/applications"
	"github.com/Tencent/WeKnora/internal/platform/testsupport"
)

func TestMySQLOutboxWorkerLeaseSkipsSecondFlushWhileHeld(t *testing.T) {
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
	defer store.Close()

	t.Setenv("COGNARA_OUTBOX_WORKER_MYSQL_LEASE", "1")
	t.Cleanup(func() { os.Unsetenv("COGNARA_OUTBOX_WORKER_MYSQL_LEASE") })

	peer := &Server{Store: store, ServiceToken: "tok", SigningKey: []byte("k"), workerInstanceID: "lease-b"}

	acquired := make(chan struct{})
	var held atomic.Bool

	go func() {
		_, _ = store.RunWithOutboxWorkerLease(ctx, func() error {
			held.Store(true)
			close(acquired)
			time.Sleep(400 * time.Millisecond)
			held.Store(false)
			return nil
		})
	}()

	select {
	case <-acquired:
	case <-time.After(3 * time.Second):
		t.Fatal("lease not acquired")
	}

	_, skipped, reason, err := peer.runOutboxFlushAsLeader(ctx)
	if err != nil {
		t.Fatal(err)
	}
	if !skipped || reason != "mysql_lease_busy" {
		t.Fatalf("got skipped=%v reason=%q", skipped, reason)
	}
	_ = s
}