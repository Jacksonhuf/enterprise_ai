package api

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"net/http"
	"reflect"
	"time"

	agentruntime "github.com/Tencent/WeKnora/internal/platform/adapters/runtime"
	app "github.com/Tencent/WeKnora/internal/platform/applications"
	"github.com/Tencent/WeKnora/internal/platform/governance"
	"github.com/Tencent/WeKnora/internal/platform/llm/chat"
)

func continuationSession(session app.Session, c app.ModelContinuation) app.Session {
	pending := *session.PendingToolTurn
	executionIDs := append([]string(nil), c.ExecutionIDs...)
	if len(executionIDs) == 0 && c.ExecutionID != "" {
		executionIDs = []string{c.ExecutionID}
	}
	planID, planRevision := "", 0
	if c.Plan != nil {
		planID, planRevision = c.Plan.ID, c.Plan.Revision
	}
	pending.PreparedAnswer = &app.Message{ID: pending.AssistantMessageID, SessionID: session.ID, Role: "assistant", Content: "continuation-validation", Completed: true,
		ReleaseID: pending.ReleaseID, TurnID: pending.TurnID, AuthorizationProfile: 1, Result: c.Result,
		ExecutionID: c.ExecutionID, ExecutionIDs: executionIDs,
		PlanID: planID, PlanRevision: planRevision, Resources: c.Resources}
	if len(c.HistoryResources) > 0 {
		pending.HistoryResources = append([]app.ResourceUse(nil), c.HistoryResources...)
	}
	pending.ReadOnlyEvidence = len(pending.Calls) == 0 && c.Plan != nil
	session.PendingToolTurn = &pending
	return session
}

func (s *Server) modelContinuationRecorder(p governance.Principal, session app.Session, turn string, disableTitle bool) func(context.Context, *app.ModelContinuation) error {
	return func(ctx context.Context, c *app.ModelContinuation) error {
		return s.applySessionMutation(ctx, func(st *app.State) error {
			v, ok := st.Sessions[session.ID]
			if !ok || v.OwnerID != p.UserID || v.TenantID != p.TenantID || v.AppID != p.ApplicationID || v.ActiveTurnID != turn || v.PendingToolTurn == nil || v.PendingToolTurn.PreparedAnswer != nil {
				return fail(409, "VERSION_INCOMPATIBLE", "模型检查点已变更")
			}
			if err := requireChatLease(v, session); err != nil {
				return err
			}
			pending := *v.PendingToolTurn
			pending.DisableTitle = disableTitle
			if c != nil {
				if err := agentruntime.ValidateContinuationReceipts(*c, pending.Calls); err != nil {
					// Incomplete boundaries are skipped the same way unsupported
					// transcripts are; aborting the live turn here blocks formal
					// LLM answers after a successful controlled execution.
					c = nil
				}
			}
			pending.Continuation = c
			v.PendingToolTurn = &pending
			if c != nil {
				check := continuationSession(v, *c)
				if err := validatePreparedModelAnswer(check); err != nil {
					return err
				}
				if err := s.authorizePreparedModelAnswer(*st, p, check); err != nil {
					return err
				}
			}
			v.UpdatedAt = app.Now()
			st.Sessions[v.ID] = v
			return nil
		})
	}
}

