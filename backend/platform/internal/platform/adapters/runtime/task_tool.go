package runtime

import (
	"context"
	"encoding/json"
	"fmt"
	"strings"
	"sync"

	app "github.com/Tencent/WeKnora/internal/platform/applications"
)

// taskTool exposes D/E's single-step TaskEnvelope to F/G for capabilities that
// are not covered by the asset discovery/context/relational helper tools.
// The model supplies only the logical capability payload; identity, scope,
// version, ConfigRef and correlation authority remain server-bound.
type taskTool struct {
	mu  sync.Mutex
	run *serviceTool
}

func (*taskTool) Name() string { return "cognitive_execute_task" }

func (t *taskTool) Description() string {
	if t.run != nil && t.run.contextV2() {
		return "执行一个已授权的结构化单步任务。BASIC_METRIC 的 payload 为 {parameters, dimensions, filters}，BASIC_RULE 的 payload 为 {inputs}，只填 v2 上下文中 input_status 为 DESCRIBED 的声明参数。GRAPH_QUERY 和 DOCUMENT_RETRIEVAL 沿用各自的逻辑载荷。不接受 SQL、SPARQL、URL、身份、版本、ConfigRef 或 Mapping。"
	}
	return "执行一个已授权的结构化单步任务。只接受 BASIC_METRIC、BASIC_RULE、GRAPH_QUERY 或 DOCUMENT_RETRIEVAL，不接受 SQL、SPARQL、URL、身份、版本、ConfigRef 或 Mapping。"
}

func (*taskTool) Parameters() json.RawMessage {
	return json.RawMessage(`{"type":"object","additionalProperties":false,"required":["capability_type","asset_id","payload"],"properties":{"capability_type":{"type":"string","enum":["BASIC_METRIC","BASIC_RULE","GRAPH_QUERY","DOCUMENT_RETRIEVAL"]},"asset_id":{"type":"string","minLength":1,"maxLength":128},"payload":{"type":"object"},"plan_step_key":{"type":"string","maxLength":64}}}`)
}

