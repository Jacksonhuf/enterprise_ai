//go:build !cognara_standalone

package runtime

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"

	upstream "github.com/Tencent/WeKnora/internal/agent"
	"github.com/Tencent/WeKnora/internal/agent/tools"
	"github.com/Tencent/WeKnora/internal/models/chat"
	app "github.com/Tencent/WeKnora/internal/platform/applications"
	"github.com/Tencent/WeKnora/internal/platform/connectors/cognitive"
	"github.com/Tencent/WeKnora/internal/types"
)

func (e *Engine) Run(ctx context.Context, r Request) (Result, error) {
	model, usage, err := e.resolveModel(ctx, r.Release.Config.ModelPrompt.ModelID)
	if err != nil {
		return Result{ModelUsage: ProviderUsage{Status: UsageStatusUnknown}}, err
	}
	registry := tools.NewToolRegistry()
	tool := &serviceTool{
		client: e.Client, a4: e.ABC, plan: app.CloneExecutionPlan(e.Plan),
		savePlan: e.RecordPlan, savePlanState: e.SavePlanState, request: r, authorize: e.Authorize,
		cache: map[string]json.RawMessage{}, resources: map[string]ResourceCheck{},
		recordCall: e.RecordCall,
	}
	historyStart := max(0, len(r.Session.Messages)-20)
	safeHistory := true
	historyResources := map[string]ResourceCheck{}
	for _, message := range r.Session.Messages[historyStart:] {
		if message.ContentRedacted {
			continue
		}
		if message.Role == "assistant" && message.AuthorizationProfile != 1 {
			safeHistory = false
			continue
		}
		for _, c := range message.Resources {
			if e.Authorize == nil || !e.Authorize(r.Principal, c.Type, c.ID, c.Action) {
				return Result{}, fmt.Errorf("history authorization changed")
			}
			historyResources[c.Type+":"+c.ID+":"+c.Action] = c
		}
	}
	tool.historyResources = historyResources
	if e.RecordContinuation != nil || e.CheckRun != nil {
		model = &continuationModel{inner: model, tool: tool, save: e.RecordContinuation, unsupportedHistory: !safeHistory, check: e.CheckRun}
	}
	for _, name := range r.Release.Config.CapabilityRefs.ToolNames {
		if name == tool.Name() {
			registry.RegisterTool(tool)
		} else if name == "cognitive_update_plan" {
			registry.RegisterTool(&planTool{run: tool})
		} else if name == "cognitive_discover_assets" || name == "cognitive_get_asset_context" || name == "cognitive_execute" || name == "cognitive_execute_relational" {
			registry.RegisterTool(&assetTool{kind: name, run: tool})
		} else if name == "cognitive_execute_task" {
			registry.RegisterTool(&taskTool{run: tool})
		}
	}
	cfg := &types.AgentConfig{MaxIterations: 5, MaxContextTokens: 32000, AllowedTools: append([]string(nil), r.Release.Config.CapabilityRefs.ToolNames...), MultiTurnEnabled: true, UseCustomSystemPrompt: true, SystemPrompt: r.Release.Config.ModelPrompt.Prompt}
	prompt := runtimePrompt(r.Release.Config.ModelPrompt.Prompt)
	engine := upstream.NewAgentEngine(cfg, model, registry, nil, nil, nil, r.Session.ID, prompt)
	if engine == nil {
		return Result{}, fmt.Errorf("agent initialization failed")
	}
	history := []chat.Message{}
	for _, m := range r.Session.Messages[historyStart:] {
		content := m.Content
		if m.Role == "assistant" && m.AuthorizationProfile != 1 && !m.ContentRedacted {
			content = "旧版本业务消息缺少完整资源来源，未载入本次模型上下文。"
		}
		history = append(history, chat.Message{Role: m.Role, Content: content})
	}
	state, err := engine.Execute(ctx, r.Session.ID, r.MessageID, r.Query, history)
	if err != nil || state == nil || !state.IsComplete {
		tool.mu.Lock()
		toolFailure := tool.failure
		tool.mu.Unlock()
		var remote *cognitive.RemoteError
		if errors.As(toolFailure, &remote) && terminalRemoteRejection(remote.Status) {
			return Result{}, &ToolRejectedError{Status: remote.Status, Code: remoteRejectionCode(remote.Body)}
		}
		if lastModelErr := usage.LastError(); lastModelErr != nil {
			return Result{ModelUsage: usage.Snapshot()}, fmt.Errorf("agent execution incomplete: %w", lastModelErr)
		}
		if ctx.Err() != nil {
			return Result{ModelUsage: usage.Snapshot()}, fmt.Errorf("agent execution incomplete: %w", ClassifyModelError(ctx, ctx.Err()))
		}
		return Result{ModelUsage: usage.Snapshot()}, fmt.Errorf("agent execution incomplete")
	}
	tool.mu.Lock()
	defer tool.mu.Unlock()
	if tool.failure != nil {
		return Result{ModelUsage: usage.Snapshot()}, tool.failure
	}
	planID, planRevision := "", 0
	if tool.plan != nil {
		planID, planRevision = tool.plan.ID, tool.plan.Revision
	}
	if len(tool.resources) == 0 && (len(tool.last) == 0 || tool.executionID == "") && planID == "" && !r.AllowUnexecutedAnswer {
		return Result{Content: "本轮未取得已授权服务或正式指标的执行结果，尚不能生成业务结论。请明确业务对象、目标数量及需要调用的能力。", ModelUsage: usage.Snapshot()}, nil
	}
	if state.FinalAnswer == "" {
		return Result{ModelUsage: usage.Snapshot()}, fmt.Errorf("empty agent answer")
	}
	checks := []ResourceCheck{}
	for _, c := range tool.resources {
		if e.Authorize == nil || !e.Authorize(r.Principal, c.Type, c.ID, c.Action) {
			return Result{ModelUsage: usage.Snapshot()}, fmt.Errorf("authorization changed before answer")
		}
		checks = append(checks, c)
	}
	inherited := make([]ResourceCheck, 0, len(historyResources))
	for _, c := range historyResources {
		inherited = append(inherited, c)
	}
	return Result{
		Content: state.FinalAnswer, ServiceResult: tool.last,
		ExecutionID: tool.executionID, ExecutionIDs: append([]string(nil), tool.executionIDs...),
		PlanID: planID, PlanRevision: planRevision,
		CheckedResources: checks,
		HistoryResources: inherited,
		ModelUsage:       usage.Snapshot(),
	}, nil
}