func (s *Server) resumeModelExplanation(w http.ResponseWriter, r *http.Request, p governance.Principal, session app.Session) error {
	ctx, cancel := context.WithCancel(r.Context())
	s.mu.Lock()
	if _, running := s.running[session.ID]; running {
		s.mu.Unlock()
		cancel()
		return fail(409, "REFERENCE_NOT_READY", "原轮次仍在执行")
	}
	s.running[session.ID] = cancel
	s.mu.Unlock()
	defer func() { cancel(); s.mu.Lock(); delete(s.running, session.ID); s.mu.Unlock() }()
	p.ApplicationID, p.ReleaseID, p.TurnID, p.Purpose = session.AppID, session.PendingToolTurn.ReleaseID, session.PendingToolTurn.TurnID, "execution_recovery"
	var err error
	session, err = s.rebuildPendingContinuation(r.Context(), p, session)
	if err != nil {
		return err
	}
	pending := session.PendingToolTurn
	c := pending.Continuation
	if c == nil || pending.ResumeAttempts >= 3 || c.CallCount != len(pending.Calls) {
		return fail(409, "REFERENCE_NOT_READY", "恢复上下文缺失或已达尝试上限")
	}
	if _, err := agentruntime.ContinuationMessages(*c); err != nil {
		return fail(409, "REFERENCE_NOT_READY", "不支持恢复该模型上下文")
	}
	check := continuationSession(session, *c)
	if err := validatePreparedModelAnswer(check); err != nil {
		return err
	}
	var release app.Release
	leaseID := app.ID("resume_lease")
	var leaseUntil int64
	if err := s.applySessionMutation(ctx, func(st *app.State) error {
		v, ok := st.Sessions[session.ID]
		if !ok || v.OwnerID != p.UserID || v.TenantID != p.TenantID || v.ActiveTurnID != pending.TurnID || !reflect.DeepEqual(v.PendingToolTurn, pending) {
			return fail(409, "VERSION_INCOMPATIBLE", "恢复上下文已变更")
		}
		if err := s.authorizePreparedModelAnswer(*st, p, check); err != nil {
			return err
		}
		if pending.ResumeLeaseID != "" || pending.ResumeLeaseUntil != 0 {
			if pending.ResumeLeaseID == "" || pending.ResumeLeaseUntil <= 0 {
				return fail(409, "REFERENCE_NOT_READY", "恢复租约不完整，需核实原请求")
			}
			if pending.ResumeLeaseUntil > time.Now().UnixMilli() {
				return fail(409, "REFERENCE_NOT_READY", "原恢复请求持有租约，请稍后查询")
			}
		}
		for _, candidate := range st.Apps[session.AppID].Releases {
			if candidate.ID == pending.ReleaseID {
				release = candidate
			}
		}
		next := *pending
		next.ResumeAttempts++
		leaseUntil = time.Now().Add(90 * time.Second).UnixMilli()
		next.ResumeLeaseID = leaseID
		next.ResumeLeaseUntil = leaseUntil
		v.PendingToolTurn = &next
		v.UpdatedAt = app.Now()
		st.Sessions[v.ID] = v
		return nil
	}); err != nil {
		return err
	}
	defer s.releaseModelResumeLease(p, session.ID, pending.TurnID, leaseID)
	engine := &agentruntime.Engine{
		Models: s.Models, ResolveHostModel: s.hostModelResolver(p),
		Client: s.Client, Authorize: s.CanResource,
	}
	content, err := engine.ExplainContinuation(ctx, release.Config.ModelPrompt.ModelID, *c)
	if err != nil {
		if stateErr := s.validateRecoveredContinuationState(p, session.ID, pending.TurnID, leaseID); stateErr != nil {
			return stateErr
		}
		var contractError *Error
		if errors.As(err, &contractError) {
			return contractError
		}
		return fail(503, "CAPABILITY_UNAVAILABLE", "模型恢复未完成，原执行仍需核对")
	}
	content, presentation := agentruntime.ParseModelAnswer(content, c.Result)
	result := agentruntime.Result{
		Content: content, Answer: presentation, ServiceResult: append(json.RawMessage(nil), c.Result...),
		ExecutionID: c.ExecutionID, ExecutionIDs: append([]string(nil), c.ExecutionIDs...),
		CheckedResources: append([]agentruntime.ResourceCheck(nil), c.Resources...),
		ContextSummaries: append([]app.ContextSummary(nil), c.ContextSummaries...),
		ToolOutcomes:     append([]app.ToolOutcome(nil), c.ToolOutcomes...),
	}
	if len(result.ExecutionIDs) == 0 && result.ExecutionID != "" {
		result.ExecutionIDs = []string{result.ExecutionID}
	}
	if c.Plan != nil {
		result.PlanID, result.PlanRevision = c.Plan.ID, c.Plan.Revision
	}
	if stateErr := s.validateRecoveredContinuationState(p, session.ID, pending.TurnID, leaseID); stateErr != nil {
		return stateErr
	}
	answer := app.Message{
		ID: pending.AssistantMessageID, SessionID: session.ID, Role: "assistant",
		Content: result.Content, Completed: true, CreatedAt: app.Now(),
		Answer:    result.Answer,
		ReleaseID: pending.ReleaseID, TurnID: pending.TurnID, AuthorizationProfile: 1,
		Result: result.ServiceResult, ExecutionID: result.ExecutionID,
		ExecutionIDs: append([]string(nil), result.ExecutionIDs...),
		PlanID:       result.PlanID, PlanRevision: result.PlanRevision,
		Resources:        append([]app.ResourceUse(nil), result.CheckedResources...),
		HistoryResources: append([]app.ResourceUse(nil), pending.HistoryResources...),
		ContextSummaries: append([]app.ContextSummary(nil), result.ContextSummaries...),
		ToolOutcomes:     append([]app.ToolOutcome(nil), result.ToolOutcomes...),
	}
	prepared, err := s.owned(p, session.ID)
	if err != nil {
		return err
	}
	if err = s.prepareModelAnswer(ctx, p, prepared, pending.TurnID, pending.UserMessage, answer, pending.HistoryResources, pending.DisableTitle); err != nil {
		return err
	}
	// Re-read the prepared record and use the same CAS completion path as ordinary prepared recovery.
	prepared, err = s.owned(p, session.ID)
	if err != nil {
		return err
	}
	if err = s.completeServiceTurn(ctx, p, prepared, pending.TurnID, pending.UserMessage, answer, answer.Resources, pending.DisableTitle, requestID(r)); err != nil {
		return err
	}
	Write(w, map[string]any{"state": "COMPLETED", "turn_id": pending.TurnID, "message_id": answer.ID, "reasoning_resumed": true, "safe_to_resubmit_same_key": false, "tools_enabled": false})
	return nil
}

