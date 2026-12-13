package api

import (
	"context"
	"crypto/sha256"
	"encoding/json"
	"fmt"
	"os"
	"strconv"
	"strings"

	app "github.com/Tencent/WeKnora/internal/platform/applications"
	"github.com/Tencent/WeKnora/internal/platform/connectors/abc"
	"github.com/Tencent/WeKnora/internal/platform/connectors/cognitive"
	"github.com/Tencent/WeKnora/internal/platform/governance"
)

const knownShortageMetricObjectID = "metric-shortage-qty"

func releaseAllowsCognitiveExecute(release app.Release) bool {
	for _, tool := range release.Config.CapabilityRefs.ToolNames {
		if tool == "cognitive_execute" || tool == "cognitive_execute_task" {
			return true
		}
	}
	return false
}

func configuredMetricAssetIDs(release app.Release) []string {
	var preferred, legacy []string
	for _, ref := range release.Config.CapabilityRefs.AssetRefs {
		id := strings.TrimSpace(ref.AssetID)
		switch {
		case id == "" || id == "inventory-policy":
			continue
		case isA4AssetID(id):
			preferred = append(preferred, id)
		case id == "chip-gap-metric":
			legacy = append(legacy, id)
		}
	}
	return append(preferred, legacy...)
}

func (s *Server) resolveShortageMetricAsset(ctx context.Context, p governance.Principal, release app.Release) (string, error) {
	if envID := strings.TrimSpace(os.Getenv("COGNARA_B2_METRIC_ASSET_ID")); envID != "" {
		if s.CanResource(p, "ASSET", envID, "execution.invoke") &&
			s.CanResource(p, "ASSET", envID, "asset.context.read") {
			return envID, nil
		}
	}
	for _, id := range configuredMetricAssetIDs(release) {
		if s.CanResource(p, "ASSET", id, "execution.invoke") &&
			s.CanResource(p, "ASSET", id, "asset.context.read") {
			return id, nil
		}
	}
	client, err := s.runtimeA4Client(p)
	if err != nil {
		return "", err
	}
	page, err := client.DiscoverCatalog(ctx, abc.DiscoverOptions{
		Query:       "物料缺口",
		Kind:        "B2_METRIC",
		PreferKinds: []string{"B2_METRIC"},
		Limit:       10,
	})
	if err != nil {
		return "", a4SelectorError(err)
	}
	var fallback string
	for _, item := range page.Items {
		id, _ := item["asset_id"].(string)
		if id == "" || !s.CanResource(p, "ASSET", id, "execution.invoke") ||
			!s.CanResource(p, "ASSET", id, "asset.context.read") {
			continue
		}
		if objectID, _ := item["object_id"].(string); objectID == knownShortageMetricObjectID {
			return id, nil
		}
		if kind, _ := item["kind"].(string); kind == "B2_METRIC" || item["asset_type"] == "METRIC" {
			if fallback == "" {
				fallback = id
			}
		}
	}
	return fallback, nil
}

type chatMetricProjection struct {
	Content     string
	ExecutionID string
	Envelope    json.RawMessage
}

func projectChatMetricResult(raw []byte, assetID string) (chatMetricProjection, error) {
	var response struct {
		ID     string          `json:"execution_id"`
		Status string          `json:"status"`
		Result json.RawMessage `json:"result"`
	}
	if err := json.Unmarshal(raw, &response); err != nil {
		return chatMetricProjection{}, err
	}
	if response.Status != "SUCCESS" || response.ID == "" || len(response.Result) == 0 {
		return chatMetricProjection{}, fmt.Errorf("metric result is not displayable")
	}
	summary, err := metricResultSummary(response.Result)
	if err != nil {
		return chatMetricProjection{}, err
	}
	envelope, err := json.Marshal(map[string]any{
		"status":          response.Status,
		"result":          json.RawMessage(response.Result),
		"step_executions": []map[string]string{{"execution_id": response.ID}},
		"target_asset_id": assetID,
	})
	if err != nil {
		return chatMetricProjection{}, err
	}
	content := summary + "\n\n数据时点以执行证据为准。结论来自 B2 指标资产 " + assetID + "（capability_type=BASIC_METRIC）；未纳入替代料和后续到货，不构成交期承诺。"
	return chatMetricProjection{Content: content, ExecutionID: response.ID, Envelope: envelope}, nil
}

func metricResultSummary(raw json.RawMessage) (string, error) {
	var result map[string]any
	if err := json.Unmarshal(raw, &result); err != nil {
		return "", err
	}
	if summary, ok := result["summary"].(string); ok && strings.TrimSpace(summary) != "" {
		return strings.TrimSpace(summary), nil
	}
	if gap, ok := numericField(result, "gap"); ok {
		if demand, okDemand := numericField(result, "demand"); okDemand {
			if available, okAvailable := numericField(result, "available"); okAvailable {
				return fmt.Sprintf("物料缺口 %s（需求 %s，可用 %s）。", gap, demand, available), nil
			}
		}
		return fmt.Sprintf("物料缺口 %s。", gap), nil
	}
	if detail, ok := result["detail"].(map[string]any); ok {
		if gap, ok := numericField(detail, "gap"); ok {
			parts := []string{"物料缺口 " + gap}
			if demand, ok := numericField(detail, "demand"); ok {
				parts = append(parts, "需求 "+demand)
			}
			if available, ok := numericField(detail, "available"); ok {
				parts = append(parts, "可用 "+available)
			}
			if value, ok := numericField(result, "value"); ok && value != gap {
				parts = append(parts, "指标值 "+value)
			}
			return strings.Join(parts, "，") + "。", nil
		}
	}
	if value, ok := numericField(result, "value"); ok {
		return fmt.Sprintf("指标结果 %s。", value), nil
	}
	return "", fmt.Errorf("metric result has no summary or gap value")
}

