package runtime

import (
	"context"
	"crypto/sha256"
	"encoding/json"
	"fmt"
	"time"

	app "github.com/Tencent/WeKnora/internal/platform/applications"
)

func resultDigest(raw []byte) string {
	sum := sha256.Sum256(raw)
	return fmt.Sprintf("sha256:%x", sum[:])
}

type planTool struct {
	run *serviceTool
}

func (*planTool) Name() string { return "cognitive_update_plan" }

func (*planTool) Description() string {
	return "创建或修订当前轮次的受限多步分析计划。只记录结构化计划和依赖，不执行业务步骤，不能指定身份、版本、配置或执行结果。"
}

func (*planTool) Parameters() json.RawMessage {
	return json.RawMessage(`{"type":"object","additionalProperties":false,"required":["expected_revision","reason","steps"],"properties":{"expected_revision":{"type":"integer","minimum":0,"maximum":3},"reason":{"type":"string","minLength":1,"maxLength":200},"steps":{"type":"array","minItems":1,"maxItems":8,"items":{"type":"object","additionalProperties":false,"required":["key","title","capability_type"],"properties":{"key":{"type":"string","minLength":1,"maxLength":64},"title":{"type":"string","minLength":1,"maxLength":160},"capability_type":{"type":"string","enum":["ASSET_DISCOVERY","ASSET_CONTEXT","RELATIONAL_SEMANTIC_QUERY","BASIC_METRIC","BASIC_RULE","GRAPH_QUERY","DOCUMENT_RETRIEVAL","SERVICE_EXECUTION"]},"asset_id":{"type":"string","maxLength":128},"depends_on":{"type":"array","maxItems":8,"items":{"type":"string","maxLength":64}},"input_refs":{"type":"array","maxItems":8,"items":{"type":"string","maxLength":128}},"logical_inputs":{"type":"object"}}}}}}`)
}

func (t *planTool) Execute(ctx context.Context, args json.RawMessage) (*ToolResult, error) {
	var draft app.PlanRevisionDraft
	if strictDecode(args, &draft) != nil {
		return t.fail(fmt.Errorf("invalid plan arguments"))
	}
	if err := app.ValidatePlanRevisionDraft(draft); err != nil {
		return t.fail(err)
	}
	t.run.mu.Lock()
	if t.run.failure != nil || t.run.calls >= 8 {
		t.run.mu.Unlock()
		return t.fail(fmt.Errorf("tool budget exceeded"))
	}
	t.run.calls++
	savePlan := t.run.savePlan
	t.run.mu.Unlock()
	if savePlan == nil {
		return t.fail(fmt.Errorf("plan persistence is unavailable"))
	}
	plan, err := savePlan(ctx, draft)
	if err != nil {
		return t.fail(err)
	}
	if plan == nil {
		return t.fail(fmt.Errorf("plan persistence returned no plan"))
	}
	t.run.mu.Lock()
	t.run.plan = app.CloneExecutionPlan(plan)
	t.run.mu.Unlock()
	output, err := json.Marshal(map[string]any{
		"plan_id": plan.ID, "revision": plan.Revision, "status": plan.Status,
		"steps": func() []map[string]any {
			steps := make([]map[string]any, 0, len(plan.Steps))
			for _, step := range plan.Steps {
				steps = append(steps, map[string]any{
					"step_id": step.ID, "key": step.Key, "title": step.Title,
					"capability_type": step.CapabilityType, "status": step.Status,
					"depends_on": step.DependsOn,
				})
			}
			return steps
		}(),
	})
	if err != nil {
		return t.fail(err)
	}
	return &ToolResult{Success: true, Output: string(output)}, nil
}

func (t *planTool) fail(err error) (*ToolResult, error) {
	t.run.mu.Lock()
	t.run.failure = err
	t.run.mu.Unlock()
	return nil, fmt.Errorf("计划模型更新失败；未生成业务结论")
}

func (t *serviceTool) planID() string {
	t.mu.Lock()
	defer t.mu.Unlock()
	if t.plan == nil {
		return ""
	}
	return t.plan.ID
}

func (t *serviceTool) planRevision() int {
	t.mu.Lock()
	defer t.mu.Unlock()
	if t.plan == nil {
		return 0
	}
	return t.plan.Revision
}

func (t *serviceTool) beginPlanStep(ctx context.Context, key, capability, assetID string) (string, error) {
	if key == "" {
		return "", nil
	}
	t.mu.Lock()
	if t.plan == nil || t.savePlanState == nil {
		t.mu.Unlock()
		// Models often invent plan_step_key before creating a plan. Ignore the
		// orphan key so authorized tools can still run without correlation.
		return "", nil
	}
	plan := app.CloneExecutionPlan(t.plan)
	var selected *app.PlanStep
	byKey := map[string]*app.PlanStep{}
	for index := range plan.Steps {
		step := &plan.Steps[index]
		byKey[step.Key] = step
		if step.Key == key {
			selected = step
		}
	}
	if selected == nil || selected.CapabilityType != capability ||
		(assetID != "" && selected.AssetID != "" && selected.AssetID != assetID) {
		t.mu.Unlock()
		return "", fmt.Errorf("plan step does not match execution target")
	}
	if selected.Status != app.PlanStepPending && selected.Status != app.PlanStepReady {
		t.mu.Unlock()
		return "", fmt.Errorf("plan step is not executable")
	}
	for _, dependency := range selected.DependsOn {
		step := byKey[dependency]
		if step == nil || !app.PlanStepSuccessful(step.Status) {
			t.mu.Unlock()
			return "", fmt.Errorf("plan step dependency is not satisfied")
		}
	}
	selected.Status = app.PlanStepRunning
	selected.Attempt++
	selected.ToolCallID = executionToolCallID(ctx)
	plan.Usage.StepsStarted++
	plan.Usage.ToolCalls++
	plan.Status = app.PlanStatusRunning
	save := t.savePlanState
	t.mu.Unlock()
	if err := save(ctx, plan); err != nil {
		t.mu.Lock()
		t.failure = err
		t.mu.Unlock()
		return "", err
	}
	t.mu.Lock()
	t.plan = plan
	t.mu.Unlock()
	return selected.ID, nil
}

