package runtime

import (
	"encoding/json"
	"fmt"

	app "github.com/Tencent/WeKnora/internal/platform/applications"
	"github.com/Tencent/WeKnora/internal/platform/governance"
)

func (e *Engine) newServiceTool(r Request) *serviceTool {
	return &serviceTool{
		client: e.Client, a4: e.ABC, plan: app.CloneExecutionPlan(e.Plan),
		savePlan: e.RecordPlan, savePlanState: e.SavePlanState, request: r, authorize: e.Authorize,
		cache: map[string]json.RawMessage{}, resources: map[string]ResourceCheck{},
		recordCall: e.RecordCall,
	}
}

func registerReleaseTools(register func(loopTool), tool *serviceTool, names []string) {
	if register == nil || tool == nil {
		return
	}
	for _, name := range names {
		switch name {
		case tool.Name():
			register(tool)
		case "cognitive_update_plan":
			register(&planTool{run: tool})
		case "cognitive_discover_assets", "cognitive_get_asset_context", "cognitive_execute", "cognitive_execute_relational":
			register(&assetTool{kind: name, run: tool})
		case "cognitive_execute_task":
			register(&taskTool{run: tool})
		}
	}
}

func seedHistoryResources(e *Engine, r Request, tool *serviceTool, historyStart int) (safeHistory bool, err error) {
	safeHistory = true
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
				return false, fmt.Errorf("history authorization changed")
			}
			tool.resources[c.Type+":"+c.ID+":"+c.Action] = c
		}
	}
	return safeHistory, nil
}

func packControlledResult(
	tool *serviceTool,
	answer string,
	usage ProviderUsage,
	authorize func(governance.Principal, string, string, string) bool,
	principal governance.Principal,
	allowEmptyGuidance bool,
) (Result, error) {
	if tool == nil {
		return Result{ModelUsage: usage}, fmt.Errorf("missing controlled tool state")
	}
	tool.mu.Lock()
	defer tool.mu.Unlock()
	if tool.failure != nil {
		return Result{ModelUsage: usage}, tool.failure
	}
	planID, planRevision := "", 0
	if tool.plan != nil {
		planID, planRevision = tool.plan.ID, tool.plan.Revision
	}
	if len(tool.resources) == 0 && (len(tool.last) == 0 || tool.executionID == "") && planID == "" {
		if allowEmptyGuidance {
			return Result{
				Content:    "本轮未取得已授权服务或正式指标的执行结果，尚不能生成业务结论。请明确业务对象、目标数量及需要调用的能力。",
				ModelUsage: usage,
			}, nil
		}
		return Result{ModelUsage: usage}, fmt.Errorf("agent continuation has no verified result")
	}
	if answer == "" {
		return Result{ModelUsage: usage}, fmt.Errorf("empty agent answer")
	}
	checks := make([]ResourceCheck, 0, len(tool.resources))
	for _, c := range tool.resources {
		if authorize == nil || !authorize(principal, c.Type, c.ID, c.Action) {
			return Result{ModelUsage: usage}, fmt.Errorf("authorization changed before answer")
		}
		checks = append(checks, c)
	}
	return Result{
		Content: answer, ServiceResult: append(json.RawMessage(nil), tool.last...),
		ExecutionID: tool.executionID, ExecutionIDs: append([]string(nil), tool.executionIDs...),
		PlanID: planID, PlanRevision: planRevision,
		CheckedResources: checks, ModelUsage: usage,
	}, nil
}
