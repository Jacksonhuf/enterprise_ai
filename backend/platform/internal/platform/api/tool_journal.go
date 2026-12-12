package api

import (
	"context"
	"encoding/base64"
	"encoding/json"

	app "github.com/Tencent/WeKnora/internal/platform/applications"
	"github.com/Tencent/WeKnora/internal/platform/governance"
)

const sealedRecoveryPrefix = "base64:"

func sealRecoveryRequest(raw json.RawMessage) json.RawMessage {
	if len(raw) == 0 {
		return raw
	}
	encoded := base64.StdEncoding.EncodeToString(raw)
	return json.RawMessage(`{"sealed":"` + encoded + `"}`)
}

func (s *Server) toolCallRecorder(p governance.Principal, session app.Session, turn string, user app.Message, assistantID string) func(context.Context, app.ToolCallReceipt) error {
	return func(ctx context.Context, record app.ToolCallReceipt) error {
		if record.ID == "" || record.ID != record.IdempotencyKey || record.ToolName == "" || !validRecoveryDigest.MatchString(record.RequestDigest) || record.ResourceID == "" ||
			len(record.RecoveryRequest) == 0 || len(record.RecoveryRequest) > 64<<10 || !json.Valid(record.RecoveryRequest) ||
			(record.Operation != "SERVICE_EXECUTION" || record.ResourceType != "SERVICE") && (record.Operation != "DIRECT_EXECUTION" || record.ResourceType != "ASSET") ||
			record.State != "STARTED" && record.State != "RESPONSE_RECEIVED" && record.State != "REJECTED" && record.State != "UNCERTAIN" ||
			record.State == "REJECTED" && (record.ResponseStatus < 400 || record.ResponseStatus >= 500 || record.ErrorCode == "") {
			return fail(409, "VERSION_INCOMPATIBLE", "工具恢复凭据不完整")
		}
		sealed, err := sealRecoveryRequest(s.SigningKey, record)
		if err != nil {
			return fail(409, "VERSION_INCOMPATIBLE", "工具恢复凭据无法加密")
		}
		return s.applySessionMutation(ctx, func(st *app.State) error {
			v, ok := st.Sessions[session.ID]
			if !ok || v.TenantID != p.TenantID || v.OwnerID != p.UserID || v.AppID != p.ApplicationID || v.ActiveTurnID != turn {
				return fail(409, "VERSION_INCOMPATIBLE", "轮次状态已变更")
			}
			if err := requireChatLease(v, session); err != nil {
				return err
			}
			current, ok := st.Apps[v.AppID]
			if !ok || !s.canUse(*st, p, current) {
				return fail(403, "AUTHORIZATION_DENIED", "应用授权已撤销")
			}
			actions := []string{"service.invoke"}
			if record.ResourceType == "ASSET" {
				actions = []string{"execution.invoke", "asset.context.read"}
			}
			for _, action := range actions {
				if !s.canResource(*st, p, record.ResourceType, record.ResourceID, action) {
					return fail(403, "AUTHORIZATION_DENIED", "工具资源授权已撤销")
				}
			}
			pending := app.PendingToolTurn{TurnID: turn, ReleaseID: p.ReleaseID, AssistantMessageID: assistantID, UserMessage: user}
			if v.PendingToolTurn != nil {
				pending = *v.PendingToolTurn
				pending.Calls = append([]app.ToolCallReceipt(nil), pending.Calls...)
				if pending.PreparedAnswer != nil {
					return fail(409, "VERSION_INCOMPATIBLE", "模型答案已准备完成，禁止继续派发工具")
				}
				if pending.TurnID != turn || pending.ReleaseID != p.ReleaseID || pending.AssistantMessageID != assistantID {
					return fail(409, "VERSION_INCOMPATIBLE", "工具轮次关联已变更")
				}
			}
			pending.ReadOnlyEvidence = false
			found := -1
			for i, previous := range pending.Calls {
				if previous.ID == record.ID {
					found = i
					continue
				}
				if previous.State == "UNCERTAIN" && record.State == "STARTED" {
					return fail(409, "REFERENCE_NOT_READY", "原调用结果未知，禁止继续派发")
				}
			}
			if found < 0 {
				if record.State != "STARTED" || len(pending.Calls) >= 8 {
					return fail(409, "VERSION_INCOMPATIBLE", "工具记录不符合受理顺序")
				}
				record.RecoveryRequest = sealed
				pending.Calls = append(pending.Calls, record)
				// Keep the last complete model boundary. If this dispatch is
				// interrupted, recovery may append its authoritative result
				// after confirming the original request by idempotency key.
			} else {
				previous := pending.Calls[found]
				if previous.State != "STARTED" || record.State == "STARTED" || previous.ToolName != record.ToolName || previous.Operation != record.Operation || previous.RequestDigest != record.RequestDigest || previous.ResourceType != record.ResourceType || previous.ResourceID != record.ResourceID || previous.IdempotencyKey != record.IdempotencyKey || !encryptedRecoveryRequestsEqual(s.SigningKey, previous, record) {
					return fail(409, "VERSION_INCOMPATIBLE", "工具调用关联或状态已变更")
				}
				record.RecoveryRequest = sealed
				pending.Calls[found] = record
			}
			v.PendingToolTurn = &pending
			v.UpdatedAt = app.Now()
			st.Sessions[v.ID] = v
			return nil
		})
	}
}
