package api_test

import (
	"testing"
)

func TestRuntimeStatusObservabilityHints(t *testing.T) {
	f := setup(t)
	out := decode(t, f.request("demo-user", "GET", "/api/v1/cognitive/runtime-status", nil, 200))
	obs, ok := out["observability"].(map[string]any)
	if !ok {
		t.Fatal(out)
	}
	if obs["outbox_metrics_prometheus"] != "/internal/v1/outbox-metrics?format=prometheus" {
		t.Fatal(obs)
	}
}