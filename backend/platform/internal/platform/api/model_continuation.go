package api

import (
	"context"
	"encoding/base64"
	"encoding/json"
	"errors"
	"fmt"
	"net/http"
	"reflect"
	"time"

	"github.com/Tencent/WeKnora/internal/models/chat"
	agentruntime "github.com/Tencent/WeKnora/internal/platform/adapters/runtime"
	app "github.com/Tencent/WeKnora/internal/platform/applications"
	"github.com/Tencent/WeKnora/internal/platform/governance"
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
	pending.ReadOnlyEvidence = c.ExecutionID == "" && c.Plan != nil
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
			pending.Continuation = c
			pending.DisableTitle = disableTitle
			v.PendingToolTurn = &pending
			if c != nil {
				if err := agentruntime.ValidateContinuationReceipts(*c, pending.Calls); err != nil {
					return fail(409, "REFERENCE_NOT_READY", "模型上下文不完整")
				}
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
	a4Client, err := s.runtimeA4Client(p)
	if err != nil {
		return err
	}
	engine := &agentruntime.Engine{
		Models: s.Models, ResolveHostModel: s.hostModelResolver(p), Client: s.Client, ABC: a4Client, Authorize: s.CanResource,
		Plan:          session.ActivePlan,
		RecordPlan:    s.planRevisionRecorder(p, session, pending.TurnID, pending.UserMessage, pending.AssistantMessageID),
		SavePlanState: s.savePlanState(p, session, pending.TurnID),
		RecordCall: s.toolCallRecorder(
			p, session, pending.TurnID, pending.UserMessage, pending.AssistantMessageID,
		),
		RecordContinuation: s.modelContinuationRecorder(
			p, session, pending.TurnID, pending.DisableTitle,
		),
		CheckRun: func(checkCtx context.Context) error {
			return s.checkChatLease(checkCtx, p, session, pending.TurnID)
		},
	}
	toolPrincipal := p
	toolPrincipal.Purpose = "application_turn"
	allowTools := r.URL.Query().Get("allow_new_tools") == "true"
	result, err := engine.ContinueRun(ctx, agentruntime.Request{
		Principal: toolPrincipal, Release: release, Session: session,
		MessageID: pending.AssistantMessageID, Query: pending.UserMessage.Content,
	}, *c, pending.UserMessage.Content, allowTools)
	if err != nil {
		if stateErr := s.validateRecoveredContinuationState(p, session.ID, pending.TurnID, leaseID); stateErr != nil {
			var stateContract *Error
			if errors.As(stateErr, &stateContract) &&
				(stateContract.Code == "AUTHORIZATION_DENIED" || stateContract.Code == "AUTHENTICATION_REQUIRED") {
				return stateErr
			}
		}
		var contractError *Error
		if errors.As(err, &contractError) {
			return contractError
		}
		return fail(503, "CAPABILITY_UNAVAILABLE", "模型恢复未完成，原执行仍需核对")
	}
	if stateErr := s.validateRecoveredContinuationState(p, session.ID, pending.TurnID, leaseID); stateErr != nil {
		return stateErr
	}
	answer := app.Message{
		ID: pending.AssistantMessageID, SessionID: session.ID, Role: "assistant",
		Content: result.Content, Completed: true, CreatedAt: app.Now(),
		ReleaseID: pending.ReleaseID, TurnID: pending.TurnID, AuthorizationProfile: 1,
		Result: result.ServiceResult, ExecutionID: result.ExecutionID,
		ExecutionIDs: append([]string(nil), result.ExecutionIDs...),
		PlanID:       result.PlanID, PlanRevision: result.PlanRevision,
		Resources: append([]app.ResourceUse(nil), result.CheckedResources...),
	}
	prepared, err := s.owned(p, session.ID)
	if err != nil {
		return err
	}
	if err = s.prepareModelAnswer(ctx, p, prepared, pending.TurnID, pending.UserMessage, answer, pending.DisableTitle); err != nil {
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
	Write(w, map[string]any{"state": "COMPLETED", "turn_id": pending.TurnID, "message_id": answer.ID, "reasoning_resumed": true, "safe_to_resubmit_same_key": false, "tools_enabled": allowTools})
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

func openRecoveryRequest(raw json.RawMessage) (json.RawMessage, error) {
	var sealed struct {
		Sealed string `json:"sealed"`
	}
	if json.Unmarshal(raw, &sealed) == nil && sealed.Sealed != "" {
		decoded, err := base64.StdEncoding.DecodeString(sealed.Sealed)
		if err != nil {
			return nil, err
		}
		raw = json.RawMessage(decoded)
	}
	if len(raw) == 0 || !json.Valid(raw) {
		return nil, fmt.Errorf("continuation recovery request is missing")
	}
	return raw, nil
}

func recoveryToolArguments(call app.ToolCallReceipt) (json.RawMessage, error) {
	raw, err := openRecoveryRequest(call.RecoveryRequest)
	if err != nil {
		return nil, err
	}
	call.RecoveryRequest = raw
	switch call.ToolName {
	case "cognitive_call_service":
		var request struct {
			Arguments json.RawMessage `json:"arguments"`
		}
		if json.Unmarshal(call.RecoveryRequest, &request) != nil || len(request.Arguments) == 0 || !json.Valid(request.Arguments) {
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
			} `json:"payload"`
		}
		if json.Unmarshal(call.RecoveryRequest, &request) != nil || len(request.Payload.Parameters) == 0 || !json.Valid(request.Payload.Parameters) {
			return nil, fmt.Errorf("invalid metric recovery request")
		}
		return json.Marshal(map[string]any{
			"asset_id":   call.ResourceID,
			"parameters": request.Payload.Parameters,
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
	for _, call := range pending.Calls[base.CallCount:] {
		if call.State != "RESPONSE_RECEIVED" {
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
		args, err := recoveryToolArguments(call)
		if err != nil {
			return session, fail(409, "REFERENCE_NOT_READY", "原工具参数快照不完整")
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
			Status string `json:"status"`
		}
		if call.Operation == "DIRECT_EXECUTION" {
			result = lookup.ExecutionResult
		}
		if len(result) == 0 || json.Unmarshal(result, &resultHeader) != nil || resultHeader.Status != "SUCCESS" {
			return session, fail(409, "REFERENCE_NOT_READY", "原工具没有可续答的成功结果")
		}
		messages = append(messages,
			chat.Message{
				Role: "assistant",
				ToolCalls: []chat.ToolCall{{
					ID: call.ID, Type: "function",
					Function: chat.FunctionCall{Name: call.ToolName, Arguments: string(args)},
				}},
			},
			chat.Message{Role: "tool", Name: call.ToolName, ToolCallID: call.ID, Content: string(result)},
		)
		lastResult = append(json.RawMessage(nil), result...)
		if call.Operation == "DIRECT_EXECUTION" {
			if lookup.ExecutionID == "" {
				return session, fail(409, "REFERENCE_NOT_READY", "原执行ID缺失")
			}
			lastExecutionID = lookup.ExecutionID
		} else {
			var service struct {
				Steps []struct {
					ID string `json:"execution_id"`
				} `json:"step_executions"`
			}
			if json.Unmarshal(result, &service) != nil || len(service.Steps) == 0 || service.Steps[len(service.Steps)-1].ID == "" {
				return session, fail(409, "REFERENCE_NOT_READY", "原服务子执行ID缺失")
			}
			lastExecutionID = service.Steps[len(service.Steps)-1].ID
		}
		if !containsString(executionIDs, lastExecutionID) {
			executionIDs = append(executionIDs, lastExecutionID)
		}
		app.CompletePlanStepFromResult(planState, call.ID, lastExecutionID, lastExecutionID, result)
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
