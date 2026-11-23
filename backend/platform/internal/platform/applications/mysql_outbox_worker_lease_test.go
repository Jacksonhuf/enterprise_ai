package applications

import (
	"context"
	"os"
	"sync"
	"sync/atomic"
	"testing"
	"time"

	"github.com/Tencent/WeKnora/internal/platform/testsupport"
)

func TestOutboxWorkerLeaseExclusiveUnderContention(t *testing.T) {
	if os.Getenv("COGNARA_REQUIRE_MYSQL_TESTS") != "1" {
		t.Skip("MySQL gated")
	}
	ctx := context.Background()
	dsn := testsupport.MySQLDSN(t)
	if err := PrepareSchema9IntegrationDB(ctx, dsn); err != nil {
		t.Fatal(err)
	}
	store, err := OpenMySQL(dsn)
	if err != nil {
		t.Fatal(err)
	}
	defer store.Close()

	inside := make(chan struct{})
	var active int32

	go func() {
		ran, err := store.RunWithOutboxWorkerLease(ctx, func() error {
			atomic.StoreInt32(&active, 1)
			close(inside)
			time.Sleep(300 * time.Millisecond)
			atomic.StoreInt32(&active, 0)
			return nil
		})
		if err != nil || !ran {
			t.Errorf("holder lease: ran=%v err=%v", ran, err)
		}
	}()

	select {
	case <-inside:
	case <-time.After(2 * time.Second):
		t.Fatal("holder did not acquire lease")
	}

	var contenderRan atomic.Bool
	var wg sync.WaitGroup
	wg.Add(1)
	go func() {
		defer wg.Done()
		ran, _ := store.RunWithOutboxWorkerLease(ctx, func() error {
			contenderRan.Store(true)
			if atomic.LoadInt32(&active) != 1 {
				t.Error("expected holder still active")
			}
			return nil
		})
		if ran {
			t.Error("contender should not acquire lease while holder runs")
		}
	}()
	wg.Wait()
	if contenderRan.Load() {
		t.Fatal("contender fn ran while lock held")
	}
}

func TestOutboxWorkerLeaseJSONStoreNoOp(t *testing.T) {
	store, err := Open(t.TempDir() + "/s.json")
	if err != nil {
		t.Fatal(err)
	}
	defer store.Close()
	ran, err := store.RunWithOutboxWorkerLease(context.Background(), func() error { return nil })
	if err != nil || !ran {
		t.Fatal(ran, err)
	}
}