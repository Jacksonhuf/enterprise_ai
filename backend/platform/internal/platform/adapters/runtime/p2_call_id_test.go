package runtime

import "testing"

func TestP2CallIDBoundToTurn(t *testing.T) {
	tool := &serviceTool{}
	model := chatLoopModel{inner: &continuationModel{tool: tool}}
	tool.request.Principal.TurnID = "turn-a"
	first := model.callID("call-0")
	if first == "" || model.callID(" call-0 ") != first || model.callID("call-1") == first {
		t.Fatal("the same logical call must be stable, distinct calls must differ")
	}
	if model.callID("  ") != "" {
		t.Fatal("a blank provider ID must remain invalid")
	}
	tool.request.Principal.TurnID = "turn-b"
	if model.callID("call-0") == first {
		t.Fatal("a repeated provider ID must not reuse another turn's idempotency key")
	}
}
