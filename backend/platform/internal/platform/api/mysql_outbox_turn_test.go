package api_test

import (
	"context"
	"os"
	"strings"
	"testing"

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