package api_test

import (
	"testing"
)

func TestOutboxFlushHTTPDeliverAuditMirror(t *testing.T) {
	f := setup(t)
	f.server.PlatformURL = f.host.URL
	id := f.session()
	f.request("demo-user", "POST", "/api/v1/agent-chat/"+id, map[string]string{"query": "SO1002需求增加到350"}, 200)
	st := f.store.Read()
	if len(st.Outbox) == 0 {
		t.Fatal("expected outbox")
	}
	lastAudit := st.Audit[len(st.Audit)-1]
	out := decode(t, f.request("demo-admin", "POST", "/api/v1/cognitive/governance/outbox/flush", map[string]any{}, 200))
	if out["mode"] != "http" || out["delivered"].(float64) < 1 {
		t.Fatal(out)
	}
	receiptKey := "42:audit-events:G:" + lastAudit.ID
	if _, ok := f.store.Read().Receipts[receiptKey]; !ok {
		t.Fatal("missing ingress receipt", receiptKey)
	}
	after := f.store.Read()
	for _, row := range after.Outbox {
		if row.RefEventID == lastAudit.ID && row.Status != "DELIVERED" {
			t.Fatal(after.Outbox)
		}
	}
}