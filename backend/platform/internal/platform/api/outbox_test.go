package api_test

import (
	"strings"
	"testing"
)

func TestTurnPersistCreatesAuditOutboxInSameCommit(t *testing.T) {
	f := setup(t)
	if f.store.Dialect() == "mysql" {
		t.Skip("outbox seed is JSON-store path only until schema outbox table lands")
	}
	before := f.store.Read()
	id := f.session()
	f.request("demo-user", "POST", "/api/v1/agent-chat/"+id, map[string]string{"query": "SO1002需求增加到350"}, 200)
	after := f.store.Read()
	if len(after.Sessions[id].Messages) != 2 {
		t.Fatal("turn not persisted")
	}
	if len(after.Audit) <= len(before.Audit) {
		t.Fatal("audit not committed with turn")
	}
	last := after.Audit[len(after.Audit)-1]
	if last.Action != "application.turn" || last.Outcome != "success" {
		t.Fatal(last)
	}
	if len(after.Outbox) != 1 {
		t.Fatalf("outbox entries=%d", len(after.Outbox))
	}
	ob := after.Outbox[0]
	if ob.Status != "PENDING" || ob.RefEventID != last.ID || !strings.Contains(ob.TargetPath, "audit-events") {
		t.Fatal(ob)
	}
}