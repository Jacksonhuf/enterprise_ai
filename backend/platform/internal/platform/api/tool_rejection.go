package api

import (
	"context"
	"fmt"
	"net/http"

	agentruntime "github.com/Tencent/WeKnora/internal/platform/adapters/runtime"
	app "github.com/Tencent/WeKnora/internal/platform/applications"
	"github.com/Tencent/WeKnora/internal/platform/governance"
)

func rejectedTurn(rejected *agentruntime.ToolRejectedError) string {
	switch rejected.Status {
	case http.StatusUnauthorized:
		return "受控服务拒绝了本次调用：服务认证未通过（" + rejected.Code + "）。本轮未生成业务结论，请检查服务凭据后重试。"
	case http.StatusForbidden:
		return "受控服务拒绝了本次调用：当前用户、应用或资源没有执行授权（" + rejected.Code + "）。本轮未生成业务结论。"
	case http.StatusConflict:
		return "受控服务拒绝了本次调用：业务对象、版本或幂等状态发生冲突（" + rejected.Code + "）。本轮未重放执行。"
	case http.StatusRequestEntityTooLarge:
		return "受控服务拒绝了本次调用：请求超出允许范围（" + rejected.Code + "）。本轮未生成业务结论。"
	default:
		return fmt.Sprintf("受控服务拒绝了本次调用（%s，HTTP %d），本轮未生成业务结论。请核对订单号、数量及其它业务参数后重试。", rejected.Code, rejected.Status)
	}
}

func rejectedToolCall(pending *app.PendingToolTurn) (app.ToolCallReceipt, bool) {
	// Prefer a recoverable model boundary after a worker interruption. A
	// rejection without a boundary or after recovery attempts is status only.
	if pending != nil && pending.Continuation != nil && pending.ResumeAttempts < 3 {
		return app.ToolCallReceipt{}, false
	}
	return allRejectedToolCalls(pending)
}

func allRejectedToolCalls(pending *app.PendingToolTurn) (app.ToolCallReceipt, bool) {
	if pending == nil || pending.PreparedAnswer != nil || pending.ResumeLeaseID != "" || pending.ResumeLeaseUntil != 0 {
		return app.ToolCallReceipt{}, false
	}
	var rejected app.ToolCallReceipt
	for _, call := range pending.Calls {
		// Do not discard an earlier successful or unresolved execution merely
		// because a later call was rejected. Such turns still need recovery.
		if !agentruntime.IsTerminalToolRejection(call) || call.ID == "" || call.ID != call.IdempotencyKey ||
			!validRecoveryDigest.MatchString(call.RequestDigest) || call.ResourceID == "" {
			return app.ToolCallReceipt{}, false
		}
		rejected = call
	}
	return rejected, rejected.ID != ""
}

// failedRejectedModelTurn is called only after the live model failed to produce
// a final answer. The receipt is the source of truth, not the provider error.
func (s *Server) failedRejectedModelTurn(ctx context.Context, p governance.Principal, session app.Session, turn, requestID string) error {
	current := s.Store.ReadOperational().Sessions[session.ID]
	call, ok := allRejectedToolCalls(current.PendingToolTurn)
	if !ok || current.ActiveTurnID != turn || ctx.Err() != nil {
		return nil
	}
	if err := s.closeRejectedTurn(ctx, p, session, turn, call, requestID); err != nil {
		return err
	}
	return fail(call.ResponseStatus, "TOOL_REJECTED", rejectedTurn(&agentruntime.ToolRejectedError{Status: call.ResponseStatus, Code: call.ErrorCode}))
}

