package api

import (
	"context"
	"encoding/json"
	"net/http"
	"reflect"
	"regexp"
	"strings"

	agentruntime "github.com/Tencent/WeKnora/internal/platform/adapters/runtime"
	app "github.com/Tencent/WeKnora/internal/platform/applications"
	"github.com/Tencent/WeKnora/internal/platform/governance"
)

var validRecoveryDigest = regexp.MustCompile(`^sha256:[0-9a-f]{64}$`)

// Recovery queries the original request only. UNKNOWN never authorizes resubmission.
func (s *Server) recoverServiceTurn(w http.ResponseWriter, r *http.Request) error {
	p := Principal(r)
	session, err := s.owned(p, r.PathValue("session_id"))
	if err != nil {
		return err
	}
	var body struct{}
	if err = Decode(r, &body); err != nil {
		return err
	}
	originalTurn := session.ActiveTurnID
	session, err = s.recoverableChatSession(r.Context(), p, session)
	if err != nil {
		return err
	}
	if originalTurn != "" && session.ActiveTurnID == "" {
		Write(w, map[string]any{"state": "ABANDONED_BEFORE_EXECUTION", "turn_id": originalTurn, "safe_to_resubmit_same_key": false})
		return nil
	}
	if session.PendingToolTurn != nil {
		if _, ok := rejectedToolCall(session.PendingToolTurn); ok {
			return s.recoverRejectedToolTurn(w, r, p, session)
		}
		return s.recoverPreparedModelAnswer(w, r, p, session)
	}
	receipt := session.PendingServiceTurn
	if receipt == nil {
		if session.ActiveTurnID != "" {
			return fail(409, "REFERENCE_NOT_READY", "旧轮次缺少可信恢复凭据，需核实原执行")
		}
		Write(w, map[string]any{"state": "NO_PENDING_RECOVERY", "safe_to_resubmit_same_key": false})
		return nil
	}
	s.mu.Lock()
	_, running := s.running[session.ID]
	s.mu.Unlock()
	if running {
		return fail(409, "REFERENCE_NOT_READY", "原轮次仍在执行，请稍后查询")
	}
	if receipt.TurnID == "" || receipt.TurnID != session.ActiveTurnID || receipt.ReleaseID == "" ||
		receipt.IdempotencyKey == "" || !validRecoveryDigest.MatchString(receipt.RequestDigest) ||
		receipt.ServiceID == "" || receipt.AssistantMessageID == "" ||
		receipt.UserMessage.ID == "" || receipt.UserMessage.SessionID != session.ID || receipt.UserMessage.Role != "user" {
		return fail(409, "REFERENCE_NOT_READY", "轮次恢复凭据不完整，需核实原执行")
	}
	a := s.Store.ReadOperational().Apps[session.AppID]
	foundRelease := false
	for _, release := range a.Releases {
		if release.ID == receipt.ReleaseID {
			foundRelease = true
		}
	}
	if !foundRelease {
		return fail(409, "VERSION_INCOMPATIBLE", "原发布不存在，不能恢复执行")
	}
	p.ApplicationID, p.ReleaseID, p.TurnID, p.Purpose = session.AppID, receipt.ReleaseID, receipt.TurnID, "execution_recovery"
	if !s.CanResource(p, "SERVICE", receipt.ServiceID, "service.invoke") {
		return fail(403, "AUTHORIZATION_DENIED", "服务授权已撤销")
	}
	raw, err := s.Client.Do(r.Context(), p, "POST", "/internal/v1/execution-requests/lookup", map[string]any{
		"operation": "SERVICE_EXECUTION", "idempotency_key": receipt.IdempotencyKey, "request_digest": receipt.RequestDigest,
	}, "")
	if err != nil {
		return err
	}
	var lookup struct {
		Operation string          `json:"operation"`
		State     string          `json:"state"`
		Result    json.RawMessage `json:"service_result"`
	}
	if json.Unmarshal(raw, &lookup) != nil || lookup.Operation != "SERVICE_EXECUTION" || lookup.State != "COMPLETED" {
		return fail(409, "REFERENCE_NOT_READY", "原执行结果尚不能确认，禁止自动重放")
	}
	var result struct {
		Status string `json:"status"`
		Result struct {
			Summary string `json:"summary"`
		} `json:"result"`
		Steps []struct {
			ExecutionID string `json:"execution_id"`
		} `json:"step_executions"`
	}
	if json.Unmarshal(lookup.Result, &result) != nil || result.Status != "SUCCESS" || strings.TrimSpace(result.Result.Summary) == "" {
		return fail(409, "REFERENCE_NOT_READY", "原执行没有有效成功结果，需核实")
	}
	answer := app.Message{ID: receipt.AssistantMessageID, SessionID: session.ID, Role: "assistant",
		CreatedAt: app.Now(), ReleaseID: receipt.ReleaseID, TurnID: receipt.TurnID, Completed: true,
		AuthorizationProfile: 1, Result: lookup.Result,
		Content: result.Result.Summary + "\n\n数据时点：2026-04-02。以上为合成验证数据；未纳入替代料和后续到货，不构成交期承诺。"}
	if len(result.Steps) > 0 {
		answer.ExecutionID = result.Steps[0].ExecutionID
	}
	checks := []agentruntime.ResourceCheck{{Type: "SERVICE", ID: receipt.ServiceID, Action: "service.invoke"}}
	answer.Resources = append([]app.ResourceUse(nil), checks...)
	if err = s.completeServiceTurn(r.Context(), p, session, receipt.TurnID, receipt.UserMessage, answer, checks, receipt.DisableTitle, requestID(r)); err != nil {
		return err
	}
	Write(w, map[string]any{"state": "COMPLETED", "turn_id": receipt.TurnID, "message_id": answer.ID, "safe_to_resubmit_same_key": false})
	return nil
}

