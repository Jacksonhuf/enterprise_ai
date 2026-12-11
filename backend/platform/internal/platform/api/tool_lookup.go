package api

import (
	"encoding/json"
	"net/http"
	"reflect"

	app "github.com/Tencent/WeKnora/internal/platform/applications"
	"github.com/Tencent/WeKnora/internal/platform/governance"
)

// This is observation only: even COMPLETED never releases a model turn or resumes reasoning.
func (s *Server) lookupToolExecutions(w http.ResponseWriter, r *http.Request) error {
	p := Principal(r)
	session, err := s.owned(p, r.PathValue("session_id"))
	if err != nil {
		return err
	}
	var body struct{}
	if err = Decode(r, &body); err != nil {
		return err
	}
	pending := session.PendingToolTurn
	if pending == nil || session.PendingServiceTurn != nil || pending.TurnID == "" || pending.TurnID != session.ActiveTurnID ||
		pending.ReleaseID == "" || pending.AssistantMessageID == "" || pending.UserMessage.ID == "" ||
		pending.UserMessage.SessionID != session.ID || pending.UserMessage.Role != "user" || len(pending.Calls) == 0 || len(pending.Calls) > 8 {
		return fail(409, "REFERENCE_NOT_READY", "没有完整可信的模型工具轮次凭据")
	}
	s.mu.Lock()
	_, running := s.running[session.ID]
	s.mu.Unlock()
	if running {
		return fail(409, "REFERENCE_NOT_READY", "原轮次仍在执行，请稍后查询")
	}
	found := false
	for _, release := range s.Store.ReadOperational().Apps[session.AppID].Releases {
		if release.ID == pending.ReleaseID {
			found = true
		}
	}
	if !found {
		return fail(409, "VERSION_INCOMPATIBLE", "原发布不存在，不能查询执行")
	}
	p.ApplicationID, p.ReleaseID, p.TurnID, p.Purpose = session.AppID, pending.ReleaseID, pending.TurnID, "execution_recovery"
	seen := make(map[string]bool)
	for _, call := range pending.Calls {
		if call.ID == "" || call.ID != call.IdempotencyKey || seen[call.ID] || !validRecoveryDigest.MatchString(call.RequestDigest) || call.ResourceID == "" ||
			(call.Operation != "SERVICE_EXECUTION" || call.ResourceType != "SERVICE") && (call.Operation != "DIRECT_EXECUTION" || call.ResourceType != "ASSET") ||
			call.State != "STARTED" && call.State != "RESPONSE_RECEIVED" && call.State != "REJECTED" && call.State != "UNCERTAIN" {
			return fail(409, "REFERENCE_NOT_READY", "工具调用凭据不完整")
		}
		seen[call.ID] = true
		if err = s.authorizeToolLookup(p, call); err != nil {
			return err
		}
	}
	type callStatus struct {
		Index           int    `json:"index"`
		Operation       string `json:"operation"`
		ResourceType    string `json:"resource_type"`
		ResourceID      string `json:"resource_id"`
		CheckpointState string `json:"checkpoint_state"`
		ExecutionState  string `json:"execution_state"`
	}
	statuses := make([]callStatus, 0, len(pending.Calls))
	for i, call := range pending.Calls {
		raw, lookupErr := s.Client.Do(r.Context(), p, "POST", "/internal/v1/execution-requests/lookup", map[string]any{
			"operation": call.Operation, "idempotency_key": call.IdempotencyKey, "request_digest": call.RequestDigest,
		}, "")
		if lookupErr != nil {
			return lookupErr
		}
		var result struct {
			Operation string `json:"operation"`
			State     string `json:"state"`
		}
		if json.Unmarshal(raw, &result) != nil || result.Operation != call.Operation || (result.State != "UNKNOWN" && result.State != "COMPLETED") {
			return fail(502, "REFERENCE_NOT_READY", "提供方返回的执行状态无效")
		}
		statuses = append(statuses, callStatus{i + 1, call.Operation, call.ResourceType, call.ResourceID, call.State, result.State})
	}
	// Recheck after remote I/O: revoked grants or a changed turn must not expose a stale snapshot.
	current, err := s.owned(p, session.ID)
	if err != nil {
		return err
	}
	if current.ActiveTurnID != session.ActiveTurnID || !reflect.DeepEqual(current.PendingToolTurn, pending) {
		return fail(409, "VERSION_INCOMPATIBLE", "工具轮次状态已变更，请重新查询")
	}
	for _, call := range pending.Calls {
		if err = s.authorizeToolLookup(p, call); err != nil {
			return err
		}
	}
	Write(w, map[string]any{"state": "TOOL_EXECUTION_STATUS", "turn_id": pending.TurnID, "calls": statuses,
		"safe_to_resubmit_same_key": false, "reasoning_resumed": false})
	return nil
}

func (s *Server) authorizeToolLookup(p governance.Principal, call app.ToolCallReceipt) error {
	actions := []string{"service.invoke"}
	if call.ResourceType == "ASSET" {
		actions = []string{"execution.invoke", "asset.context.read"}
	}
	for _, action := range actions {
		if !s.CanResource(p, call.ResourceType, call.ResourceID, action) {
			return fail(403, "AUTHORIZATION_DENIED", "工具资源授权已撤销")
		}
	}
	return nil
}
