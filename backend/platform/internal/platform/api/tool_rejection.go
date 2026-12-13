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
	if pending == nil || pending.PreparedAnswer != nil || pending.Continuation != nil {
		return app.ToolCallReceipt{}, false
	}
	var rejected app.ToolCallReceipt
	for _, call := range pending.Calls {
		if call.State == "STARTED" || call.State == "UNCERTAIN" {
			return app.ToolCallReceipt{}, false
		}
		if call.State == "REJECTED" {
			rejected = call
		}
	}
	return rejected, rejected.ID != "" && rejected.ResponseStatus >= 400 && rejected.ResponseStatus < 500 && rejected.ErrorCode != ""
}

func (s *Server) completeRejectedTurn(
	ctx context.Context,
	p governance.Principal,
	session app.Session,
	turn string,
	user app.Message,
	answer *app.Message,
	rejected *agentruntime.ToolRejectedError,
	requestID string,
) error {
	answer.Content = rejectedTurn(rejected)
	answer.Completed = true
	answer.AuthorizationProfile = 1
	answer.Resources = nil
	answer.ExecutionID = ""
	answer.ExecutionIDs = nil
	answer.Result = nil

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
		call, ok := rejectedToolCall(v.PendingToolTurn)
		if !ok || call.ResponseStatus != rejected.Status || call.ErrorCode != rejected.Code {
			return fail(409, "VERSION_INCOMPATIBLE", "受控工具拒绝状态已变更")
		}
		if len(v.Messages) == 0 && !v.TitleCustomized && (v.Title == "新对话" || v.Title == "新的补货分析") {
			v.Title = string([]rune(user.Content)[:min(len([]rune(user.Content)), 30)])
			v.Revision = app.ID("revision")
		}
		v.Messages = append(v.Messages, user, *answer)
		if v.ActivePlan != nil && v.ActivePlan.TurnID == turn {
			app.RecomputePlanStatus(v.ActivePlan)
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
	answer := app.Message{
		ID: pending.AssistantMessageID, SessionID: session.ID, Role: "assistant",
		CreatedAt: app.Now(), ReleaseID: pending.ReleaseID, TurnID: pending.TurnID,
		Completed: true, AuthorizationProfile: 1,
	}
	rejected := &agentruntime.ToolRejectedError{Status: call.ResponseStatus, Code: call.ErrorCode}
	if err := s.completeRejectedTurn(r.Context(), p, session, pending.TurnID, pending.UserMessage, &answer, rejected, requestID(r)); err != nil {
		return err
	}
	Write(w, map[string]any{
		"state": "FAILED", "turn_id": pending.TurnID, "message_id": answer.ID,
		"reason": "TOOL_REJECTED", "safe_to_resubmit_same_key": false,
	})
	return nil
}
