package api_test

import (
	"testing"
)

func TestOutboxFlushMarksMirrorDelivered(t *testing.T) {
	f := setup(t)
	if f.store.Dialect() == "mysql" {
		t.Skip("outbox flush seed is JSON-store path only")
	}
	id := f.session()
	f.request("demo-user", "POST", "/api/v1/agent-chat/"+id, map[string]string{"query": "SO1002需求增加到350"}, 200)
	if len(f.store.Read().Outbox) == 0 {
		t.Fatal("expected outbox entry")
	}
	if f.store.Read().Outbox[0].Status != "PENDING" {
		t.Fatal(f.store.Read().Outbox[0])
	}
	out := decode(t, f.request("demo-admin", "POST", "/api/v1/cognitive/governance/outbox/flush", map[string]any{}, 200))
	if out["delivered"].(float64) < 1 {
		t.Fatal(out)
	}
	st := f.store.Read()
	if len(st.Outbox) != 1 || st.Outbox[0].Status != "DELIVERED" {
		t.Fatal(st.Outbox)
	}
}

func TestOutboxFlushMarksMirrorDeliveredMySQLSchema9(t *testing.T) {
	f, _, _ := mysqlSchema9Fixture(t)
	id := f.session()
	f.request("demo-user", "POST", "/api/v1/agent-chat/"+id, map[string]string{"query": "SO1002需求增加到350"}, 200)
	if len(f.store.Read().Outbox) == 0 {
		t.Fatal("expected outbox entry")
	}
	if f.store.Read().Outbox[0].Status != "PENDING" {
		t.Fatal(f.store.Read().Outbox[0])
	}
	out := decode(t, f.request("demo-admin", "POST", "/api/v1/cognitive/governance/outbox/flush", map[string]any{}, 200))
	if out["delivered"].(float64) < 1 {
		t.Fatal(out)
	}
	st := f.store.Read()
	if len(st.Outbox) == 0 || st.Outbox[len(st.Outbox)-1].Status != "DELIVERED" {
		t.Fatal(st.Outbox)
	}
}