func (t *serviceTool) finishPlanStep(
	ctx context.Context,
	key, status, executionID, evidenceID, resultRef, resultDigest, summary, errorCode string,
) error {
	if key == "" {
		return nil
	}
	t.mu.Lock()
	if t.plan == nil || t.savePlanState == nil {
		t.mu.Unlock()
		return nil
	}
	plan := app.CloneExecutionPlan(t.plan)
	var selected *app.PlanStep
	for index := range plan.Steps {
		if plan.Steps[index].Key == key {
			selected = &plan.Steps[index]
			break
		}
	}
	if selected == nil || selected.Status != app.PlanStepRunning {
		t.mu.Unlock()
		return fmt.Errorf("plan step outcome does not match a running step")
	}
	selected.Status = status
	selected.ExecutionID = executionID
	selected.EvidenceRef = evidenceID
	selected.ResultRef = resultRef
	selected.ResultDigest = resultDigest
	selected.ResultSummary = summary
	selected.ErrorCode = errorCode
	if !app.PlanStepSuccessful(status) && status != app.PlanStepWaitingInput {
		app.SkipPlanStepDependents(plan, key)
	}
	app.RecomputePlanStatus(plan)
	save := t.savePlanState
	t.mu.Unlock()
	if err := save(ctx, plan); err != nil {
		t.mu.Lock()
		t.failure = err
		t.mu.Unlock()
		return err
	}
	t.mu.Lock()
	t.plan = plan
	t.mu.Unlock()
	return nil
}

func (t *serviceTool) finishPlanDispatchError(ctx context.Context, key string, dispatchErr error) {
	if key == "" {
		return
	}
	status := app.PlanStepFailed
	errorCode := "CAPABILITY_UNAVAILABLE"
	if uncertainDispatch(dispatchErr) {
		status = app.PlanStepUncertain
		errorCode = "EXECUTION_UNCERTAIN"
	}
	safeCtx, cancel := context.WithTimeout(context.WithoutCancel(ctx), 5*time.Second)
	defer cancel()
	_ = t.finishPlanStep(safeCtx, key, status, "", "", "", "", "", errorCode)
}

// releasePlanStep resets a RUNNING step to READY after a recoverable soft
// reject that never dispatched. Models may retry the same plan_step_key.
func (t *serviceTool) releasePlanStep(ctx context.Context, key string) {
	if key == "" {
		return
	}
	t.mu.Lock()
	if t.plan == nil || t.savePlanState == nil {
		t.mu.Unlock()
		return
	}
	plan := app.CloneExecutionPlan(t.plan)
	var selected *app.PlanStep
	for index := range plan.Steps {
		if plan.Steps[index].Key == key {
			selected = &plan.Steps[index]
			break
		}
	}
	if selected == nil || selected.Status != app.PlanStepRunning {
		t.mu.Unlock()
		return
	}
	selected.Status = app.PlanStepReady
	selected.ToolCallID = ""
	selected.ErrorCode = ""
	app.RecomputePlanStatus(plan)
	save := t.savePlanState
	t.mu.Unlock()
	safeCtx, cancel := context.WithTimeout(context.WithoutCancel(ctx), 5*time.Second)
	defer cancel()
	if err := save(safeCtx, plan); err != nil {
		t.mu.Lock()
		t.failure = err
		t.mu.Unlock()
		return
	}
	t.mu.Lock()
	t.plan = plan
	t.mu.Unlock()
}

// addPlanCorrelation adds the optional public correlation fields accepted by
// D/E. Plan structure, dependencies and logical inputs remain F/G-owned.
func (t *serviceTool) addPlanCorrelation(body map[string]any, stepID, stepKey string) {
	if body == nil || stepID == "" || stepKey == "" {
		return
	}
	t.mu.Lock()
	defer t.mu.Unlock()
	if t.plan == nil {
		return
	}
	for index := range t.plan.Steps {
		step := t.plan.Steps[index]
		if step.ID != stepID {
			continue
		}
		body["plan"] = map[string]any{
			"plan_id": t.plan.ID, "revision": t.plan.Revision,
		}
		body["step"] = map[string]any{
			"step_id": step.ID, "index": index + 1,
		}
		if correlation, ok := body["correlation_context"].(map[string]string); ok {
			correlation["plan_step_key"] = stepKey
		}
		return
	}
}
