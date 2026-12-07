package api

import (
	"context"
	"errors"
	"github.com/Tencent/WeKnora/internal/models/chat"
	agentruntime "github.com/Tencent/WeKnora/internal/platform/adapters/runtime"
	app "github.com/Tencent/WeKnora/internal/platform/applications"
	"github.com/Tencent/WeKnora/internal/types"
	"net/http"
	"strconv"
	"strings"
	"time"
)

func (s *Server) models(w http.ResponseWriter, r *http.Request) error {
	if e := s.requireBuild(Principal(r)); e != nil {
		return e
	}
	items, err := s.modelOptions(r.Context(), Principal(r))
	if err != nil {
		return fail(503, "CAPABILITY_UNAVAILABLE", "模型目录暂不可用")
	}
	Write(w, map[string]any{"items": items})
	return nil
}
func (s *Server) testModel(w http.ResponseWriter, r *http.Request) error {
	p := Principal(r)
	if e := s.requireAdmin(p); e != nil {
		return e
	}
	id := r.PathValue("id")
	if strings.HasPrefix(id, hostModelPrefix) {
		ctx, cancel := context.WithTimeout(r.Context(), 15*time.Second)
		defer cancel()
		model, err := s.modelClient(ctx, p, id)
		if err == nil {
			var response *types.ChatResponse
			response, err = model.Chat(ctx, []chat.Message{{Role: "user", Content: "Reply with OK."}}, &chat.ChatOptions{})
			if err == nil && (response == nil || strings.TrimSpace(response.Content) == "") {
				err = errors.New("empty model response")
			}
		}
		if err != nil {
			s.event(p, "model.connection.test", id, "failed", "")
			return mapModelProbeFailure(w, agentruntime.ModelProbeResult{}, agentruntime.ClassifyModelError(ctx, err))
		}
		s.event(p, "model.connection.test", id, "success", "")
		Write(w, map[string]any{"status": "VERIFIED", "usage": agentruntime.ProviderUsage{Status: agentruntime.UsageStatusUnknown}})
		return nil
	}
	probe, err := s.Models.TestWithResult(r.Context(), id)
	if err != nil {
		s.event(p, "model.connection.test", id, "failed", "")
		return mapModelProbeFailure(w, probe, err)
	}
	s.event(p, "model.connection.test", id, "success", "")
	Write(w, map[string]any{"status": "VERIFIED", "usage": probe.Usage})
	return nil
}

func mapModelProbeFailure(w http.ResponseWriter, probe agentruntime.ModelProbeResult, err error) error {
	var me *agentruntime.ModelError
	if errors.As(err, &me) {
		switch me.Kind {
		case agentruntime.ModelErrorRateLimited:
			if probe.RetryAfterSec > 0 {
				w.Header().Set("Retry-After", strconv.Itoa(probe.RetryAfterSec))
			}
			return fail(429, "CAPABILITY_UNAVAILABLE", "模型供应商限流，请稍后重试")
		case agentruntime.ModelErrorTimeout:
			return fail(504, "EXECUTION_TIMEOUT", "模型连接测试超时，请检查服务端模型端点与网络")
		case agentruntime.ModelErrorCanceled:
			return fail(409, "EXECUTION_TIMEOUT", "模型连接测试已取消")
		}
	}
	return fail(503, "CAPABILITY_UNAVAILABLE", "连接测试失败，请检查服务端模型配置及凭据")
}

func mapChatModelFailure(w http.ResponseWriter, ctx context.Context, err error) error {
	var me *agentruntime.ModelError
	if errors.As(err, &me) {
		switch me.Kind {
		case agentruntime.ModelErrorRateLimited:
			if secs := me.RetryAfterSeconds(); secs > 0 {
				w.Header().Set("Retry-After", strconv.Itoa(secs))
			}
			return fail(429, "CAPABILITY_UNAVAILABLE", "模型供应商限流，请稍后重试")
		case agentruntime.ModelErrorTimeout:
			return fail(504, "EXECUTION_TIMEOUT", "模型执行超时，未生成业务结论")
		case agentruntime.ModelErrorCanceled:
			return fail(409, "EXECUTION_TIMEOUT", "本次接收已停止；远端执行状态须另行确认")
		}
	}
	if ctx != nil && errors.Is(ctx.Err(), context.Canceled) {
		return fail(409, "EXECUTION_TIMEOUT", "本次接收已停止；远端执行状态须另行确认")
	}
	return fail(503, "CAPABILITY_UNAVAILABLE", "模型或受控工具执行未成功，未生成业务结论")
}
func (s *Server) runtimeStatus(w http.ResponseWriter, r *http.Request) error {
	enabled := s.configuredModels()
	if models, err := s.modelOptions(r.Context(), Principal(r)); err == nil {
		for _, model := range models {
			enabled = enabled || model.Configured
		}
	}
	st := s.Store.ReadOperational()
	payload := map[string]any{
		"mode": "validation", "agent_engine": "weknora-react", "models_configured": enabled,
		"host_knowledge_enabled": s.HostAuth != nil,
		"host_mcp_enabled":       s.hostMCP != nil,
		"host_models_enabled":    s.HostModels != nil,
		"outbox_pending":         app.CountPendingOutbox(st),
		"catalog_source":         s.effectiveCatalogSource(),
		"catalog_compatibility":  catalogCompatibility(s.effectiveCatalogSource()),
	}
	if catalogCompatibility(s.effectiveCatalogSource()) {
		payload["catalog_warning"] = "当前资产目录来自兼容路径，不是目标架构；请切换到 ABC_A4。"
	}
	if s.Client != nil && strings.TrimSpace(s.Client.BaseURL) != "" {
		payload["cognitive_url"] = s.Client.BaseURL
	}
	reconcile := s.reconcileState.get()
	if !reconcile.At.IsZero() && !reconcile.stale(time.Now(), 10*time.Minute) {
		payload["delivery_reconcile_alert"] = reconcile.alert()
	}
	payload["observability"] = s.observabilityHints()
	Write(w, payload)
	return nil
}

func (s *Server) configuredModels() bool {
	for _, m := range s.Models.List() {
		if m.ID != "validation-only" && m.Configured {
			return true
		}
	}
	return false
}