func (s *Server) closeRejectedTurn(
	ctx context.Context,
	p governance.Principal,
	session app.Session,
	turn string,
	rejected app.ToolCallReceipt,
	requestID string,
) error {
	coCommitTurnOutbox := s.Store.Dialect() != "mysql"
	if s.Store.Dialect() == "mysql" {
		var err error
		coCommitTurnOutbox, err = s.Store.MySQLOutboxTurnCoCommitEnabled(ctx)
		if err != nil {
			return err
		}
	}
	if err := s.applySessionMutation(ctx, func(st *app.State) error {
		current, ok := st.Apps[session.AppID]
		if !ok || !s.canUse(*st, p, current) {
			return fail(403, "AUTHORIZATION_DENIED", "应用使用授权已撤销")
		}
		v, ok := st.Sessions[session.ID]
		if !ok || v.TenantID != p.TenantID || v.OwnerID != p.UserID || v.AppID != session.AppID ||
			v.ActiveTurnID != turn || v.PendingServiceTurn != nil || v.PendingToolTurn == nil {
			return fail(409, "VERSION_INCOMPATIBLE", "轮次已完成或状态已变更")
		}
		if err := requireChatLease(v, session); err != nil {
			return err
		}
		call, ok := allRejectedToolCalls(v.PendingToolTurn)
		if !ok || v.PendingToolTurn.TurnID != turn || v.PendingToolTurn.ReleaseID != p.ReleaseID ||
			call.ID != rejected.ID || call.ResponseStatus != rejected.ResponseStatus || call.ErrorCode != rejected.ErrorCode {
			return fail(409, "VERSION_INCOMPATIBLE", "受控工具拒绝状态已变更")
		}
		if v.ActivePlan != nil && v.ActivePlan.TurnID == turn {
			for _, rejected := range v.PendingToolTurn.Calls {
				markRejectedPlanStep(v.ActivePlan, rejected.ID)
			}
			v.ActivePlan.UpdatedAt = app.Now()
		}
		v.ActiveTurnID = ""
		v.RunLeaseID = ""
		v.RunLeaseUntil = 0
		v.PendingServiceTurn = nil
		v.PendingToolTurn = nil
		v.UpdatedAt = app.Now()
		st.Sessions[v.ID] = v
		if coCommitTurnOutbox {
			ev := app.Event{
				TenantID: p.TenantID, ID: app.ID("event"), OccurredAt: app.Now(),
				ActorID: p.UserID, ClientID: session.AppID, Action: "application.turn",
				ResourceID: session.AppID, Outcome: "failure", RequestID: requestID,
			}
			st.Audit = append(st.Audit, ev)
			app.EnqueueAuditMirror(st, ev, "/internal/v1/audit-events")
		}
		return nil
	}); err != nil {
		return err
	}
	if s.Store.Dialect() == "mysql" && !coCommitTurnOutbox {
		s.event(p, "application.turn", session.AppID, "failure", "")
	}
	return nil
}

func markRejectedPlanStep(plan *app.ExecutionPlan, callID string) {
	if plan == nil {
		return
	}
	for i := range plan.Steps {
		step := &plan.Steps[i]
		if step.ToolCallID == callID && step.Status == app.PlanStepRunning {
			step.Status, step.ErrorCode = app.PlanStepFailed, "CAPABILITY_UNAVAILABLE"
			app.SkipPlanStepDependents(plan, step.Key)
		}
	}
	app.RecomputePlanStatus(plan)
}

func (s *Server) recoverRejectedToolTurn(
	w http.ResponseWriter,
	r *http.Request,
	p governance.Principal,
	session app.Session,
) error {
	s.mu.Lock()
	_, running := s.running[session.ID]
	s.mu.Unlock()
	if running {
		return fail(409, "REFERENCE_NOT_READY", "原模型轮次仍在执行，请稍后查询")
	}
	call, ok := rejectedToolCall(session.PendingToolTurn)
	if !ok {
		return fail(409, "REFERENCE_NOT_READY", "受控工具拒绝状态不完整")
	}
	pending := session.PendingToolTurn
	p.ApplicationID, p.ReleaseID, p.TurnID, p.Purpose = session.AppID, pending.ReleaseID, pending.TurnID, "execution_recovery"
	if err := s.closeRejectedTurn(r.Context(), p, session, pending.TurnID, call, requestID(r)); err != nil {
		return err
	}
	Write(w, map[string]any{
		"state": "FAILED", "turn_id": pending.TurnID,
		"reason": "TOOL_REJECTED", "safe_to_resubmit_same_key": false,
	})
	return nil
}
