package runtime

import (
	"context"
	"encoding/json"
	"fmt"
	app "github.com/Tencent/WeKnora/internal/platform/applications"
	"github.com/Tencent/WeKnora/internal/types"
	"net/http"
	"strings"
	"sync"
)

const relationalExecutionTimeoutMS = 12000

type assetTool struct {
	mu   sync.Mutex
	kind string
	run  *serviceTool
}

func (t *assetTool) Name() string { return t.kind }
func (t *assetTool) Description() string {
	switch t.kind {
	case "cognitive_discover_assets":
		return "发现当前发布已引用且获得授权的资产，只返回摘要，不读取正文。"
	case "cognitive_get_asset_context":
		return "读取已引用且已授权资产的正式业务口径、版本与约束，不运行指标。"
	case "cognitive_execute_relational":
		return "对已引用且已授权的关系语义资产执行受控 Query IR；不接受 SQL、SPARQL、URL、身份或版本。"
	default:
		return "执行已引用正式指标；由服务端先读取当前上下文并绑定上下文凭据。不接受SQL、URL、身份或版本。"
	}
}
func (t *assetTool) Parameters() json.RawMessage {
	switch t.kind {
	case "cognitive_discover_assets":
		return json.RawMessage(`{"type":"object","additionalProperties":false,"properties":{"query":{"type":"string","maxLength":200}}}`)
	case "cognitive_get_asset_context":
		return json.RawMessage(`{"type":"object","additionalProperties":false,"required":["asset_id"],"properties":{"asset_id":{"type":"string"}}}`)
	case "cognitive_execute_relational":
		return json.RawMessage(`{"type":"object","additionalProperties":false,"required":["asset_id","object_item","operation"],"properties":{"asset_id":{"type":"string"},"object_item":{"type":"string","minLength":1,"maxLength":64},"field_item":{"type":"string","minLength":1,"maxLength":64},"subject":{"type":"string","minLength":1,"maxLength":1024},"operation":{"type":"string","enum":["LIST","COUNT"]},"descending":{"type":"boolean"},"limit":{"type":"integer","minimum":1,"maximum":1000},"offset":{"type":"integer","minimum":0,"maximum":10000}}}`)
	default:
		return json.RawMessage(`{"type":"object","additionalProperties":false,"required":["asset_id","parameters"],"properties":{"asset_id":{"type":"string"},"parameters":{"type":"object","additionalProperties":false,"required":["order_id","target_quantity"],"properties":{"order_id":{"type":"string"},"target_quantity":{"type":"integer","minimum":1,"maximum":100000}}}}}`)
	}
}
func (t *assetTool) allowed(id, action string) bool {
	selected := false
	for _, a := range t.run.request.Release.Config.CapabilityRefs.AssetRefs {
		if a.AssetID == id {
			selected = true
		}
	}
	return selected && t.run.authorize != nil && t.run.authorize(t.run.request.Principal, "ASSET", id, action)
}
func (t *assetTool) Execute(ctx context.Context, args json.RawMessage) (*types.ToolResult, error) {
	t.mu.Lock()
	defer t.mu.Unlock()
	bad := func(err error) (*types.ToolResult, error) {
		t.run.mu.Lock()
		t.run.failure = err
		t.run.mu.Unlock()
		return nil, fmt.Errorf("资产能力调用失败；未生成业务结论")
	}
	t.run.mu.Lock()
	if t.run.failure != nil || t.run.calls >= 8 {
		t.run.mu.Unlock()
		return bad(fmt.Errorf("tool budget exceeded"))
	}
	t.run.calls++
	t.run.mu.Unlock()
	switch t.kind {
	case "cognitive_discover_assets":
		var in struct {
			Query string `json:"query"`
		}
		if strictDecode(args, &in) != nil || len([]rune(in.Query)) > 200 {
			return bad(fmt.Errorf("invalid discovery parameters"))
		}
		raw, e := t.run.client.Do(ctx, t.run.request.Principal, http.MethodPost, "/internal/v1/assets/discover", map[string]any{"query": in.Query, "limit": 100}, "")
		if e != nil {
			return bad(e)
		}
		var out struct {
			Items []map[string]any `json:"items"`
		}
		if json.Unmarshal(raw, &out) != nil {
			return bad(fmt.Errorf("invalid discovery response"))
		}
		items := []map[string]any{}
		for _, a := range out.Items {
			id, _ := a["asset_id"].(string)
			if t.allowed(id, "asset.discover") {
				items = append(items, a)
				t.record(id, "asset.discover")
			}
		}
		b, _ := json.Marshal(map[string]any{"items": items, "next_cursor": nil})
		return &types.ToolResult{Success: true, Output: string(b)}, nil
	case "cognitive_get_asset_context":
		var in struct {
			ID string `json:"asset_id"`
		}
		if strictDecode(args, &in) != nil || !t.allowed(in.ID, "asset.context.read") {
			return bad(fmt.Errorf("asset not selected or not authorized"))
		}
		raw, e := t.context(ctx, in.ID, "STANDARD")
		if e != nil {
			return bad(e)
		}
		if !t.allowed(in.ID, "asset.context.read") {
			return bad(fmt.Errorf("asset authorization revoked"))
		}
		var response struct {
			Items []map[string]any `json:"items"`
		}
		if json.Unmarshal(raw, &response) != nil || len(response.Items) != 1 || response.Items[0]["asset_id"] != in.ID || response.Items[0]["resolved_version"] == "" {
			return bad(fmt.Errorf("asset context response mismatch"))
		}
		safe, _ := json.Marshal(map[string]any{"items": response.Items})
		t.record(in.ID, "asset.context.read")
		return &types.ToolResult{Success: true, Output: string(safe)}, nil
	case "cognitive_execute_relational":
		var in struct {
			ID         string `json:"asset_id"`
			ObjectItem string `json:"object_item"`
			FieldItem  string `json:"field_item"`
			Subject    string `json:"subject"`
			Operation  string `json:"operation"`
			Descending bool   `json:"descending"`
			Limit      int    `json:"limit"`
			Offset     int    `json:"offset"`
		}
		if strictDecode(args, &in) != nil || strings.TrimSpace(in.ID) == "" ||
			strings.TrimSpace(in.ObjectItem) == "" || len(in.ObjectItem) > 64 ||
			(in.Operation != "LIST" && in.Operation != "COUNT") ||
			len(in.Subject) > 1024 || in.Limit < 0 || in.Limit > 1000 ||
			in.Offset < 0 || in.Offset > 10000 ||
			!t.allowed(in.ID, "execution.invoke") || !t.allowed(in.ID, "asset.context.read") {
			return bad(fmt.Errorf("invalid or unauthorized relational invocation"))
		}
		contextRaw, e := t.context(ctx, in.ID, "EXECUTION_CONTEXT")
		if e != nil {
			return bad(e)
		}
		var c struct {
			Receipt string `json:"context_receipt"`
			Items   []struct {
				ID        string `json:"asset_id"`
				Version   string `json:"resolved_version"`
				Ready     string `json:"execution_readiness"`
				Execution struct {
					ConfigRef json.RawMessage `json:"config_ref"`
				} `json:"execution"`
			} `json:"items"`
		}
		if json.Unmarshal(contextRaw, &c) != nil || c.Receipt == "" || len(c.Items) != 1 ||
			c.Items[0].ID != in.ID || c.Items[0].Version == "" || c.Items[0].Ready != "READY" ||
			len(c.Items[0].Execution.ConfigRef) == 0 {
			return bad(fmt.Errorf("relational execution context not ready"))
		}
		var configRef map[string]any
		if json.Unmarshal(c.Items[0].Execution.ConfigRef, &configRef) != nil {
			return bad(fmt.Errorf("invalid config reference"))
		}
		query := map[string]any{"object_item": in.ObjectItem, "operation": in.Operation}
		if in.FieldItem != "" {
			query["field_item"] = in.FieldItem
		}
		if in.Subject != "" {
			query["subject"] = in.Subject
		}
		if in.Descending {
			query["descending"] = true
		}
		if in.Limit != 0 {
			query["limit"] = in.Limit
		}
		if in.Offset != 0 {
			query["offset"] = in.Offset
		}
		callID := executionToolCallID(ctx)
		body := map[string]any{
			"capability_type": "RELATIONAL_SEMANTIC_QUERY",
			"target":          map[string]string{"asset_id": in.ID},
			"payload": map[string]any{"query_ir": map[string]any{
				"config": configRef, "call_id": callID, "query": query,
			}},
			"preconditions":     map[string]string{"context_receipt": c.Receipt},
			"execution_options": map[string]int{"limit": 100, "timeout_ms": relationalExecutionTimeoutMS},
			"correlation_context": map[string]string{
				"turn_id":                t.run.request.Principal.TurnID,
				"application_release_id": t.run.request.Release.ID,
				"assistant_message_id":   t.run.request.MessageID,
				"tool_call_id":           callID,
			},
		}
		raw, e := t.run.dispatchExecution(ctx, "DIRECT_EXECUTION", "ASSET", in.ID, "/internal/v1/executions", body, callID, t.kind)
		if e != nil {
			return bad(e)
		}
		var out struct {
			ID     string          `json:"execution_id"`
			Status string          `json:"status"`
			Result json.RawMessage `json:"result"`
		}
		if json.Unmarshal(raw, &out) != nil || out.Status != "SUCCESS" || out.ID == "" ||
			!t.allowed(in.ID, "execution.invoke") || !t.allowed(in.ID, "asset.context.read") {
			return bad(fmt.Errorf("relational execution failed or authorization changed"))
		}
		if t.run.resources == nil {
			t.run.resources = map[string]ResourceCheck{}
		}
		t.run.resources["ASSET:"+in.ID+":asset.context.read"] = ResourceCheck{"ASSET", in.ID, "asset.context.read"}
		t.run.resources["ASSET:"+in.ID+":execution.invoke"] = ResourceCheck{"ASSET", in.ID, "execution.invoke"}
		// Persist the same verified answer envelope used by every controlled
		// execution. The provider response alone has no step_executions field,
		// so using it as-answer would make recovery reject an otherwise valid turn.
		b, _ := json.Marshal(map[string]any{
			"status":          out.Status,
			"result":          out.Result,
			"step_executions": []map[string]string{{"execution_id": out.ID}},
			"target_asset_id": in.ID,
		})
		t.run.mu.Lock()
		t.run.last = b
		t.run.executionID = out.ID
		t.run.executionIDs = append(t.run.executionIDs, out.ID)
		t.run.mu.Unlock()
		return &types.ToolResult{Success: true, Output: string(raw)}, nil
	default:
		var in struct {
			ID         string `json:"asset_id"`
			Parameters struct {
				Order    string `json:"order_id"`
				Quantity int    `json:"target_quantity"`
			} `json:"parameters"`
		}
		if strictDecode(args, &in) != nil || in.ID != "chip-gap-metric" || in.Parameters.Order == "" || in.Parameters.Quantity < 1 || in.Parameters.Quantity > 100000 || !t.allowed(in.ID, "execution.invoke") || !t.allowed(in.ID, "asset.context.read") {
			return bad(fmt.Errorf("invalid or unauthorized metric invocation"))
		}
		contextRaw, e := t.context(ctx, in.ID, "EXECUTION_CONTEXT")
		if e != nil {
			return bad(e)
		}
		var c struct {
			Receipt string `json:"context_receipt"`
			Items   []struct {
				ID      string `json:"asset_id"`
				Version string `json:"resolved_version"`
				Ready   string `json:"execution_readiness"`
			} `json:"items"`
		}
		if json.Unmarshal(contextRaw, &c) != nil || c.Receipt == "" || len(c.Items) != 1 || c.Items[0].ID != in.ID || c.Items[0].Version == "" || c.Items[0].Ready != "READY" {
			return bad(fmt.Errorf("execution context not ready"))
		}
		id := executionToolCallID(ctx)
		body := map[string]any{"capability_type": "BASIC_METRIC", "target": map[string]string{"asset_id": in.ID}, "payload": map[string]any{"parameters": in.Parameters}, "preconditions": map[string]string{"context_receipt": c.Receipt}, "correlation_context": map[string]string{"turn_id": t.run.request.Principal.TurnID, "application_release_id": t.run.request.Release.ID, "assistant_message_id": t.run.request.MessageID, "tool_call_id": id}}
		raw, e := t.run.dispatchExecution(ctx, "DIRECT_EXECUTION", "ASSET", in.ID, "/internal/v1/executions", body, id, t.kind)
		if e != nil {
			return bad(e)
		}
		var out struct {
			ID     string          `json:"execution_id"`
			Status string          `json:"status"`
			Result json.RawMessage `json:"result"`
		}
		if json.Unmarshal(raw, &out) != nil || out.Status != "SUCCESS" || out.ID == "" || !t.allowed(in.ID, "execution.invoke") || !t.allowed(in.ID, "asset.context.read") {
			return bad(fmt.Errorf("metric failed or authorization changed"))
		}
		// Keep the existing message result shape for the UI while retaining the authoritative execution ID.
		b, _ := json.Marshal(map[string]any{"status": out.Status, "result": out.Result, "step_executions": []map[string]string{{"execution_id": out.ID}}, "target_asset_id": in.ID})
		t.run.mu.Lock()
		t.run.last = b
		t.run.executionID = out.ID
		t.run.mu.Unlock()
		t.record(in.ID, "execution.invoke")
		t.record(in.ID, "asset.context.read")
		return &types.ToolResult{Success: true, Output: string(raw)}, nil
	}
}
func (t *assetTool) context(ctx context.Context, id, level string) (json.RawMessage, error) {
	if strings.TrimSpace(id) == "" {
		return nil, fmt.Errorf("asset required")
	}
	return t.run.client.Do(ctx, t.run.request.Principal, http.MethodPost, "/internal/v1/assets/context", map[string]any{"asset_refs": []app.AssetRef{{AssetID: id}}, "level": level}, "")
}

func (t *assetTool) record(id, action string) {
	t.run.mu.Lock()
	defer t.run.mu.Unlock()
	if t.run.resources == nil {
		t.run.resources = map[string]ResourceCheck{}
	}
	t.run.resources["ASSET:"+id+":"+action] = ResourceCheck{"ASSET", id, action}
}
