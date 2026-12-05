package api

import (
	"context"
	"crypto/sha256"
	"encoding/hex"
	"net/http"
	"strings"

	app "github.com/Tencent/WeKnora/internal/platform/applications"
	"github.com/Tencent/WeKnora/internal/platform/governance"
)

func planQueryDigest(query string) string {
	sum := sha256.Sum256([]byte(strings.TrimSpace(query)))
	return "sha256:" + hex.EncodeToString(sum[:])
}

func planCapabilityEnabled(release app.Release, capability string) bool {
	enabled := map[string]bool{}
	for _, tool := range release.Config.CapabilityRefs.ToolNames {
		enabled[tool] = true
	}
	switch capability {
	case "ASSET_DISCOVERY":
		return enabled["cognitive_discover_assets"]
	case "ASSET_CONTEXT":
		return enabled["cognitive_get_asset_context"]
	case "RELATIONAL_SEMANTIC_QUERY":
		return enabled["cognitive_execute_relational"]
	case "BASIC_METRIC":
		return enabled["cognitive_execute"] || enabled["cognitive_execute_task"]
	case "BASIC_RULE", "GRAPH_QUERY", "DOCUMENT_RETRIEVAL":
		return enabled["cognitive_execute_task"]
	case "SERVICE_EXECUTION":
		return enabled["cognitive_call_service"]
	default:
		return false
	}
}

func (s *Server) planRevisionRecorder(
	p governance.Principal,
	session app.Session,
	turn string,
	user app.Message,
	assistantID string,
) func(context.Context, app.PlanRevisionDraft) (*app.ExecutionPlan, error) {
	digest := planQueryDigest(user.Content)
	return func(ctx context.Context, draft app.PlanRevisionDraft) (*app.ExecutionPlan, error) {
		var saved *app.ExecutionPlan
		err := s.applySessionMutation(ctx, func(st *app.State) error {
			v, ok := st.Sessions[session.ID]
			if !ok || v.TenantID != p.TenantID || v.OwnerID != p.UserID ||
				v.AppID != p.ApplicationID || v.ActiveTurnID != turn {
				return fail(409, "VERSION_INCOMPATIBLE", "计划轮次状态已变更")
			}
			if err := requireChatLease(v, session); err != nil {
				return err
			}
			application, ok := st.Apps[v.AppID]
			if !ok || !s.canUse(*st, p, application) {
				return fail(403, "AUTHORIZATION_DENIED", "应用使用授权已撤销")
			}
			var release app.Release
			found := false
			for _, candidate := range application.Releases {
				if candidate.ID == p.ReleaseID {
					release = candidate
					found = true
					break
				}
			}
			if !found {
				return fail(409, "VERSION_INCOMPATIBLE", "应用发布已变化")
			}
			if v.PendingToolTurn == nil {
				v.PendingToolTurn = &app.PendingToolTurn{
					TurnID: turn, ReleaseID: p.ReleaseID, AssistantMessageID: assistantID,
					UserMessage: user, ReadOnlyEvidence: true,
				}
			} else if v.PendingToolTurn.TurnID != turn || v.PendingToolTurn.ReleaseID != p.ReleaseID ||
				v.PendingToolTurn.AssistantMessageID != assistantID || v.PendingToolTurn.UserMessage.ID != user.ID {
				return fail(409, "VERSION_INCOMPATIBLE", "计划轮次关联已变更")
			}
			for _, step := range draft.Steps {
				if !planCapabilityEnabled(release, step.CapabilityType) {
					return fail(403, "AUTHORIZATION_DENIED", "当前发布未启用计划中的能力")
				}
				if step.AssetID != "" && !s.canResource(*st, p, "ASSET", step.AssetID, "asset.context.read") {
					return fail(403, "AUTHORIZATION_DENIED", "计划资产未授权或已撤权")
				}
			}
			current := v.ActivePlan
			if current != nil && current.TurnID != turn {
				current = nil
			}
			next, err := app.BuildPlanRevision(
				current, draft, p.TenantID, p.UserID, p.ApplicationID, p.ReleaseID,
				turn, digest,
			)
			if err != nil {
				return fail(400, "INVALID_REQUEST", "计划修订无效")
			}
			v.ActivePlan = next
			v.UpdatedAt = app.Now()
			st.Sessions[v.ID] = v
			appendAudit(st, p, "application.plan.update", next.ID, "success", "", "")
			saved = app.CloneExecutionPlan(next)
			return nil
		})
		return saved, err
	}
}

func (s *Server) savePlanState(
	p governance.Principal,
	session app.Session,
	turn string,
) func(context.Context, *app.ExecutionPlan) error {
	return func(ctx context.Context, next *app.ExecutionPlan) error {
		if next == nil {
			return fail(400, "INVALID_REQUEST", "计划状态无效")
		}
		next = app.CloneExecutionPlan(next)
		return s.applySessionMutation(ctx, func(st *app.State) error {
			v, ok := st.Sessions[session.ID]
			if !ok || v.TenantID != p.TenantID || v.OwnerID != p.UserID ||
				v.AppID != p.ApplicationID || v.ActiveTurnID != turn {
				return fail(409, "VERSION_INCOMPATIBLE", "计划轮次状态已变更")
			}
			if err := requireChatLease(v, session); err != nil {
				return err
			}
			current := v.ActivePlan
			if current == nil || current.ID != next.ID || current.Revision != next.Revision ||
				current.TenantID != p.TenantID || current.OwnerID != p.UserID ||
				current.ApplicationID != p.ApplicationID || current.ReleaseID != p.ReleaseID ||
				current.TurnID != turn {
				return fail(409, "VERSION_INCOMPATIBLE", "计划版本或范围已变更")
			}
			application, ok := st.Apps[v.AppID]
			if !ok || !s.canUse(*st, p, application) {
				return fail(403, "AUTHORIZATION_DENIED", "应用使用授权已撤销")
			}
			for _, step := range next.Steps {
				if step.AssetID != "" && !s.canResource(*st, p, "ASSET", step.AssetID, "asset.context.read") {
					return fail(403, "AUTHORIZATION_DENIED", "计划资产授权已撤销")
				}
			}
			next.UpdatedAt = app.Now()
			v.ActivePlan = next
			v.UpdatedAt = next.UpdatedAt
			st.Sessions[v.ID] = v
			return nil
		})
	}
}

func (s *Server) plan(w http.ResponseWriter, r *http.Request) error {
	p := Principal(r)
	session, _, err := s.ownedWithState(r.Context(), p, r.PathValue("session_id"))
	if err != nil {
		return err
	}
	plan := session.ActivePlan
	if plan == nil || plan.ID != r.PathValue("plan_id") ||
		plan.TenantID != p.TenantID || plan.OwnerID != p.UserID {
		return fail(404, "ASSET_UNAVAILABLE", "计划不存在或不可访问")
	}
	w.Header().Set("Cache-Control", "no-store")
	Write(w, map[string]any{"plan": app.CloneExecutionPlan(plan)})
	return nil
}

func (s *Server) planEvidence(w http.ResponseWriter, r *http.Request) error {
	p := Principal(r)
	session, _, err := s.ownedWithState(r.Context(), p, r.PathValue("session_id"))
	if err != nil {
		return err
	}
	plan := session.ActivePlan
	if plan == nil || plan.ID != r.PathValue("plan_id") ||
		plan.TenantID != p.TenantID || plan.OwnerID != p.UserID {
		return fail(404, "ASSET_UNAVAILABLE", "计划不存在或不可访问")
	}
	w.Header().Set("Cache-Control", "no-store")
	Write(w, app.AggregatePlanEvidence(plan))
	return nil
}
