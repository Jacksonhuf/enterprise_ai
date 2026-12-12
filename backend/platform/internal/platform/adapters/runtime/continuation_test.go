package runtime

import (
	"context"
	"encoding/json"
	"errors"
	"testing"

	"github.com/Tencent/WeKnora/internal/platform/llm/chat"
	app "github.com/Tencent/WeKnora/internal/platform/applications"
)

func plainContinuation() app.ModelContinuation {
	return app.ModelContinuation{Version: 1, CallCount: 1, ExecutionID: "exe-1", Resources: []app.ResourceUse{{Type: "SERVICE", ID: "svc", Action: "service.invoke"}}, Result: json.RawMessage(`{"status":"SUCCESS"}`),
		Messages: json.RawMessage(`[{"role":"system","content":"trusted"},{"role":"user","content":"question"},{"role":"assistant","content":"","tool_calls":[{"id":"call-1","type":"function","function":{"name":"cognitive_call_service","arguments":"{}"}}]},{"role":"tool","tool_call_id":"call-1","content":"result"}]`)}
}

func TestContinuationRejectsIncompleteOrOpaqueProtocol(t *testing.T) {
	for _, mode := range []string{"reasoning", "signature", "metadata", "images", "unknown_tool", "unmatched", "unfinished", "duplicate", "version", "oversize"} {
		t.Run(mode, func(t *testing.T) {
			c := plainContinuation()
			var messages []chat.Message
			json.Unmarshal(c.Messages, &messages)
			switch mode {
			case "reasoning":
				messages[2].ReasoningContent = "private thoughts"
			case "signature":
				messages[2].ReasoningSignature = "opaque"
			case "metadata":
				messages[2].ToolCalls[0].ProviderMetadata = chat.ToolCallMetadata{"vendor": json.RawMessage(`{"signature":"opaque"}`)}
			case "images":
				messages[1].Images = []string{"https://invalid.test/image"}
			case "unknown_tool":
				messages[2].ToolCalls[0].Function.Name = "external_action"
			case "unmatched":
				messages[3].ToolCallID = "different"
			case "unfinished":
				messages = messages[:3]
			case "duplicate":
				messages = append(messages, messages[2], messages[3])
			case "version":
				c.Version = 99
			case "oversize":
				messages[0].Content = string(make([]byte, 2<<20))
			}
			c.Messages, _ = json.Marshal(messages)
			if _, err := ContinuationMessages(c); err == nil {
				t.Fatal("unsupported model transcript accepted")
			}
		})
	}
}

type checkpointModel struct{ calls int }

func (m *checkpointModel) Chat(context.Context, []chat.Message, *chat.ChatOptions) (*chat.ChatResponse, error) {
	m.calls++
	return nil, nil
}
func (m *checkpointModel) ChatStream(context.Context, []chat.Message, *chat.ChatOptions) (<-chan chat.StreamResponse, error) {
	m.calls++
	ch := make(chan chat.StreamResponse)
	close(ch)
	return ch, nil
}
func (m *checkpointModel) GetModelID() string   { return "model" }
func (m *checkpointModel) GetModelName() string { return "model" }

func TestContinuationSaveFailureBlocksNextModelRequest(t *testing.T) {
	c := plainContinuation()
	var messages []chat.Message
	json.Unmarshal(c.Messages, &messages)
	inner := &checkpointModel{}
	tool := &serviceTool{last: c.Result, executionID: c.ExecutionID, calls: 1, receiptCalls: 1, resources: map[string]ResourceCheck{"svc": c.Resources[0]}}
	model := &continuationModel{inner: inner, tool: tool, save: func(context.Context, *app.ModelContinuation) error { return errors.New("disk failure") }}
	if _, err := model.ChatStream(context.Background(), messages, nil); err == nil {
		t.Fatal("failed checkpoint did not stop inference")
	}
	if _, err := model.ChatStream(context.Background(), messages, nil); err == nil {
		t.Fatal("retry bypassed failed checkpoint")
	}
	if inner.calls != 0 || tool.failure == nil {
		t.Fatal("model called without durable boundary")
	}
}

func TestOpaqueContinuationClearsPreviouslySavedBoundary(t *testing.T) {
	c := plainContinuation()
	var messages []chat.Message
	json.Unmarshal(c.Messages, &messages)
	messages[2].ReasoningContent = "opaque thoughts"
	inner := &checkpointModel{}
	tool := &serviceTool{last: c.Result, executionID: c.ExecutionID, calls: 1, receiptCalls: 1, resources: map[string]ResourceCheck{"svc": c.Resources[0]}}
	cleared := false
	model := &continuationModel{inner: inner, tool: tool, save: func(_ context.Context, c *app.ModelContinuation) error { cleared = c == nil; return nil }}
	if _, err := model.ChatStream(context.Background(), messages, nil); err != nil {
		t.Fatal(err)
	}
	if !cleared || inner.calls != 1 {
		t.Fatal("opaque protocol was persisted or normal model execution changed")
	}
}

func TestContinuationPersistsEveryExecutionIDFromMultiToolTurn(t *testing.T) {
	c := plainContinuation()
	var messages []chat.Message
	if err := json.Unmarshal(c.Messages, &messages); err != nil {
		t.Fatal(err)
	}
	tool := &serviceTool{
		last:         c.Result,
		executionID:  "exec-2",
		executionIDs: []string{"exec-1", "exec-2"},
		calls:        2,
		receiptCalls: 2,
		resources:    map[string]ResourceCheck{"svc": c.Resources[0]},
	}
	var saved *app.ModelContinuation
	model := &continuationModel{
		inner: &checkpointModel{},
		tool:  tool,
		save: func(_ context.Context, value *app.ModelContinuation) error {
			saved = value
			return nil
		},
	}
	if _, err := model.ChatStream(context.Background(), messages, nil); err != nil {
		t.Fatal(err)
	}
	if saved == nil || saved.ExecutionID != "exec-2" || len(saved.ExecutionIDs) != 2 ||
		saved.ExecutionIDs[0] != "exec-1" || saved.ExecutionIDs[1] != "exec-2" {
		t.Fatalf("multi-tool execution boundary was lost: %+v", saved)
	}
	if _, err := ContinuationMessages(*saved); err != nil {
		t.Fatal(err)
	}
}
