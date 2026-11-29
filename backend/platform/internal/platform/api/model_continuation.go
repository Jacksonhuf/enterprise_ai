package api

import (
	"context"
	"net/http"
	"reflect"
	"time"

	agentruntime "github.com/Tencent/WeKnora/internal/platform/adapters/runtime"
	app "github.com/Tencent/WeKnora/internal/platform/applications"
	"github.com/Tencent/WeKnora/internal/platform/governance"
)

func continuationSession(session app.Session, c app.ModelContinuation) app.Session {
	pending := *session.PendingToolTurn
	executionIDs := append([]string(nil), c.ExecutionIDs...)
	if len(executionIDs) == 0 {
		executionIDs = []string{c.ExecutionID}
	}
	pending.PreparedAnswer = &app.Message{ID: pending.AssistantMessageID, SessionID: session.ID, Role: "assistant", Content: "continuation-validation", Completed: true,
		ReleaseID: pending.ReleaseID, TurnID: pending.TurnID, AuthorizationProfile: 1, Result: c.Result,
		ExecutionID: c.ExecutionID, ExecutionIDs: executionIDs, Resources: c.Resources}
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
				if _, err := agentruntime.ContinuationMessages(*c); err != nil || c.CallCount != len(pending.Calls) {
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
	p.ApplicationID, p.ReleaseID, p.TurnID, p.Purpose = session.AppID, pending.ReleaseID, pending.TurnID, "execution_recovery"
	var modelID string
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
		for _, release := range st.Apps[session.AppID].Releases {
			if release.ID == pending.ReleaseID {
				modelID = release.Config.ModelPrompt.ModelID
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
	engine := &agentruntime.Engine{Models: s.Models}
	content, err := engine.ExplainContinuation(ctx, modelID, *c)
	if err != nil {
		return fail(503, "CAPABILITY_UNAVAILABLE", "模型恢复说明未完成，未重新执行工具")
	}
	answer := *check.PendingToolTurn.PreparedAnswer
	answer.Content = content
	answer.CreatedAt = app.Now()
	expected := *pending
	expected.ResumeAttempts++
	expected.ResumeLeaseID = leaseID
	expected.ResumeLeaseUntil = leaseUntil
	session.PendingToolTurn = &expected
	if err = s.prepareModelAnswer(ctx, p, session, pending.TurnID, answer, pending.DisableTitle); err != nil {
		return err
	}
	// Re-read the prepared record and use the same CAS completion path as ordinary prepared recovery.
	prepared, err := s.owned(p, session.ID)
	if err != nil {
		return err
	}
	if err = s.completeServiceTurn(ctx, p, prepared, pending.TurnID, pending.UserMessage, answer, answer.Resources, pending.DisableTitle, requestID(r)); err != nil {
		return err
	}
	Write(w, map[string]any{"state": "COMPLETED", "turn_id": pending.TurnID, "message_id": answer.ID, "reasoning_resumed": true, "safe_to_resubmit_same_key": false, "tools_enabled": false})
	return nil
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