func (s *Server) validateRecoveredContinuationState(
	p governance.Principal,
	sessionID, turn, leaseID string,
) error {
	state := s.Store.ReadOperational()
	current, ok := state.Sessions[sessionID]
	if !ok || current.TenantID != p.TenantID || current.OwnerID != p.UserID ||
		current.ActiveTurnID != turn || current.PendingToolTurn == nil ||
		current.PendingToolTurn.Continuation == nil ||
		current.PendingToolTurn.ResumeLeaseID != leaseID {
		return fail(409, "VERSION_INCOMPATIBLE", "模型恢复检查点已变更")
	}
	application, ok := state.Apps[current.AppID]
	if !ok || !s.canUse(state, p, application) {
		return fail(403, "AUTHORIZATION_DENIED", "应用使用授权已撤销")
	}
	for _, resource := range current.PendingToolTurn.Continuation.Resources {
		if !s.canResource(state, p, resource.Type, resource.ID, resource.Action) {
			return fail(403, "AUTHORIZATION_DENIED", "恢复资源授权已撤销")
		}
	}
	return nil
}

type continuationLookup struct {
	Operation          string          `json:"operation"`
	State              string          `json:"state"`
	ExecutionID        string          `json:"execution_id"`
	ServiceExecutionID string          `json:"service_execution_id"`
	ExecutionResult    json.RawMessage `json:"execution_result"`
	ServiceResult      json.RawMessage `json:"service_result"`
}

func receiptActions(call app.ToolCallReceipt) ([]string, error) {
	switch {
	case call.Operation == "SERVICE_EXECUTION" && call.ResourceType == "SERVICE":
		return []string{"service.invoke"}, nil
	case call.Operation == "DIRECT_EXECUTION" && call.ResourceType == "ASSET":
		return []string{"execution.invoke", "asset.context.read"}, nil
	default:
		return nil, fmt.Errorf("unsupported continuation receipt")
	}
}

