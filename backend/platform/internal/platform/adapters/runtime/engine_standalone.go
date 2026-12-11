//go:build cognara_standalone

package runtime

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"

	"github.com/Tencent/WeKnora/internal/models/chat"
	app "github.com/Tencent/WeKnora/internal/platform/applications"
	"github.com/Tencent/WeKnora/internal/platform/connectors/cognitive"
)

func (e *Engine) Run(ctx context.Context, r Request) (Result, error) {
	model, usage, err := e.resolveModel(ctx, r.Release.Config.ModelPrompt.ModelID)
	if err != nil {
		return Result{ModelUsage: ProviderUsage{Status: UsageStatusUnknown}}, err
	}
	registry := newNativeRegistry()
	tool := e.newServiceTool(r)
	historyStart := max(0, len(r.Session.Messages)-20)
	safeHistory, err := seedHistoryResources(e, r, tool, historyStart)
	if err != nil {
		return Result{}, err
	}
	if e.RecordContinuation != nil || e.CheckRun != nil {
		model = &continuationModel{inner: model, tool: tool, save: e.RecordContinuation, unsupportedHistory: !safeHistory, check: e.CheckRun}
	}
	registerReleaseTools(registry.Register, tool, r.Release.Config.CapabilityRefs.ToolNames)
	prompt := runtimePrompt(r.Release.Config.ModelPrompt.Prompt)
	history := make([]chat.Message, 0, len(r.Session.Messages[historyStart:]))
	for _, m := range r.Session.Messages[historyStart:] {
		content := m.Content
		if m.Role == "assistant" && m.AuthorizationProfile != 1 && !m.ContentRedacted {
			content = "旧版本业务消息缺少完整资源来源，未载入本次模型上下文。"
		}
		history = append(history, chat.Message{Role: m.Role, Content: content})
	}
	state, err := runNativeAgentLoop(ctx, model, prompt, history, r.Query, nil, registry, 5)
	if err != nil || state == nil || !state.Complete {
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
		if err != nil {
			return Result{ModelUsage: usage.Snapshot()}, fmt.Errorf("agent execution incomplete: %w", err)
		}
		return Result{ModelUsage: usage.Snapshot()}, fmt.Errorf("agent execution incomplete")
	}
	return packControlledResult(tool, state.FinalAnswer, usage.Snapshot(), e.Authorize, r.Principal, true)
}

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
	registry := newNativeRegistry()
	registerReleaseTools(registry.Register, tool, r.Release.Config.CapabilityRefs.ToolNames)
	prompt := runtimePrompt(r.Release.Config.ModelPrompt.Prompt)
	state, err := runNativeAgentLoop(ctx, model, prompt, nil, query, messages, registry, 5-rounds)
	if err != nil || state == nil || !state.Complete {
		if lastModelErr := usage.LastError(); lastModelErr != nil {
			return Result{ModelUsage: usage.Snapshot()}, fmt.Errorf("agent continuation incomplete: %w", lastModelErr)
		}
		if err != nil {
			return Result{ModelUsage: usage.Snapshot()}, fmt.Errorf("agent continuation incomplete: %w", err)
		}
		return Result{ModelUsage: usage.Snapshot()}, fmt.Errorf("agent continuation incomplete")
	}
	return packControlledResult(tool, state.FinalAnswer, usage.Snapshot(), e.Authorize, r.Principal, false)
}

func executionToolCallID(ctx context.Context) string {
	if id := ToolCallIDFrom(ctx); id != "" {
		return id
	}
	return app.ID("tool")
}