func numericField(values map[string]any, key string) (string, bool) {
	raw, ok := values[key]
	if !ok || raw == nil {
		return "", false
	}
	switch typed := raw.(type) {
	case string:
		if strings.TrimSpace(typed) == "" {
			return "", false
		}
		return strings.TrimSpace(typed), true
	case float64:
		return strconv.FormatFloat(typed, 'f', -1, 64), true
	case json.Number:
		return typed.String(), true
	case int:
		return strconv.Itoa(typed), true
	case int64:
		return strconv.FormatInt(typed, 10), true
	default:
		return fmt.Sprint(typed), true
	}
}

// executeValidationMetric runs A4/D-E BASIC_METRIC for validation-only chat.
// ok=false with err=nil means soft failure; caller may fall back to the demo service.
func (s *Server) executeValidationMetric(
	ctx context.Context,
	p governance.Principal,
	session app.Session,
	release app.Release,
	turn string,
	user app.Message,
	answer *app.Message,
	key, assetID, order string,
	quantity int,
	disableTitle bool,
) (bool, error) {
	client, err := s.runtimeA4Client(p)
	if err != nil {
		return false, err
	}
	context, err := client.GetContext(ctx, assetID, "EXECUTION_CONTEXT")
	if err != nil {
		return false, a4SelectorError(err)
	}
	items, _ := context["items"].([]map[string]any)
	if len(items) != 1 || items[0]["asset_id"] != assetID || items[0]["resolved_version"] == "" {
		return false, nil
	}
	ready, _ := items[0]["execution_readiness"].(string)
	if ready != "READY" && ready != "PROFESSIONAL_ONLY" {
		return false, nil
	}
	body := map[string]any{
		"capability_type": "BASIC_METRIC",
		"target":          map[string]string{"asset_id": assetID},
		"payload": map[string]any{
			"parameters": map[string]any{"order_id": order, "target_quantity": quantity},
		},
		"execution_options": map[string]int{"max_rows": 100},
		"principal_context": executionPrincipalContext(p),
		"correlation_context": map[string]string{
			"turn_id": turn, "application_release_id": release.ID,
			"assistant_message_id": answer.ID, "tool_call_id": key,
		},
	}
	raw, err := json.Marshal(body)
	if err != nil {
		return false, err
	}
	digest := fmt.Sprintf("sha256:%x", sha256.Sum256(raw))
	pending := &app.PendingToolTurn{
		TurnID: turn, ReleaseID: release.ID, AssistantMessageID: answer.ID,
		UserMessage: user, DisableTitle: disableTitle,
		Calls: []app.ToolCallReceipt{{
			ID: key, ToolName: "cognitive_execute", Operation: "DIRECT_EXECUTION",
			IdempotencyKey: key, RequestDigest: digest,
			ResourceType: "ASSET", ResourceID: assetID, State: "STARTED",
		}},
	}
	if err = s.applySessionMutation(ctx, func(st *app.State) error {
		v, ok := st.Sessions[session.ID]
		if !ok || v.ActiveTurnID != turn || v.OwnerID != p.UserID || v.TenantID != p.TenantID {
			return fail(409, "VERSION_INCOMPATIBLE", "轮次状态已变更")
		}
		if err := requireChatLease(v, session); err != nil {
			return err
		}
		v.PendingToolTurn = pending
		st.Sessions[v.ID] = v
		return nil
	}); err != nil {
		return false, err
	}
	result, err := s.Client.Do(ctx, p, "POST", "/internal/v1/executions", body, key)
	if err != nil {
		_ = s.clearPendingToolTurn(ctx, session.ID, turn, pending)
		if softMetricFailure(err) {
			return false, nil
		}
		return false, err
	}
	projection, err := projectChatMetricResult(result, assetID)
	if err != nil {
		_ = s.clearPendingToolTurn(ctx, session.ID, turn, pending)
		return false, nil
	}
	answer.Content = projection.Content
	answer.Result = projection.Envelope
	answer.ExecutionID = projection.ExecutionID
	answer.ExecutionIDs = []string{projection.ExecutionID}
	return true, nil
}

func executionPrincipalContext(p governance.Principal) map[string]any {
	return map[string]any{
		"tenant_id":              p.TenantID,
		"actor_user_id":          p.UserID,
		"application_id":         p.ApplicationID,
		"application_release_id": p.ReleaseID,
		"turn_id":                p.TurnID,
		"purpose":                p.Purpose,
	}
}

func (s *Server) clearPendingToolTurn(ctx context.Context, sessionID, turn string, expected *app.PendingToolTurn) error {
	return s.applySessionMutation(ctx, func(st *app.State) error {
		v, ok := st.Sessions[sessionID]
		if !ok || v.ActiveTurnID != turn {
			return nil
		}
		if expected != nil && v.PendingToolTurn != nil && v.PendingToolTurn.TurnID == expected.TurnID {
			v.PendingToolTurn = nil
			st.Sessions[v.ID] = v
		}
		return nil
	})
}

func softMetricFailure(err error) bool {
	remote, ok := err.(*cognitive.RemoteError)
	if !ok {
		return false
	}
	switch remote.Status {
	case 404, 409, 503:
		return true
	default:
		return false
	}
}