func (s *Server) recoveryToolArguments(call app.ToolCallReceipt) (json.RawMessage, error) {
	recoveryRequest, err := openRecoveryRequest(s.SigningKey, call)
	if err != nil {
		return nil, fmt.Errorf("continuation recovery request is unavailable")
	}
	switch call.ToolName {
	case "cognitive_call_service":
		var request struct {
			Arguments json.RawMessage `json:"arguments"`
		}
		if json.Unmarshal(recoveryRequest, &request) != nil || len(request.Arguments) == 0 || !json.Valid(request.Arguments) {
			return nil, fmt.Errorf("invalid service recovery request")
		}
		return json.Marshal(map[string]any{
			"service_id": call.ResourceID,
			"arguments":  request.Arguments,
		})
	case "cognitive_execute":
		var request struct {
			Payload struct {
				Parameters json.RawMessage `json:"parameters"`
				Dimensions json.RawMessage `json:"dimensions"`
				Filters    json.RawMessage `json:"filters"`
			} `json:"payload"`
		}
		if json.Unmarshal(recoveryRequest, &request) != nil || len(request.Payload.Parameters) == 0 || !json.Valid(request.Payload.Parameters) {
			return nil, fmt.Errorf("invalid metric recovery request")
		}
		args := map[string]any{
			"asset_id":   call.ResourceID,
			"parameters": request.Payload.Parameters,
		}
		if len(request.Payload.Dimensions) > 0 {
			args["dimensions"] = request.Payload.Dimensions
		}
		if len(request.Payload.Filters) > 0 {
			args["filters"] = request.Payload.Filters
		}
		return json.Marshal(args)
	case "cognitive_execute_relational":
		var request struct {
			Payload struct {
				QueryIR struct {
					Query map[string]any `json:"query"`
				} `json:"query_ir"`
			} `json:"payload"`
		}
		if json.Unmarshal(recoveryRequest, &request) != nil || len(request.Payload.QueryIR.Query) == 0 {
			return nil, fmt.Errorf("invalid relational recovery request")
		}
		args := request.Payload.QueryIR.Query
		delete(args, "cursor")
		args["asset_id"] = call.ResourceID
		return json.Marshal(args)
	case "cognitive_execute_task":
		var request struct {
			Capability string          `json:"capability_type"`
			Payload    json.RawMessage `json:"payload"`
		}
		if json.Unmarshal(recoveryRequest, &request) != nil || request.Capability == "" || !json.Valid(request.Payload) {
			return nil, fmt.Errorf("invalid task recovery request")
		}
		return json.Marshal(map[string]any{
			"asset_id": call.ResourceID, "capability_type": request.Capability, "payload": request.Payload,
		})
	default:
		return nil, fmt.Errorf("unsupported continuation tool")
	}
}

