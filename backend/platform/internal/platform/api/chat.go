package api

import (
	"context"
	"crypto/sha256"
	"encoding/json"
	"errors"
	"fmt"
	agentruntime "github.com/Tencent/WeKnora/internal/platform/adapters/runtime"
	app "github.com/Tencent/WeKnora/internal/platform/applications"
	"net/http"
	"regexp"
	"strconv"
	"strings"
	"time"
)

var qtyPattern = regexp.MustCompile(`(?:(?:到|为|至)\s*|(?:目标)?数量\s*[:：]?\s*)([+-]?[0-9][0-9.eE,+-]*)`)
var orderPattern = regexp.MustCompile(`SO[0-9]+`)

func (s *Server) chat(w http.ResponseWriter, r *http.Request) error {
	p := Principal(r)
	session, e := s.owned(p, r.PathValue("session_id"))
	if e != nil {
		return e
	}
	var req struct {
		Query        string `json:"query"`
		DisableTitle bool   `json:"disable_title,omitempty"`
		Channel      string `json:"channel,omitempty"`
	}
	if e = Decode(r, &req); e != nil {
		return e
	}
	if strings.TrimSpace(req.Query) == "" || len([]rune(req.Query)) > 4000 {
		return fail(400, "INVALID_REQUEST", "请输入有效业务问题")
	}
	a := s.Store.ReadOperational().Apps[session.AppID]
	release, ok := app.Current(a)
	if !ok {
		return fail(409, "VERSION_INCOMPATIBLE", "应用没有有效发布")
	}
	if session.ActiveTurnID != "" {
		return fail(409, "VERSION_INCOMPATIBLE", "当前会话仍有执行，请等待或停止")
	}
	s.mu.Lock()
	if _, busy := s.running[session.ID]; busy {
		s.mu.Unlock()
		return fail(409, "VERSION_INCOMPATIBLE", "当前会话仍有执行，请等待或停止")
	}
	ctx, cancel := context.WithCancel(r.Context())
	s.running[session.ID] = cancel
	s.mu.Unlock()
	defer func() { cancel(); s.mu.Lock(); delete(s.running, session.ID); s.mu.Unlock() }()
	turn := app.ID("turn")
	// Versioned IDs attest that every business dispatch first writes a fenced receipt.
	session.RunLeaseID = app.ID("chat_journal_v1")
	if e := s.applySessionMutation(r.Context(), func(st *app.State) error {
		v, exists := st.Sessions[session.ID]
		if !exists || v.OwnerID != p.UserID || v.TenantID != p.TenantID || v.AppID != session.AppID {
			return fail(404, "ASSET_UNAVAILABLE", "会话不存在或不可访问")
		}
		if v.ActiveTurnID != "" {
			return fail(409, "VERSION_INCOMPATIBLE", "当前会话仍有执行，请等待或停止")
		}
		v.ActiveTurnID = turn
		v.RunLeaseID = session.RunLeaseID
		v.RunLeaseUntil = time.Now().Add(90 * time.Second).UnixMilli()
		v.UpdatedAt = app.Now()
		st.Sessions[v.ID] = v
		return nil
	}); e != nil {
		return e
	}
	stopHeartbeat := s.maintainChatLease(ctx, cancel, p, session, turn)
	defer func() {
		stopHeartbeat()
		cleanup, done := context.WithTimeout(context.Background(), 5*time.Second)
		defer done()
		_ = s.applySessionMutation(cleanup, func(st *app.State) error {
			v, ok := st.Sessions[session.ID]
			if !ok || v.ActiveTurnID != turn || v.RunLeaseID != session.RunLeaseID {
				return nil
			}
			v.RunLeaseID = ""
			v.RunLeaseUntil = 0
			if v.PendingServiceTurn == nil && v.PendingToolTurn == nil {
				v.ActiveTurnID = ""
			}
			v.UpdatedAt = app.Now()
			st.Sessions[v.ID] = v
			return nil
		})
	}()
	user := app.Message{ID: app.ID("message"), SessionID: session.ID, Role: "user", Content: req.Query, CreatedAt: app.Now(), Completed: true}
	answer := app.Message{ID: app.ID("message"), SessionID: session.ID, Role: "assistant", CreatedAt: app.Now(), ReleaseID: release.ID, TurnID: turn, Completed: true, AuthorizationProfile: 1}
	p.ApplicationID = a.ID
	p.ReleaseID = release.ID
	p.TurnID = turn
	p.Purpose = "application_turn"
	key := app.ID("call")
	order := orderPattern.FindString(req.Query)
	quantity := 0
	quantityPresent := false
	match := qtyPattern.FindStringSubmatch(req.Query)
	if len(match) > 1 {
		quantityPresent = true
		quantity, _ = strconv.Atoi(match[1])
	}
	directReply, intentHandled := deterministicChatReply(req.Query, release)
	var checks []agentruntime.ResourceCheck
	var historyChecks []agentruntime.ResourceCheck
	var result json.RawMessage
	var remoteErr error
	if release.Config.ModelPrompt.ModelID != app.ValidationOnlyModelID {
		if invalidExplicitReplenishmentQuantity(req.Query, release) {
			answer.Content = "目标数量必须为 1 至 100000 的正整数。请修正数量后重试；本轮未执行计算。"
		} else if intentHandled {
			answer.Content = directReply
		} else {
			a4Client, err := s.runtimeA4ClientForRelease(p, release)
			if err != nil {
				return err
			}
			engine := &agentruntime.Engine{Models: s.Models, ResolveHostModel: s.hostModelResolver(p), Client: s.Client, ABC: a4Client, Authorize: s.CanResource, RecordPlan: s.planRevisionRecorder(p, session, turn, user, answer.ID), SavePlanState: s.savePlanState(p, session, turn), RecordCall: s.toolCallRecorder(p, session, turn, user, answer.ID), RecordContinuation: s.modelContinuationRecorder(p, session, turn, req.DisableTitle), CheckRun: func(c context.Context) error { return s.checkChatLease(c, p, session, turn) }}
			visible := s.visibleMessages(p, session)
			run, err := engine.Run(ctx, agentruntime.Request{
				Principal: p, Release: release,
				Session:   app.Session{ID: session.ID, AppID: session.AppID, TenantID: session.TenantID, OwnerID: session.OwnerID, Title: session.Title, Messages: visible},
				MessageID: answer.ID, Query: req.Query,
				AllowUnexecutedAnswer: historyFollowUp(req.Query, visible),
			})
			if err != nil {
				var rejected *agentruntime.ToolRejectedError
				if errors.As(err, &rejected) {
					if e = s.completeRejectedTurn(r.Context(), p, session, turn, user, &answer, rejected, requestID(r)); e != nil {
						return e
					}
					stream := completedStream(answer, req.Query)
					w.Header().Set("Content-Type", "text/event-stream")
					w.Header().Set("Cache-Control", "no-cache")
					_, _ = w.Write(stream)
					if f, ok := w.(http.Flusher); ok {
						f.Flush()
					}
					return nil
				}
				return mapChatModelFailure(w, ctx, err)
			}
			answer.Content = run.Content
			answer.Answer = run.Answer
			answer.Result = run.ServiceResult
			answer.ContextSummaries = append([]app.ContextSummary(nil), run.ContextSummaries...)
			answer.ExecutionID = run.ExecutionID
			answer.ExecutionIDs = append([]string(nil), run.ExecutionIDs...)
			answer.PlanID = run.PlanID
			answer.PlanRevision = run.PlanRevision
			if len(answer.ExecutionIDs) == 0 && answer.ExecutionID != "" {
				answer.ExecutionIDs = []string{answer.ExecutionID}
			}
			result = run.ServiceResult
			checks = run.CheckedResources
			historyChecks = run.HistoryResources
		}
	} else if intentHandled {
		answer.Content = directReply
	} else if quantityPresent && (quantity < 1 || quantity > 100000) {
		answer.Content = "当前验证集只支持SO1002，目标数量必须为1至100000的正整数。本次未执行计算。"
	} else if order == "" {
		answer.Content = "请明确订单与目标数量，例如：SO1002需求增加到350后，有多少物料缺口？当前验证只计算需求、库存与原始缺口，不生成交期承诺。"
	} else if order != "SO1002" || !quantityPresent {
		answer.Content = "当前验证集只支持SO1002，目标数量必须为1至100000的正整数。本次未执行计算。"
	} else {
		usedMetric := false
		if releaseAllowsCognitiveExecute(release) {
			assetID, resolveErr := s.resolveShortageMetricAsset(ctx, p, release)
			if resolveErr != nil {
				return resolveErr
			}
			if assetID != "" {
				metricOK, metricErr := s.executeValidationMetric(ctx, p, session, release, turn, user, &answer, key, assetID, order, quantity, req.DisableTitle)
				if metricErr != nil {
					return metricErr
				}
				if metricOK {
					usedMetric = true
					result = answer.Result
					checks = []agentruntime.ResourceCheck{
						{Type: "ASSET", ID: assetID, Action: "execution.invoke"},
						{Type: "ASSET", ID: assetID, Action: "asset.context.read"},
					}
				}
			}
		}
		if !usedMetric {
			permitted := false
			for _, tool := range release.Config.CapabilityRefs.ToolNames {
				if tool == "cognitive_call_service" {
					permitted = true
				}
			}
			var ref app.ServiceRef
			for _, x := range release.Config.CapabilityRefs.ServiceRefs {
				if x.ServiceID == "replenishment-gap" {
					ref = x
				}
			}
			if !permitted || ref.ServiceID == "" {
				return fail(403, "AUTHORIZATION_DENIED", "当前发布未选择补货分析服务和受控调用能力")
			}
			body := map[string]any{
				"service_ref": ref, "channel": "INTERNAL_APPLICATION",
				"arguments":         map[string]any{"order_id": order, "target_quantity": quantity},
				"execution_options": map[string]int{"max_rows": 100},
				"principal_context": executionPrincipalContext(p),
				"correlation_context": map[string]string{
					"turn_id": turn, "application_release_id": release.ID,
					"assistant_message_id": answer.ID, "tool_call_id": key,
				},
			}
			if !s.CanResource(p, "SERVICE", ref.ServiceID, "service.invoke") {
				return fail(403, "AUTHORIZATION_DENIED", "服务授权已撤销")
			}
			raw, err := json.Marshal(body)
			if err != nil {
				return err
			}
			receipt := &app.PendingServiceTurn{TurnID: turn, ReleaseID: release.ID,
				IdempotencyKey: key, RequestDigest: fmt.Sprintf("sha256:%x", sha256.Sum256(raw)),
				ServiceID: ref.ServiceID, UserMessage: user, AssistantMessageID: answer.ID, DisableTitle: req.DisableTitle}
			if err = s.applySessionMutation(ctx, func(st *app.State) error {
				v, ok := st.Sessions[session.ID]
				if !ok || v.ActiveTurnID != turn || v.OwnerID != p.UserID || v.TenantID != p.TenantID {
					return fail(409, "VERSION_INCOMPATIBLE", "轮次状态已变更")
				}
				if err := requireChatLease(v, session); err != nil {
					return err
				}
				v.PendingServiceTurn = receipt
				st.Sessions[v.ID] = v
				return nil
			}); err != nil {
				return err
			}
			result, remoteErr = s.Client.Do(ctx, p, "POST", "/internal/v1/service-executions", body, key)
			if remoteErr != nil {
				return remoteErr
			}
			projection, projectErr := projectChatServiceResult(result)
			if projectErr != nil {
				return fail(503, "CAPABILITY_UNAVAILABLE", "服务未完成有效计算，不能生成确定结论")
			}
			answer.Content = projection.Content
			answer.Result = result
			answer.ExecutionID = projection.ExecutionID
			answer.ExecutionIDs = []string{projection.ExecutionID}
			checks = append(checks, agentruntime.ResourceCheck{Type: "SERVICE", ID: "replenishment-gap", Action: "service.invoke"})
		}
	}
	for _, c := range checks {
		if !s.CanResource(p, c.Type, c.ID, c.Action) {
			return fail(403, "AUTHORIZATION_DENIED", "资源授权已变更，请重新核对权限")
		}
	}
	answer.Resources = append([]app.ResourceUse(nil), checks...)
	// Revocation is checked again before persisting or exposing a remote result.
	if _, e = s.owned(p, session.ID); e != nil {
		return e
	}
	if ctx.Err() != nil {
		return fail(409, "EXECUTION_TIMEOUT", "本次接收已停止；远端执行状态须另行确认")
	}
	if release.Config.ModelPrompt.ModelID != app.ValidationOnlyModelID && (len(checks) > 0 || answer.PlanID != "") {
		if e = s.prepareModelAnswer(ctx, p, session, turn, user, answer, historyChecks, req.DisableTitle); e != nil {
			return e
		}
	}
	if e = s.completeServiceTurn(r.Context(), p, session, turn, user, answer, checks, req.DisableTitle, requestID(r)); e != nil {
		return e
	}
	stream := completedStream(answer, req.Query)
	w.Header().Set("Content-Type", "text/event-stream")
	w.Header().Set("Cache-Control", "no-cache")
	_, _ = w.Write(stream)
	if f, ok := w.(http.Flusher); ok {
		f.Flush()
	}
	return nil
}
func (s *Server) stop(w http.ResponseWriter, r *http.Request) error {
	p := Principal(r)
	v, e := s.owned(p, r.PathValue("session_id"))
	if e != nil {
		return e
	}
	var req struct {
		MessageID string `json:"message_id"`
	}
	if e = Decode(r, &req); e != nil {
		return e
	}
	var assistant *app.Message
	if req.MessageID != "" {
		for i := range v.Messages {
			m := v.Messages[i]
			if m.ID == req.MessageID && m.Role == "assistant" {
				copy := m
				assistant = &copy
				break
			}
		}
		if assistant == nil && (v.PendingServiceTurn == nil || v.PendingServiceTurn.AssistantMessageID != req.MessageID) {
			return fail(404, "ASSET_UNAVAILABLE", "消息不存在或不属于当前会话")
		}
	} else if v.PendingServiceTurn != nil {
		assistant = &app.Message{
			ID:        v.PendingServiceTurn.AssistantMessageID,
			Role:      "assistant",
			ReleaseID: v.PendingServiceTurn.ReleaseID,
			TurnID:    v.PendingServiceTurn.TurnID,
		}
	}
	s.mu.Lock()
	cancel := s.running[v.ID]
	s.mu.Unlock()
	if cancel == nil && v.ActiveTurnID == "" && v.PendingServiceTurn == nil && v.PendingToolTurn == nil &&
		v.RunLeaseID == "" && v.RunLeaseUntil == 0 {
		return fail(409, "REFERENCE_NOT_READY", "当前没有可停止的执行")
	}
	if cancel != nil {
		cancel()
	}
	remoteCancel := remoteCancelProjection{Status: "NOT_SUPPORTED"}
	if assistant != nil && assistant.ExecutionID != "" {
		cp := p
		cp.ApplicationID = v.AppID
		cp.ReleaseID = assistant.ReleaseID
		cp.TurnID = assistant.TurnID
		cp.Purpose = "execution_cancel"
		raw, err := s.Client.Do(r.Context(), cp, "POST", "/internal/v1/executions/"+assistant.ExecutionID+"/cancel", map[string]any{"reason": "user_stop"}, "stop_"+assistant.ID)
		if err != nil {
			remoteCancel.Status = remoteCancelFailureStatus(err)
		} else {
			remoteCancel = projectRemoteCancelResponse(raw, assistant.ExecutionID)
		}
	}
	recoveryRequired := remoteCancelNeedsRecovery(remoteCancel.Status)
	_ = s.applySessionMutation(r.Context(), func(st *app.State) error {
		cur := st.Sessions[v.ID]
		if cur.ActivePlan != nil && cur.ActivePlan.TurnID == cur.ActiveTurnID {
			app.CancelPlan(cur.ActivePlan)
			cur.ActivePlan.UpdatedAt = app.Now()
		}
		if !recoveryRequired && cur.ActiveTurnID != "" && cur.PendingServiceTurn == nil && cur.PendingToolTurn == nil && cur.RunLeaseID == "" && cur.RunLeaseUntil == 0 {
			cur.ActiveTurnID = ""
			cur.UpdatedAt = app.Now()
			st.Sessions[cur.ID] = cur
		}
		return nil
	})
	out := map[string]any{
		"success":              true,
		"remote_cancel_status": remoteCancel.Status,
		"message":              "已停止本地接收；远端取消状态以 remote_cancel_status 为准",
	}
	if remoteCancel.CancelRequestID != "" {
		out["remote_cancel_request_id"] = remoteCancel.CancelRequestID
	}
	if remoteCancel.TargetID != "" {
		out["remote_cancel_target_id"] = remoteCancel.TargetID
	}
	turnID := v.ActiveTurnID
	if turnID == "" && v.PendingServiceTurn != nil {
		turnID = v.PendingServiceTurn.TurnID
	}
	if turnID == "" && v.PendingToolTurn != nil {
		turnID = v.PendingToolTurn.TurnID
	}
	if turnID != "" {
		out["turn_id"] = turnID
	}
	if recoveryRequired || v.PendingServiceTurn != nil || v.PendingToolTurn != nil || v.RunLeaseID != "" || v.RunLeaseUntil != 0 {
		out["recovery_required"] = true
	}
	if assistant != nil && assistant.ExecutionID != "" {
		out["execution_id"] = assistant.ExecutionID
	}
	Write(w, out)
	return nil
}
func (s *Server) continueStream(w http.ResponseWriter, r *http.Request) error {
	v, e := s.owned(Principal(r), r.PathValue("session_id"))
	if e != nil {
		return e
	}
	id := r.URL.Query().Get("message_id")
	if id == "" {
		return fail(400, "INVALID_REQUEST", "message_id为必填项")
	}
	var found *app.Message
	query := ""
	for i, m := range v.Messages {
		if m.ID == id && m.Role == "assistant" {
			copy := m
			found = &copy
			if i > 0 && v.Messages[i-1].Role == "user" {
				query = v.Messages[i-1].Content
			}
			break
		}
	}
	if found == nil {
		return fail(404, "ASSET_UNAVAILABLE", "消息不存在")
	}
	if !found.Completed {
		return fail(409, "REFERENCE_NOT_READY", "未完成执行不能作为完成消息重放")
	}
	if !s.canReadMessage(s.Store.ReadOperational(), Principal(r), v, *found) {
		return fail(403, "AUTHORIZATION_DENIED", "消息对应资源授权已变更")
	}
	w.Header().Set("Content-Type", "text/event-stream")
	w.Header().Set("Cache-Control", "no-cache")
	_, _ = w.Write(completedStream(*found, query))
	return nil
}
