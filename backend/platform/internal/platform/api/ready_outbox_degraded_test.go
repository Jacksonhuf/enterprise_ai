package api_test

import (
	"testing"
)

func TestReadyDegradedWhenOutboxPendingExceedsMax(t *testing.T) {
	f := setup(t)
	id := f.session()
	f.request("demo-user", "POST", "/api/v1/agent-chat/"+id, map[string]string{"query": "SO1002需求增加到350"}, 200)
	t.Setenv("COGNARA_OUTBOX_PENDING_MAX", "0")
	out := decode(t, f.request("demo-user", "GET", "/ready", nil, 200))
	if out["status"] != "DEGRADED" {
		t.Fatal(out)
	}
}