// rebuildPendingContinuation extends the last complete model boundary with
// authoritative results for executions already requested before interruption.
// It never re-dispatches business work and never enables tools.
func (s *Server) rebuildPendingContinuation(ctx context.Context, p governance.Principal, session app.Session) (app.Session, error) {
	pending := session.PendingToolTurn
	if pending == nil || pending.Continuation == nil {
		return session, nil
	}
	base := *pending.Continuation
	planState := app.CloneExecutionPlan(base.Plan)
	if base.CallCount < 0 || base.CallCount > len(pending.Calls) {
		return session, fail(409, "REFERENCE_NOT_READY", "续答检查点与执行凭据不一致")
	}
	if base.CallCount == len(pending.Calls) {
		return session, nil
	}
	messages, err := agentruntime.ContinuationMessages(base)
	if err != nil {
		return session, fail(409, "REFERENCE_NOT_READY", "原续答上下文不可用")
	}
	resources := map[app.ResourceUse]bool{}
	for _, resource := range base.Resources {
		resources[resource] = true
	}
	executionIDs := append([]string(nil), base.ExecutionIDs...)
	lastResult := append(json.RawMessage(nil), base.Result...)
	lastExecutionID := base.ExecutionID
	outcomes := append([]app.ToolOutcome(nil), base.ToolOutcomes...)
	for _, call := range pending.Calls[base.CallCount:] {
		rejected := agentruntime.IsTerminalToolRejection(call)
		status := agentruntime.ExecutionReceiptStatus(call)
		if status == "" && !rejected {
			return session, fail(409, "REFERENCE_NOT_READY", "原工具结果尚未确认，禁止续答")
		}
		actions, err := receiptActions(call)
		if err != nil {
			return session, fail(409, "REFERENCE_NOT_READY", "原工具恢复凭据不完整")
		}
		for _, action := range actions {
			if !s.CanResource(p, call.ResourceType, call.ResourceID, action) {
				return session, fail(403, "AUTHORIZATION_DENIED", "工具资源授权已撤销")
			}
			resources[app.ResourceUse{Type: call.ResourceType, ID: call.ResourceID, Action: action}] = true
		}
		args, err := s.recoveryToolArguments(call)
		if err != nil {
			return session, fail(409, "REFERENCE_NOT_READY", "原工具参数快照不完整")
		}
		if rejected {
			result, _ := json.Marshal(map[string]any{"status": "REJECTED", "http_status": call.ResponseStatus, "code": call.ErrorCode})
			messages = appendRecoveryToolResult(messages, call, args, result)
			outcomes = append(outcomes, agentruntime.RecoveredRejection(call))
			markRejectedPlanStep(planState, call.ID)
			continue
		}
		raw, err := s.Client.Do(ctx, p, "POST", "/internal/v1/execution-requests/lookup", map[string]any{
			"operation": call.Operation, "idempotency_key": call.IdempotencyKey, "request_digest": call.RequestDigest,
		}, "")
		if err != nil {
			return session, err
		}
		var lookup continuationLookup
		if json.Unmarshal(raw, &lookup) != nil || lookup.Operation != call.Operation || lookup.State != "COMPLETED" {
			return session, fail(409, "REFERENCE_NOT_READY", "原工具结果尚不能确认")
		}
		result := lookup.ServiceResult
		var resultHeader struct {
			Status string          `json:"status"`
			Result json.RawMessage `json:"result"`
		}
		if call.Operation == "DIRECT_EXECUTION" {
			result = lookup.ExecutionResult
		}
		if len(result) == 0 || json.Unmarshal(result, &resultHeader) != nil || agentruntime.VerifiedExecutionResultStatus(result, call.Operation) != status {
			return session, fail(409, "REFERENCE_NOT_READY", "原工具没有可核实的续答结果")
		}
		if call.Operation == "DIRECT_EXECUTION" {
			if lookup.ExecutionID == "" {
				return session, fail(409, "REFERENCE_NOT_READY", "原执行ID缺失")
			}
			outcomes = append(outcomes, agentruntime.RecoveredOutcome(call, status, lookup.ExecutionID))
			result = agentruntime.ProjectCollectionResponse(result)
			resultHeader.Result = agentruntime.ProjectCollectionResult(resultHeader.Result)
			lastExecutionID = lookup.ExecutionID
			lastResult, _ = json.Marshal(map[string]any{
				"status": status, "result": resultHeader.Result, "target_asset_id": call.ResourceID,
				"step_executions": []map[string]string{{"execution_id": lastExecutionID}},
			})
			messages = appendRecoveryToolResult(messages, call, args, result)
		} else {
			messages = appendRecoveryToolResult(messages, call, args, result)
			var service struct {
				Steps []struct {
					ID string `json:"execution_id"`
				} `json:"step_executions"`
			}
			if json.Unmarshal(result, &service) != nil {
				return session, fail(409, "REFERENCE_NOT_READY", "原服务子执行ID缺失")
			}
			if len(service.Steps) == 0 {
				outcomes = append(outcomes, agentruntime.RecoveredOutcome(call, status, ""))
				markRecoveredPlanStep(planState, call.ID, status, "", result)
				continue
			}
			lastResult = append(json.RawMessage(nil), result...)
			lastExecutionID = service.Steps[0].ID
			outcomes = append(outcomes, agentruntime.RecoveredOutcome(call, status, lastExecutionID))
			for _, step := range service.Steps {
				if step.ID != "" && !containsString(executionIDs, step.ID) {
					executionIDs = append(executionIDs, step.ID)
				}
			}
		}
		if !containsString(executionIDs, lastExecutionID) {
			executionIDs = append(executionIDs, lastExecutionID)
		}
		markRecoveredPlanStep(planState, call.ID, status, lastExecutionID, result)
	}
	messagesJSON, err := json.Marshal(messages)
	if err != nil {
		return session, err
	}
	next := base
	next.Messages = messagesJSON
	next.Result = lastResult
	next.ExecutionID = lastExecutionID
	next.ExecutionIDs = executionIDs
	next.ToolOutcomes = outcomes
	next.CallCount = len(pending.Calls)
	next.Plan = planState
	next.Resources = next.Resources[:0]
	for resource := range resources {
		next.Resources = append(next.Resources, resource)
	}
	if _, err = agentruntime.ContinuationMessages(next); err != nil {
		return session, fail(409, "REFERENCE_NOT_READY", "重建后的续答上下文无效")
	}
	if err = agentruntime.ValidateContinuationReceipts(next, pending.Calls); err != nil {
		return session, fail(409, "REFERENCE_NOT_READY", "重建后的执行凭据不匹配")
	}
	if err = s.applySessionMutation(ctx, func(st *app.State) error {
		current, ok := st.Sessions[session.ID]
		if !ok || current.TenantID != p.TenantID || current.OwnerID != p.UserID ||
			current.ActiveTurnID != pending.TurnID || !reflect.DeepEqual(current.PendingToolTurn, pending) {
			return fail(409, "VERSION_INCOMPATIBLE", "续答上下文已变更")
		}
		updated := *current.PendingToolTurn
		updated.Continuation = &next
		current.PendingToolTurn = &updated
		if next.Plan != nil {
			if current.ActivePlan == nil ||
				current.ActivePlan.ID != next.Plan.ID ||
				current.ActivePlan.Revision != next.Plan.Revision ||
				current.ActivePlan.TurnID != pending.TurnID ||
				current.ActivePlan.TenantID != current.TenantID ||
				current.ActivePlan.OwnerID != current.OwnerID {
				return fail(409, "VERSION_INCOMPATIBLE", "计划恢复关联已变更")
			}
			next.Plan.UpdatedAt = app.Now()
			current.ActivePlan = app.CloneExecutionPlan(next.Plan)
		}
		current.UpdatedAt = app.Now()
		st.Sessions[current.ID] = current
		return nil
	}); err != nil {
		return session, err
	}
	return s.owned(p, session.ID)
}

