package runtime

import (
	"context"
	"encoding/json"
	"testing"

	app "github.com/Tencent/WeKnora/internal/platform/applications"
	"github.com/Tencent/WeKnora/internal/platform/llm/chat"
)

func continuationMessages(t *testing.T) []chat.Message {
	t.Helper()
	raw := []byte(`[
	  {"role":"system","content":"system"},
	  {"role":"user","content":"核查 SO1002"},
	  {"role":"assistant","content":"","tool_calls":[{"id":"discover-1","type":"function","function":{"name":"cognitive_discover_assets","arguments":"{\"query\":\"库存\"}"}}]},
	  {"role":"tool","tool_call_id":"discover-1","content":"{\"items\":[]}"},
	  {"role":"assistant","content":"","tool_calls":[{"id":"tool-1","type":"function","function":{"name":"cognitive_call_service","arguments":"{\"service_id\":\"replenishment-gap\",\"arguments\":{\"order_id\":\"SO1002\",\"target_quantity\":350}}"}}]},
	  {"role":"tool","tool_call_id":"tool-1","content":"{\"status\":\"SUCCESS\"}"}
	]`)
	var messages []chat.Message
	if err := json.Unmarshal(raw, &messages); err != nil {
		t.Fatal(err)
	}
	return messages
}

func continuationWithReadOnlyTool(t *testing.T) app.ModelContinuation {
	t.Helper()
	messages, _ := json.Marshal(continuationMessages(t))
	return app.ModelContinuation{
		Version:      1,
		Messages:     messages,
		Result:       json.RawMessage(`{"status":"SUCCESS","step_executions":[{"execution_id":"exe-1"}]}`),
		ExecutionID:  "exe-1",
		ExecutionIDs: []string{"exe-1"},
		Resources: []app.ResourceUse{{
			Type: "SERVICE", ID: "replenishment-gap", Action: "service.invoke",
		}},
		CallCount: 1,
	}
}

func TestContinuationCountsOnlyDurableExecutionReceipts(t *testing.T) {
	messages := continuationMessages(t)
	var saved *app.ModelContinuation
	model := &continuationModel{
		tool: &serviceTool{
			last:         json.RawMessage(`{"status":"SUCCESS"}`),
			executionID:  "exe-1",
			executionIDs: []string{"exe-1"},
			calls:        2, // One read-only discovery plus one execution.
			receiptCalls: 1,
			resources: map[string]ResourceCheck{
				"SERVICE:replenishment-gap:service.invoke": {
					Type: "SERVICE", ID: "replenishment-gap", Action: "service.invoke",
				},
			},
		},
		save: func(_ context.Context, c *app.ModelContinuation) error {
			saved = c
			return nil
		},
	}
	if err := model.checkpoint(context.Background(), messages); err != nil {
		t.Fatal(err)
	}
	if saved == nil || saved.CallCount != 1 {
		t.Fatalf("saved continuation call count = %+v", saved)
	}
}

func TestContinuationIgnoresSoftRejectedExecutionCalls(t *testing.T) {
	raw := []byte(`[
	  {"role":"system","content":"system"},
	  {"role":"user","content":"核查 SO1002"},
	  {"role":"assistant","content":"","tool_calls":[{"id":"soft-1","type":"function","function":{"name":"cognitive_call_service","arguments":"{\"service_id\":\"unselected\",\"arguments\":{\"order_id\":\"SO1002\",\"target_quantity\":350}}"}}]},
	  {"role":"tool","tool_call_id":"soft-1","content":"service is not referenced by this release or not authorized"},
	  {"role":"assistant","content":"","tool_calls":[{"id":"tool-1","type":"function","function":{"name":"cognitive_call_service","arguments":"{\"service_id\":\"replenishment-gap\",\"arguments\":{\"order_id\":\"SO1002\",\"target_quantity\":350}}"}}]},
	  {"role":"tool","tool_call_id":"tool-1","content":"{\"status\":\"SUCCESS\",\"step_executions\":[{\"execution_id\":\"exe-1\"}]}"}
	]`)
	c := app.ModelContinuation{
		Version: 1, Messages: raw, Result: json.RawMessage(`{"status":"SUCCESS","step_executions":[{"execution_id":"exe-1"}]}`),
		ExecutionID: "exe-1", ExecutionIDs: []string{"exe-1"}, CallCount: 1,
		Resources: []app.ResourceUse{{Type: "SERVICE", ID: "replenishment-gap", Action: "service.invoke"}},
	}
	ids, err := ContinuationExecutionCallIDs(c)
	if err != nil || len(ids) != 1 || ids[0] != "tool-1" {
		t.Fatalf("soft reject counted as durable execution call: ids=%v err=%v", ids, err)
	}
	calls := []app.ToolCallReceipt{{
		ID: "tool-1", ToolName: "cognitive_call_service", Operation: "SERVICE_EXECUTION",
		IdempotencyKey: "tool-1",
		RequestDigest:  "sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
		ResourceType:   "SERVICE", ResourceID: "replenishment-gap",
		RecoveryRequest: json.RawMessage(`{"service_ref":{"service_id":"replenishment-gap"}}`),
		State:           "RESPONSE_RECEIVED",
	}}
	if err := ValidateContinuationReceipts(c, calls); err != nil {
		t.Fatal(err)
	}
}