func (s *Server) completeServiceTurn(ctx context.Context, p governance.Principal, session app.Session, turn string,
	user, answer app.Message, checks []agentruntime.ResourceCheck, disableTitle bool, requestID string) error {
	coCommitTurnOutbox := s.Store.Dialect() != "mysql"
	if s.Store.Dialect() == "mysql" {
		var coErr error
		coCommitTurnOutbox, coErr = s.Store.MySQLOutboxTurnCoCommitEnabled(ctx)
		if coErr != nil {
			return coErr
		}
	}
	if e := s.applySessionMutation(ctx, func(st *app.State) error {
		current, exists := st.Apps[session.AppID]
		if !exists || !s.canUse(*st, p, current) {
			return fail(403, "AUTHORIZATION_DENIED", "应用使用授权已撤销")
		}
		for _, c := range checks {
			if !s.canResource(*st, p, c.Type, c.ID, c.Action) {
				return fail(403, "AUTHORIZATION_DENIED", "资源授权已撤销")
			}
		}
		for _, c := range answer.HistoryResources {
			if !s.canResource(*st, p, c.Type, c.ID, c.Action) {
				return fail(403, "AUTHORIZATION_DENIED", "历史资源授权已撤销")
			}
		}
		v, exists := st.Sessions[session.ID]
		if !exists || v.TenantID != p.TenantID || v.OwnerID != p.UserID || v.ActiveTurnID != turn {
			return fail(409, "VERSION_INCOMPATIBLE", "轮次已完成或状态已变更")
		}
		if err := requireChatLease(v, session); err != nil {
			return err
		}
		if session.PendingToolTurn != nil && !reflect.DeepEqual(v.PendingToolTurn, session.PendingToolTurn) {
			return fail(409, "VERSION_INCOMPATIBLE", "模型恢复检查点已变更")
		}
		if v.PendingToolTurn != nil && v.PendingToolTurn.PreparedAnswer != nil {
			if err := validatePreparedModelAnswer(v); err != nil {
				return err
			}
			if err := s.authorizePreparedModelAnswer(*st, p, v); err != nil {
				return err
			}
		}
		if len(v.Messages) == 0 && !disableTitle && !v.TitleCustomized && (v.Title == "新对话" || v.Title == "新的补货分析") {
			v.Title = string([]rune(user.Content)[:min(len([]rune(user.Content)), 30)])
			v.Revision = app.ID("revision")
		}
		v.Messages = append(v.Messages, user, answer)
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
				ActorID: p.UserID, ClientID: p.ApplicationID, Action: "application.turn",
				ResourceID: session.AppID, Outcome: "success", RequestID: requestID, ExecutionID: answer.ExecutionID,
			}
			st.Audit = append(st.Audit, ev)
			app.EnqueueAuditMirror(st, ev, "/internal/v1/audit-events")
		}
		return nil
	}); e != nil {
		return e
	}
	if s.Store.Dialect() == "mysql" && !coCommitTurnOutbox {
		s.event(p, "application.turn", session.AppID, "success", answer.ExecutionID)
	}
	return nil
}
