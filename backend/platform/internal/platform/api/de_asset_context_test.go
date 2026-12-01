package api_test

import (
	"context"
	"testing"

	"github.com/Tencent/WeKnora/internal/platform/connectors/cognitive"
	"github.com/Tencent/WeKnora/internal/platform/governance"
)

func TestFGDEAssetContextReadinessContractAndRevocation(t *testing.T) {
	f := setupDE(t)
	p, _ := governance.DemoIdentity("demo-user")
	p.ApplicationID, p.ReleaseID, p.TurnID, p.Purpose = "channel-replenishment", "release-seed-1", "context-turn", "application_turn"
	body := map[string]any{"asset_refs": []map[string]string{{"asset_id": "chip-gap-metric"}}, "level": "EXECUTION_CONTEXT"}
	var receipt string
	for _, level := range []string{"SUMMARY", "STANDARD", "EXECUTION_CONTEXT"} {
		body["level"] = level
		raw, err := f.client.Do(context.Background(), p, "POST", "/internal/v1/assets/context", body, "")
		if err != nil {
			t.Fatal(err)
		}
		out := decode(t, raw)
		item := out["items"].([]any)[0].(map[string]any)
		if item["execution_readiness"] != "NOT_READY" || item["resolved_version"] != "v1" || item["level"] != nil || out["context_receipt"] == "" {
			t.Fatal(out)
		}
		if s, ok := out["context_receipt"].(string); ok {
			receipt = s
		}
	}
	expect := func(path string, payload any, status int) {
		t.Helper()
		_, err := f.client.Do(context.Background(), p, "POST", path, payload, "unsupported-metric")
		remote, ok := err.(*cognitive.RemoteError)
		if !ok || remote.Status != status {
			t.Fatalf("want %d, got %v", status, err)
		}
	}
	body["asset_refs"] = []map[string]string{{"asset_id": "chip-gap-metric", "version": "retired-v0"}}
	expect("/internal/v1/assets/context", body, 400)
	body["asset_refs"] = []map[string]string{{"asset_id": "chip-gap-metric"}}
	expect("/internal/v1/executions", map[string]any{
		"capability_type": "BASIC_METRIC",
		"target":          map[string]string{"asset_id": "chip-gap-metric"},
		"payload":         map[string]any{"parameters": map[string]any{"order_id": "SO1002", "target_quantity": 350}},
		"preconditions":   map[string]string{"context_receipt": receipt},
		"correlation_context": map[string]string{
			"turn_id": p.TurnID, "application_release_id": p.ReleaseID,
			"assistant_message_id": "msg-de-metric", "tool_call_id": "tool-de-metric",
		},
	}, 503)
	f.request("demo-admin", "DELETE", "/api/v1/cognitive/governance/grants/grant-metric-context", nil, 200)
	expect("/internal/v1/assets/context", body, 403)
	if len(f.store.Read().Usage) != 0 {
		t.Fatal("context readiness checks generated business usage")
	}
}
