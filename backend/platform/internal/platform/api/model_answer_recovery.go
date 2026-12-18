package api

import (
	"context"
	"encoding/json"
	"net/http"
	"reflect"
	"strings"
	"time"

	agentruntime "github.com/Tencent/WeKnora/internal/platform/adapters/runtime"
	app "github.com/Tencent/WeKnora/internal/platform/applications"
	"github.com/Tencent/WeKnora/internal/platform/governance"
)

// Persist only an already verified final answer. Intermediate reasoning cannot be resumed from this record.
func (s *Server) prepareModelAnswer(
	ctx context.Context,
	p governance.Principal,
	session app.Session,
	turn string,
	user, answer app.Message,
	history []agentruntime.ResourceCheck,
	disableTitle bool,
) error {
	return s.applySessionMutation(ctx, func(st *app.State) error {
		v, ok := st.Sessions[session.ID]
		if !ok || v.TenantID != p.TenantID || v.OwnerID != p.UserID || v.AppID != p.ApplicationID || v.ActiveTurnID != turn ||
			v.PendingServiceTurn != nil || (v.PendingToolTurn == nil && answer.ExecutionID != "") {
			return fail(409, "VERSION_INCOMPATIBLE", "模型轮次状态已变更")
		}
		if err := requireChatLease(v, session); err != nil {
			return err
		}
		if session.PendingToolTurn != nil && !reflect.DeepEqual(v.PendingToolTurn, session.PendingToolTurn) {
			return fail(409, "VERSION_INCOMPATIBLE", "模型恢复上下文已变更")
		}
		if session.PendingToolTurn != nil && session.PendingToolTurn.ResumeLeaseID != "" && session.PendingToolTurn.ResumeLeaseUntil <= time.Now().UnixMilli() {
			return fail(409, "VERSION_INCOMPATIBLE", "恢复租约已到期，不能提交旧答案")
		}
		pending := app.PendingToolTurn{}
		if v.PendingToolTurn != nil {
			if v.PendingToolTurn.PreparedAnswer != nil {
				return fail(409, "VERSION_INCOMPATIBLE", "模型答案已准备完成")
			}
			pending = *v.PendingToolTurn
		} else {
			pending = app.PendingToolTurn{
				TurnID: turn, ReleaseID: p.ReleaseID, AssistantMessageID: answer.ID,
				UserMessage: user, ReadOnlyEvidence: true,
			}
		}
		pending.PreparedAnswer = &answer
		if len(history) > 0 {
			pending.HistoryResources = make([]app.ResourceUse, 0, len(history))
			for _, resource := range history {
				pending.HistoryResources = append(pending.HistoryResources, app.ResourceUse(resource))
			}
		} else if existing := v.PendingToolTurn; existing != nil {
			pending.HistoryResources = append([]app.ResourceUse(nil), existing.HistoryResources...)
		}
		pending.Continuation = nil
		pending.ResumeLeaseID = ""
		pending.ResumeLeaseUntil = 0
		pending.DisableTitle = disableTitle
		v.PendingToolTurn = &pending
		if err := validatePreparedModelAnswer(v); err != nil {
			return err
		}
		if err := s.authorizePreparedModelAnswer(*st, p, v); err != nil {
			return err
		}
		v.UpdatedAt = app.Now()
		st.Sessions[v.ID] = v
		return nil
	})
}