func (t *taskTool) Execute(ctx context.Context, args json.RawMessage) (*ToolResult, error) {
	t.mu.Lock()
	defer t.mu.Unlock()
	fail := func(err error) (*ToolResult, error) {
		t.run.mu.Lock()
		t.run.failure = err
		t.run.mu.Unlock()
		return nil, fmt.Errorf("结构化任务执行失败；未生成业务结论")
	}
	soft := func(message string) (*ToolResult, error) {
		return &ToolResult{Success: false, Output: message}, nil
	}
	var input struct {
		CapabilityType string          `json:"capability_type"`
		AssetID        string          `json:"asset_id"`
		Payload        json.RawMessage `json:"payload"`
		PlanStepKey    string          `json:"plan_step_key"`
	}
	if strictDecode(args, &input) != nil || !taskCapabilitySupported(input.CapabilityType) ||
		strings.TrimSpace(input.AssetID) == "" || len(input.AssetID) > 128 ||
		len(input.PlanStepKey) > 64 || len(input.Payload) == 0 ||
		len(input.Payload) > 32<<10 || !isJSONObject(input.Payload) ||
		app.ContainsForbiddenPlanInput(input.Payload) {
		return soft("invalid structured task; provide an authorized asset, supported capability and logical payload only")
	}
	t.run.mu.Lock()
	if t.run.failure != nil || t.run.calls >= 8 {
		t.run.mu.Unlock()
		return nil, fmt.Errorf("原工具未成功或达到调用上限，禁止继续派发")
	}
	t.run.calls++
	t.run.mu.Unlock()
	stepID, err := t.run.beginPlanStep(ctx, input.PlanStepKey, input.CapabilityType, input.AssetID)
	if err != nil {
		return soft("plan step correlation is unavailable for this task; omit plan_step_key or create a plan first")
	}
	selection := &assetTool{run: t.run}
	if !selection.allowed(input.AssetID, "execution.invoke") ||
		!selection.allowed(input.AssetID, "asset.context.read") {
		if err := t.run.finishPlanStep(ctx, input.PlanStepKey, app.PlanStepFailed, "", "", "", "", "", "AUTHORIZATION_DENIED"); err != nil {
			return fail(err)
		}
		return t.run.refuse(outcomeExecution, app.OutcomeDenied, "task asset is not selected or not authorized for execution")
	}
	contextRaw, err := t.run.assetContext(ctx, input.AssetID, "EXECUTION_CONTEXT")
	if err != nil {
		t.run.releasePlanStep(ctx, input.PlanStepKey)
		return t.run.refuseA4(outcomeExecution, err, "task execution context is unavailable; no task was dispatched")
	}
	var executionContext struct {
		Items []struct {
			ID      string `json:"asset_id"`
			Version string `json:"resolved_version"`
			Ready   string `json:"execution_readiness"`
		} `json:"items"`
	}
	if json.Unmarshal(contextRaw, &executionContext) != nil ||
		len(executionContext.Items) != 1 ||
		executionContext.Items[0].ID != input.AssetID ||
		executionContext.Items[0].Version == "" ||
		executionContext.Items[0].Ready != "READY" {
		t.run.releasePlanStep(ctx, input.PlanStepKey)
		return t.run.refuse(outcomeExecution, app.OutcomeNotReady, "task execution context is not ready; no task was dispatched")
	}
	if t.run.contextV2() && (input.CapabilityType == "BASIC_METRIC" || input.CapabilityType == "BASIC_RULE") {
		if problem, status := t.run.checkFormalPayload(ctx, input.CapabilityType, input.AssetID, input.Payload); problem != "" {
			t.run.releasePlanStep(ctx, input.PlanStepKey)
			if status == "" {
				return soft(problem)
			}
			return t.run.refuse(outcomeExecution, status, problem)
		}
	}
	callID := executionToolCallID(ctx)
	body := map[string]any{
		"capability_type":   input.CapabilityType,
		"target":            map[string]string{"asset_id": input.AssetID},
		"payload":           input.Payload,
		"execution_options": map[string]int{"max_rows": 100},
		"principal_context": executionPrincipalContext(t.run.request.Principal),
		"correlation_context": map[string]string{
			"turn_id":                t.run.request.Principal.TurnID,
			"application_release_id": t.run.request.Release.ID,
			"assistant_message_id":   t.run.request.MessageID,
			"tool_call_id":           callID,
		},
	}
	t.run.addPlanCorrelation(body, stepID, input.PlanStepKey)
	raw, err := t.run.dispatchExecution(
		ctx, "DIRECT_EXECUTION", "ASSET", input.AssetID,
		"/internal/v1/executions", body, callID, t.Name(),
	)
	if err != nil {
		t.run.finishPlanDispatchError(ctx, input.PlanStepKey, err)
		if result := t.run.rejectedExecutionResult(err, "ASSET", input.AssetID); result != nil {
			t.run.noteRejection(outcomeExecution, err)
			return result, nil
		}
		return fail(err)
	}
	var output struct {
		ID     string          `json:"execution_id"`
		Status string          `json:"status"`
		Result json.RawMessage `json:"result"`
	}
	if json.Unmarshal(raw, &output) != nil || output.ID == "" || !knownExecutionResultStatus(output.Status) ||
		!selection.allowed(input.AssetID, "execution.invoke") ||
		!selection.allowed(input.AssetID, "asset.context.read") {
		_ = t.run.finishPlanStep(ctx, input.PlanStepKey, app.PlanStepFailed, "", "", "", "", "", "CAPABILITY_UNAVAILABLE")
		return fail(fmt.Errorf("task failed or authorization changed"))
	}
	t.run.noteExecution(input.AssetID, output.Status, output.ID)
	answerRaw := directExecutionAnswer(input.AssetID, output.ID, output.Status, output.Result)
	t.run.mu.Lock()
	if t.run.resources == nil {
		t.run.resources = map[string]ResourceCheck{}
	}
	t.run.resources["ASSET:"+input.AssetID+":execution.invoke"] = ResourceCheck{
		Type: "ASSET", ID: input.AssetID, Action: "execution.invoke",
	}
	t.run.resources["ASSET:"+input.AssetID+":asset.context.read"] = ResourceCheck{
		Type: "ASSET", ID: input.AssetID, Action: "asset.context.read",
	}
	t.run.last = answerRaw
	t.run.executionID = output.ID
	t.run.executionIDs = append(t.run.executionIDs, output.ID)
	t.run.mu.Unlock()
	if err := t.run.finishPlanStep(
		ctx, input.PlanStepKey, planStepStatusForExecution(output.Status), output.ID, output.ID,
		"", resultDigest(output.Result), "", "",
	); err != nil {
		return fail(err)
	}
	return &ToolResult{Success: output.Status != "FAILED", Output: string(raw)}, nil
}

func taskCapabilitySupported(capability string) bool {
	switch capability {
	case "BASIC_METRIC", "BASIC_RULE", "GRAPH_QUERY", "DOCUMENT_RETRIEVAL":
		return true
	default:
		return false
	}
}

func isJSONObject(raw json.RawMessage) bool {
	trimmed := strings.TrimSpace(string(raw))
	return strings.HasPrefix(trimmed, "{") && json.Valid(raw)
}