func markRecoveredPlanStep(plan *app.ExecutionPlan, callID, status, executionID string, result json.RawMessage) {
	if !app.CompletePlanStepFromResult(plan, callID, executionID, executionID, result) || status == "SUCCESS" {
		return
	}
	for i := range plan.Steps {
		step := &plan.Steps[i]
		if step.ToolCallID != callID {
			continue
		}
		switch status {
		case "EMPTY":
			step.Status = app.PlanStepEmpty
		case "PARTIAL":
			step.Status = app.PlanStepPartial
		default:
			step.Status = app.PlanStepFailed
		}
		if !app.PlanStepSuccessful(step.Status) {
			app.SkipPlanStepDependents(plan, step.Key)
		}
		app.RecomputePlanStatus(plan)
		return
	}
}

func appendRecoveryToolResult(messages []chat.Message, call app.ToolCallReceipt, args, result json.RawMessage) []chat.Message {
	return append(messages,
		chat.Message{
			Role: "assistant",
			ToolCalls: []chat.ToolCall{{
				ID: call.ID, Type: "function",
				Function: chat.FunctionCall{Name: call.ToolName, Arguments: string(args)},
			}},
		},
		chat.Message{Role: "tool", Name: call.ToolName, ToolCallID: call.ID, Content: string(result)},
	)
}

func containsString(values []string, wanted string) bool {
	for _, value := range values {
		if value == wanted {
			return true
		}
	}
	return false
}

// A late/canceled worker may only release its own lease. Failure leaves a bounded stale lease.
func (s *Server) releaseModelResumeLease(p governance.Principal, sessionID, turn, leaseID string) {
	ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()
	_ = s.applySessionMutation(ctx, func(st *app.State) error {
		v, ok := st.Sessions[sessionID]
		if !ok || v.TenantID != p.TenantID || v.OwnerID != p.UserID || v.ActiveTurnID != turn || v.PendingToolTurn == nil || v.PendingToolTurn.ResumeLeaseID != leaseID {
			return nil
		}
		pending := *v.PendingToolTurn
		pending.ResumeLeaseID = ""
		pending.ResumeLeaseUntil = 0
		v.PendingToolTurn = &pending
		v.UpdatedAt = app.Now()
		st.Sessions[v.ID] = v
		return nil
	})
}
