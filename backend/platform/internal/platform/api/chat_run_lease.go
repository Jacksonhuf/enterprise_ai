package api

import (
	"context"
	"regexp"
	"time"

	app "github.com/Tencent/WeKnora/internal/platform/applications"
	"github.com/Tencent/WeKnora/internal/platform/governance"
)

var journaledChatLease = regexp.MustCompile(`^chat_journal_v1_[0-9a-f]{24}$`)

func requireChatLease(current, expected app.Session) error {
	if expected.RunLeaseID == "" {
		if current.RunLeaseID != "" || current.RunLeaseUntil != 0 {
			return fail(409, "REFERENCE_NOT_READY", "原聊天运行租约仍需核实")
		}
		return nil
	}
	if current.RunLeaseID != expected.RunLeaseID || current.RunLeaseUntil <= time.Now().UnixMilli() {
		return fail(409, "VERSION_INCOMPATIBLE", "原聊天运行租约已失效")
	}
	return nil
}

func (s *Server) checkChatLease(ctx context.Context, p governance.Principal, session app.Session, turn string) error {
	if err := ctx.Err(); err != nil {
		return err
	}
	v, err := s.owned(p, session.ID)
	if err != nil {
		return err
	}
	if v.ActiveTurnID != turn {
		return fail(409, "VERSION_INCOMPATIBLE", "聊天轮次已变更")
	}
	return requireChatLease(v, session)
}

func (s *Server) maintainChatLease(ctx context.Context, cancelRun context.CancelFunc, p governance.Principal, session app.Session, turn string) func() {
	stop, done := make(chan struct{}), make(chan struct{})
	go func() {
		defer close(done)
		ticker := time.NewTicker(10 * time.Second)
		defer ticker.Stop()
		for {
			select {
			case <-ctx.Done():
				return
			case <-stop:
				return
			case <-ticker.C:
				refresh, cancel := context.WithTimeout(context.WithoutCancel(ctx), 5*time.Second)
				err := s.applySessionMutation(refresh, func(st *app.State) error {
					v, ok := st.Sessions[session.ID]
					if !ok || v.TenantID != p.TenantID || v.OwnerID != p.UserID || v.AppID != session.AppID || v.ActiveTurnID != turn {
						return fail(409, "VERSION_INCOMPATIBLE", "聊天轮次已变更")
					}
					if err := requireChatLease(v, session); err != nil {
						return err
					}
					v.RunLeaseUntil = time.Now().Add(90 * time.Second).UnixMilli()
					st.Sessions[v.ID] = v
					return nil
				})
				cancel()
				if err != nil {
					cancelRun()
					return
				}
			}
		}
	}()
	return func() { close(stop); <-done }
}

// Recovery may take over an expired original chat, but never unlock unknown business execution.
func (s *Server) recoverableChatSession(ctx context.Context, p governance.Principal, session app.Session) (app.Session, error) {
	var result app.Session
	err := s.applySessionMutation(ctx, func(st *app.State) error {
		v, ok := st.Sessions[session.ID]
		if !ok || v.OwnerID != p.UserID || v.TenantID != p.TenantID || v.AppID != session.AppID {
			return fail(404, "ASSET_UNAVAILABLE", "会话不存在或不可访问")
		}
		if v.ActiveTurnID != session.ActiveTurnID {
			return fail(409, "VERSION_INCOMPATIBLE", "聊天轮次已变更")
		}
		current, exists := st.Apps[v.AppID]
		if !exists || !s.canUse(*st, p, current) {
			return fail(403, "AUTHORIZATION_DENIED", "应用使用授权已撤销")
		}
		if v.RunLeaseID != "" || v.RunLeaseUntil != 0 {
			if v.RunLeaseID == "" || v.RunLeaseUntil <= 0 {
				return fail(409, "REFERENCE_NOT_READY", "原聊天运行租约不完整")
			}
			if v.RunLeaseUntil > time.Now().UnixMilli() {
				return fail(409, "REFERENCE_NOT_READY", "原聊天仍持有运行租约")
			}
			// This proof is valid only for this journal protocol. Legacy/unknown
			// writers and any persisted receipt must retain the active turn.
			if journaledChatLease.MatchString(v.RunLeaseID) && v.PendingServiceTurn == nil && v.PendingToolTurn == nil {
				v.ActiveTurnID = ""
			}
			v.RunLeaseID = ""
			v.RunLeaseUntil = 0
			v.UpdatedAt = app.Now()
			st.Sessions[v.ID] = v
		}
		if v.PendingToolTurn != nil && v.ActivePlan != nil && v.ActivePlan.TurnID == v.ActiveTurnID {
			plan := app.CloneExecutionPlan(v.ActivePlan)
			changed := false
			for _, call := range v.PendingToolTurn.Calls {
				if call.State != "STARTED" && call.State != "UNCERTAIN" {
					continue
				}
				if app.MarkPlanStepUncertain(plan, call.ID, "EXECUTION_UNCERTAIN") {
					changed = true
				}
			}
			if changed {
				plan.UpdatedAt = app.Now()
				v.ActivePlan = plan
				v.UpdatedAt = plan.UpdatedAt
				st.Sessions[v.ID] = v
			}
		}
		result = v
		return nil
	})
	return result, err
}