// ContinueRun resumes a controlled tool loop after the trusted API layer has
// reconciled all outstanding execution receipts.
func (e *Engine) ContinueRun(
	ctx context.Context,
	r Request,
	c app.ModelContinuation,
	query string,
) (Result, error) {
	messages, err := ContinuationMessages(c)
	if err != nil {
		return Result{}, err
	}
	rounds, calls, err := ContinuationBudget(c)
	if err != nil || rounds >= 5 {
		return Result{}, fmt.Errorf("continuation model budget exhausted")
	}
	model, usage, err := e.resolveModel(ctx, r.Release.Config.ModelPrompt.ModelID)
	if err != nil {
		return Result{ModelUsage: ProviderUsage{Status: UsageStatusUnknown}}, err
	}
	registry := tools.NewToolRegistry()
	resources := map[string]ResourceCheck{}
	for _, resource := range c.Resources {
		if e.Authorize == nil || !e.Authorize(r.Principal, resource.Type, resource.ID, resource.Action) {
			return Result{}, fmt.Errorf("continuation authorization changed")
		}
		resources[resource.Type+":"+resource.ID+":"+resource.Action] = resource
	}
	tool := &serviceTool{
		client: e.Client, a4: e.ABC, request: r, authorize: e.Authorize,
		plan: func() *app.ExecutionPlan {
			if c.Plan != nil {
				return app.CloneExecutionPlan(c.Plan)
			}
			return app.CloneExecutionPlan(e.Plan)
		}(),
		savePlan:      e.RecordPlan,
		savePlanState: e.SavePlanState,
		cache:         map[string]json.RawMessage{}, resources: resources,
		recordCall: e.RecordCall,
		last:       append(json.RawMessage(nil), c.Result...), executionID: c.ExecutionID,
		executionIDs: append([]string(nil), c.ExecutionIDs...),
		calls:        calls, receiptCalls: c.CallCount,
	}
	model = &continuationModel{inner: model, tool: tool, save: e.RecordContinuation, check: e.CheckRun}
	for _, name := range r.Release.Config.CapabilityRefs.ToolNames {
		if name == tool.Name() {
			registry.RegisterTool(tool)
		} else if name == "cognitive_update_plan" {
			registry.RegisterTool(&planTool{run: tool})
		} else if name == "cognitive_discover_assets" ||
			name == "cognitive_get_asset_context" ||
			name == "cognitive_execute" || name == "cognitive_execute_relational" {
			registry.RegisterTool(&assetTool{kind: name, run: tool})
		} else if name == "cognitive_execute_task" {
			registry.RegisterTool(&taskTool{run: tool})
		}
	}
	cfg := &types.AgentConfig{
		MaxIterations: 5 - rounds, MaxContextTokens: 32000,
		AllowedTools:     append([]string(nil), r.Release.Config.CapabilityRefs.ToolNames...),
		MultiTurnEnabled: true, UseCustomSystemPrompt: true,
		SystemPrompt: r.Release.Config.ModelPrompt.Prompt,
	}
	prompt := runtimePrompt(r.Release.Config.ModelPrompt.Prompt)
	engine := upstream.NewAgentEngine(cfg, model, registry, nil, nil, nil, r.Session.ID, prompt)
	if engine == nil {
		return Result{}, fmt.Errorf("agent continuation initialization failed")
	}
	state, err := engine.Continue(ctx, r.Session.ID, r.MessageID, query, messages)
	if err != nil || state == nil || !state.IsComplete {
		if lastModelErr := usage.LastError(); lastModelErr != nil {
			return Result{ModelUsage: usage.Snapshot()}, fmt.Errorf("agent continuation incomplete: %w", lastModelErr)
		}
		return Result{ModelUsage: usage.Snapshot()}, fmt.Errorf("agent continuation incomplete")
	}
	tool.mu.Lock()
	defer tool.mu.Unlock()
	planID, planRevision := "", 0
	if tool.plan != nil {
		planID, planRevision = tool.plan.ID, tool.plan.Revision
	}
	if tool.failure != nil || (len(tool.last) == 0 || tool.executionID == "") && planID == "" || state.FinalAnswer == "" {
		return Result{ModelUsage: usage.Snapshot()}, fmt.Errorf("agent continuation has no verified result")
	}
	checks := make([]ResourceCheck, 0, len(tool.resources))
	for _, resource := range tool.resources {
		if e.Authorize == nil || !e.Authorize(r.Principal, resource.Type, resource.ID, resource.Action) {
			return Result{ModelUsage: usage.Snapshot()}, fmt.Errorf("authorization changed before continued answer")
		}
		checks = append(checks, resource)
	}
	return Result{
		Content: state.FinalAnswer, ServiceResult: append(json.RawMessage(nil), tool.last...),
		ExecutionID: tool.executionID, ExecutionIDs: append([]string(nil), tool.executionIDs...),
		PlanID: planID, PlanRevision: planRevision,
		CheckedResources: checks, ModelUsage: usage.Snapshot(),
	}, nil
}

func executionToolCallID(ctx context.Context) string {
	if id := ToolCallIDFrom(ctx); id != "" {
		return id
	}
	if exec, ok := tools.ToolExecFromContext(ctx); ok && exec.ToolCallID != "" {
		return exec.ToolCallID
	}
	return app.ID("tool")
}