func TestContinuationReceiptsAllowReadOnlyToolsAndBindExecution(t *testing.T) {
	c := continuationWithReadOnlyTool(t)
	calls := []app.ToolCallReceipt{{
		ID:              "tool-1",
		ToolName:        "cognitive_call_service",
		Operation:       "SERVICE_EXECUTION",
		IdempotencyKey:  "tool-1",
		RequestDigest:   "sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
		ResourceType:    "SERVICE",
		ResourceID:      "replenishment-gap",
		RecoveryRequest: json.RawMessage(`{"service_ref":{"service_id":"replenishment-gap","version":"v1.1"},"arguments":{"order_id":"SO1002","target_quantity":350}}`),
		State:           "RESPONSE_RECEIVED",
	}}
	if err := ValidateContinuationReceipts(c, calls); err != nil {
		t.Fatal(err)
	}

	wrongID := append([]app.ToolCallReceipt(nil), calls...)
	wrongID[0].ID = "different-tool"
	wrongID[0].IdempotencyKey = "different-tool"
	if err := ValidateContinuationReceipts(c, wrongID); err == nil {
		t.Fatal("mismatched transcript call ID accepted")
	}

	uncertain := append([]app.ToolCallReceipt(nil), calls...)
	uncertain[0].State = "UNCERTAIN"
	if err := ValidateContinuationReceipts(c, uncertain); err == nil {
		t.Fatal("uncertain receipt accepted as a model boundary")
	}

	unbound := c
	unbound.Resources = nil
	if err := ValidateContinuationReceipts(unbound, calls); err == nil {
		t.Fatal("continuation without bound resource accepted")
	}
}

func TestContinuationBindsRejectedReceiptWithoutExecutionEvidence(t *testing.T) {
	messages := continuationMessages(t)
	messages[4].ToolCalls[0].Function.Name = "cognitive_execute_task"
	messages[5].Content = `{"status":"REJECTED","http_status":403,"code":"AUTHORIZATION_DENIED"}`
	raw, _ := json.Marshal(messages)
	c := app.ModelContinuation{Version: 1, Messages: raw, CallCount: 1, Resources: []app.ResourceUse{
		{Type: "ASSET", ID: "asset", Action: "execution.invoke"},
		{Type: "ASSET", ID: "asset", Action: "asset.context.read"},
	}}
	calls := []app.ToolCallReceipt{{
		ID: "tool-1", ToolName: "cognitive_execute_task", Operation: "DIRECT_EXECUTION", IdempotencyKey: "tool-1",
		RequestDigest: "sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
		ResourceType:  "ASSET", ResourceID: "asset", State: "REJECTED", ResponseStatus: 403, ErrorCode: "AUTHORIZATION_DENIED",
	}}
	if err := ValidateContinuationReceipts(c, calls); err != nil {
		t.Fatal(err)
	}
	for _, modify := range []func(*app.ToolCallReceipt){
		func(call *app.ToolCallReceipt) { call.ResponseStatus = 401 },
		func(call *app.ToolCallReceipt) { call.ErrorCode = "INVALID_REQUEST" },
		func(call *app.ToolCallReceipt) { call.State = "UNCERTAIN" },
		func(call *app.ToolCallReceipt) { call.ToolName = "cognitive_execute_relational" },
	} {
		mismatch := calls[0]
		modify(&mismatch)
		if ValidateContinuationReceipts(c, []app.ToolCallReceipt{mismatch}) == nil {
			t.Fatalf("unbound rejection accepted: %+v", mismatch)
		}
	}
}