func validatePreparedModelAnswer(session app.Session) error {
	bad := func() error {
		return fail(409, "REFERENCE_NOT_READY", "模型答案或工具凭据尚不完整，禁止重放")
	}
	pending := session.PendingToolTurn
	if pending == nil || session.PendingServiceTurn != nil || pending.TurnID == "" || pending.TurnID != session.ActiveTurnID ||
		pending.ReleaseID == "" || pending.AssistantMessageID == "" || pending.UserMessage.ID == "" ||
		pending.UserMessage.Role != "user" || pending.UserMessage.SessionID != session.ID ||
		!pending.UserMessage.Completed || len(pending.Calls) > 8 || pending.PreparedAnswer == nil {
		return bad()
	}
	answer := pending.PreparedAnswer
	if answer.ID != pending.AssistantMessageID || answer.ID == pending.UserMessage.ID || answer.SessionID != session.ID ||
		answer.ReleaseID != pending.ReleaseID || answer.TurnID != pending.TurnID || answer.Role != "assistant" ||
		!answer.Completed || answer.AuthorizationProfile != 1 || answer.ContentRedacted || strings.TrimSpace(answer.Content) == "" ||
		(len(answer.Resources) == 0 && answer.PlanID == "") {
		return bad()
	}
	if err := validateHistoricalModelResources(pending.HistoryResources); err != nil {
		return err
	}
	if answer.PlanID != "" {
		if plan := session.ActivePlan; plan == nil || plan.ID != answer.PlanID ||
			plan.Revision != answer.PlanRevision || plan.TurnID != pending.TurnID ||
			plan.TenantID != session.TenantID || plan.OwnerID != session.OwnerID {
			return bad()
		}
	}
	if pending.ReadOnlyEvidence {
		if len(pending.Calls) != 0 || answer.ExecutionID != "" || len(answer.ExecutionIDs) != 0 || len(answer.Result) != 0 {
			return bad()
		}
		if len(answer.Resources) == 0 {
			return nil
		}
		for _, resource := range answer.Resources {
			if resource.ID == "" {
				return bad()
			}
			switch resource.Type {
			case "ASSET":
				if resource.Action != "asset.context.read" && resource.Action != "asset.discover" {
					return bad()
				}
			case "SERVICE":
				if resource.Action != "service.invoke" {
					return bad()
				}
			default:
				return bad()
			}
		}
		return nil
	}
	if len(pending.Calls) == 0 {
		return bad()
	}
	resources := map[app.ResourceUse]bool{}
	for _, c := range answer.Resources {
		if c.ID == "" || (c.Type != "SERVICE" || c.Action != "service.invoke") &&
			(c.Type != "ASSET" || c.Action != "execution.invoke" && c.Action != "asset.context.read" && c.Action != "asset.discover") {
			return bad()
		}
		resources[c] = true
	}
	seen := map[string]bool{}
	outcomes := map[string]bool{}
	directEvidence := false
	for _, call := range pending.Calls {
		outcome := agentruntime.ExecutionReceiptStatus(call)
		if call.ID == "" || call.ID != call.IdempotencyKey || seen[call.ID] || !validRecoveryDigest.MatchString(call.RequestDigest) ||
			outcome == "" && !agentruntime.IsTerminalToolRejection(call) || call.ResourceID == "" {
			return bad()
		}
		if outcome != "" {
			outcomes[outcome] = true
			directEvidence = directEvidence || call.Operation == "DIRECT_EXECUTION"
		}
		seen[call.ID] = true
		switch {
		case call.Operation == "SERVICE_EXECUTION" && call.ResourceType == "SERVICE":
			if !resources[app.ResourceUse{Type: "SERVICE", ID: call.ResourceID, Action: "service.invoke"}] {
				return bad()
			}
		case call.Operation == "DIRECT_EXECUTION" && call.ResourceType == "ASSET":
			if !resources[app.ResourceUse{Type: "ASSET", ID: call.ResourceID, Action: "execution.invoke"}] ||
				!resources[app.ResourceUse{Type: "ASSET", ID: call.ResourceID, Action: "asset.context.read"}] {
				return bad()
			}
		default:
			return bad()
		}
	}
	if answer.ExecutionID == "" {
		// Denials and terminal service executions can have no child execution.
		if outcomes["SUCCESS"] || directEvidence || len(answer.ExecutionIDs) != 0 || len(answer.Result) != 0 {
			return bad()
		}
		return nil
	}
	if len(answer.ExecutionIDs) == 0 {
		answer.ExecutionIDs = []string{answer.ExecutionID}
	}
	for _, executionID := range answer.ExecutionIDs {
		if executionID == "" {
			return bad()
		}
	}
	var result struct {
		Status string `json:"status"`
		Steps  []struct {
			ID string `json:"execution_id"`
		} `json:"step_executions"`
	}
	if json.Unmarshal(answer.Result, &result) != nil || !outcomes[result.Status] || len(result.Steps) == 0 || result.Steps[0].ID != answer.ExecutionID {
		return bad()
	}
	return nil
}

func (s *Server) authorizePreparedModelAnswer(st app.State, p governance.Principal, session app.Session) error {
	a, ok := st.Apps[session.AppID]
	if !ok || !s.canUse(st, p, a) {
		return fail(403, "AUTHORIZATION_DENIED", "应用使用授权已撤销")
	}
	found := false
	for _, release := range a.Releases {
		if release.ID == session.PendingToolTurn.ReleaseID {
			found = true
		}
	}
	if !found {
		return fail(409, "VERSION_INCOMPATIBLE", "原发布不存在，不能提交模型答案")
	}
	for _, c := range session.PendingToolTurn.PreparedAnswer.Resources {
		if !s.canResource(st, p, c.Type, c.ID, c.Action) {
			return fail(403, "AUTHORIZATION_DENIED", "模型答案资源授权已撤销")
		}
	}
	for _, c := range session.PendingToolTurn.HistoryResources {
		if !s.canResource(st, p, c.Type, c.ID, c.Action) {
			return fail(403, "AUTHORIZATION_DENIED", "模型答案历史资源授权已撤销")
		}
	}
	return nil
}

func validateHistoricalModelResources(resources []app.ResourceUse) error {
	seen := map[app.ResourceUse]bool{}
	for _, resource := range resources {
		if resource.ID == "" || seen[resource] ||
			(resource.Type != "SERVICE" || resource.Action != "service.invoke") &&
				(resource.Type != "ASSET" || resource.Action != "execution.invoke" &&
					resource.Action != "asset.context.read" && resource.Action != "asset.discover") {
			return fail(409, "REFERENCE_NOT_READY", "模型答案历史资源凭据不完整")
		}
		seen[resource] = true
	}
	return nil
}

func (s *Server) recoverPreparedModelAnswer(w http.ResponseWriter, r *http.Request, p governance.Principal, session app.Session) error {
	if session.PendingToolTurn.PreparedAnswer == nil && session.PendingToolTurn.Continuation != nil {
		return s.resumeModelExplanation(w, r, p, session)
	}
	s.mu.Lock()
	_, running := s.running[session.ID]
	s.mu.Unlock()
	if running {
		return fail(409, "REFERENCE_NOT_READY", "原模型轮次仍在执行，请稍后查询")
	}
	if err := validatePreparedModelAnswer(session); err != nil {
		return err
	}
	pending := session.PendingToolTurn
	p.ApplicationID, p.ReleaseID, p.TurnID, p.Purpose = session.AppID, pending.ReleaseID, pending.TurnID, "execution_recovery"
	if err := s.authorizePreparedModelAnswer(s.Store.ReadOperational(), p, session); err != nil {
		return err
	}
	answer := *pending.PreparedAnswer
	if err := s.completeServiceTurn(r.Context(), p, session, pending.TurnID, pending.UserMessage, answer, answer.Resources, pending.DisableTitle, requestID(r)); err != nil {
		return err
	}
	Write(w, map[string]any{"state": "COMPLETED", "turn_id": pending.TurnID, "message_id": answer.ID,
		"safe_to_resubmit_same_key": false, "reasoning_resumed": false})
	return nil
}
