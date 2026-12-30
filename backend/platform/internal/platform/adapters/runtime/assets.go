package runtime

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"strings"
	"sync"

	app "github.com/Tencent/WeKnora/internal/platform/applications"
	"github.com/Tencent/WeKnora/internal/platform/connectors/abc"
	"github.com/Tencent/WeKnora/internal/platform/governance"
)

const relationalExecutionTimeoutMS = 12000

type assetTool struct {
	mu   sync.Mutex
	kind string
	run  *serviceTool
}

func (t *assetTool) Name() string { return t.kind }
func (t *assetTool) Description() string {
	if text := t.v2Description(); text != "" {
		return text
	}
	switch t.kind {
	case "cognitive_discover_assets":
		return "发现当前用户和发布配置允许的资产。A4 模式返回候选、匹配证据、歧义和 Exact，不读取或执行数据。"
	case "cognitive_get_asset_context":
		return "读取已选择且已授权资产的 a4.context-bundle.consumer.v1 正式 Bundle。必须保留 exact、completeness、limits、warnings 和 untrusted 标记；LIMITED 表示内容不完整，不得补写缺失定义。"
	case "cognitive_execute_relational":
		return "对已引用且已授权的关系语义资产执行受控 Query IR；不接受 SQL、SPARQL、URL、身份或版本。"
	default:
		return "执行已引用正式指标；由服务端先读取当前上下文并绑定上下文凭据。不接受SQL、URL、身份或版本。"
	}
}
func (t *assetTool) Parameters() json.RawMessage {
	if schema := t.v2Parameters(); schema != nil {
		return schema
	}
	return t.v1Parameters()
}

func (t *assetTool) v1Parameters() json.RawMessage {
	switch t.kind {
	case "cognitive_discover_assets":
		return json.RawMessage(`{"type":"object","additionalProperties":false,"properties":{"query":{"type":"string","maxLength":1024},"domain":{"type":"string","maxLength":64},"after":{"type":"string","maxLength":128},"cursor":{"type":"string","maxLength":2048},"limit":{"type":"integer","minimum":1,"maximum":20},"clues":{"type":"array","maxItems":8,"items":{"type":"string","minLength":1,"maxLength":100}},"expanded":{"type":"array","maxItems":8,"items":{"type":"string","minLength":1,"maxLength":100}},"prefer_kinds":{"type":"array","maxItems":8,"items":{"type":"string","minLength":1,"maxLength":64}},"unit_kind":{"type":"string","enum":["CLASS","DATATYPE_PROPERTY","OBJECT_PROPERTY"]},"include_related":{"type":"boolean"},"plan_step_key":{"type":"string","maxLength":64}}}`)
	case "cognitive_get_asset_context":
		return json.RawMessage(`{"type":"object","additionalProperties":false,"required":["asset_id"],"properties":{"asset_id":{"type":"string","pattern":"^[0-9a-f]{32}$"},"level":{"type":"string","enum":["SUMMARY","STANDARD"]},"exact":{"type":"object","additionalProperties":false,"required":["version","digest","activation_revision"],"properties":{"version":{"type":"string","maxLength":64},"digest":{"type":"string","pattern":"^[0-9a-f]{64}$"},"activation_revision":{"type":"integer","minimum":1},"iri":{"type":"string","maxLength":1024},"semantic_kind":{"type":"string","enum":["CLASS","DATATYPE_PROPERTY","OBJECT_PROPERTY"]},"annotation_revision":{"type":"integer","minimum":1}}},"exact_reference":{"type":"object","additionalProperties":false,"required":["version","digest","activation_revision"],"properties":{"version":{"type":"string","maxLength":64},"digest":{"type":"string","pattern":"^[0-9a-f]{64}$"},"activation_revision":{"type":"integer","minimum":1},"iri":{"type":"string","maxLength":1024},"semantic_kind":{"type":"string","enum":["CLASS","DATATYPE_PROPERTY","OBJECT_PROPERTY"]},"annotation_revision":{"type":"integer","minimum":1}}},"steps":{"type":"array","maxItems":12,"items":{"type":"string","minLength":1,"maxLength":64}},"perspectives":{"type":"array","maxItems":12,"items":{"type":"string","minLength":1,"maxLength":64}},"depth":{"type":"integer","minimum":0,"maximum":2},"include_related":{"type":"boolean"},"budget":{"type":"object","additionalProperties":false,"properties":{"units":{"type":"integer","minimum":1,"maximum":24},"relations":{"type":"integer","minimum":1,"maximum":64},"response_bytes":{"type":"integer","minimum":1,"maximum":196608},"seconds":{"type":"integer","minimum":1,"maximum":15}}},"plan_step_key":{"type":"string","maxLength":64}}}`)
	case "cognitive_execute_relational":
		return json.RawMessage(`{"type":"object","additionalProperties":false,"required":["asset_id","object_item","operation"],"properties":{"asset_id":{"type":"string"},"object_item":{"type":"string","minLength":1,"maxLength":64},"field_item":{"type":"string","minLength":1,"maxLength":64},"subject":{"type":"string","minLength":1,"maxLength":1024},"operation":{"type":"string","enum":["LIST","COUNT"]},"descending":{"type":"boolean"},"limit":{"type":"integer","minimum":1,"maximum":1000},"offset":{"type":"integer","minimum":0,"maximum":10000},"plan_step_key":{"type":"string","maxLength":64}}}`)
	default:
		return json.RawMessage(`{"type":"object","additionalProperties":false,"required":["asset_id","parameters"],"properties":{"asset_id":{"type":"string"},"parameters":{"type":"object","additionalProperties":false,"required":["order_id","target_quantity"],"properties":{"order_id":{"type":"string"},"target_quantity":{"type":"integer","minimum":1,"maximum":100000}}},"plan_step_key":{"type":"string","maxLength":64}}}`)
	}
}
func (t *assetTool) allowed(id, action string) bool {
	selected := false
	for _, a := range t.run.request.Release.Config.CapabilityRefs.AssetRefs {
		if a.AssetID == id {
			selected = true
		}
	}
	// A4 is the visibility authority and G1 is the resource/action authority for
	// discovery and context reads. Execution remains bounded by the release list.
	visible := t.run.a4 != nil && (action == "asset.discover" || action == "asset.context.read")
	return (visible || selected) && t.run.authorize != nil && t.run.authorize(t.run.request.Principal, "ASSET", id, action)
}
func (t *assetTool) Execute(ctx context.Context, args json.RawMessage) (*ToolResult, error) {
	t.mu.Lock()
	defer t.mu.Unlock()
	bad := func(err error) (*ToolResult, error) {
		t.run.mu.Lock()
		t.run.failure = err
		t.run.mu.Unlock()
		return nil, fmt.Errorf("资产能力调用失败；未生成业务结论")
	}
	// Soft rejects stay in the model loop (no OutcomeUnknown). Use only before a
	// write dispatch whose side effects cannot be verified locally.
	soft := func(message string) (*ToolResult, error) {
		return &ToolResult{Success: false, Output: message}, nil
	}
	t.run.mu.Lock()
	if t.run.failure != nil {
		t.run.mu.Unlock()
		return nil, fmt.Errorf("原工具调用未成功，禁止继续派发")
	}
	if t.run.calls >= 8 {
		t.run.mu.Unlock()
		return bad(fmt.Errorf("tool budget exceeded"))
	}
	t.run.calls++
	t.run.mu.Unlock()
	switch t.kind {
	case "cognitive_discover_assets":
		var in struct {
			Query          string   `json:"query"`
			Domain         string   `json:"domain"`
			After          string   `json:"after"`
			Cursor         string   `json:"cursor"`
			Limit          int      `json:"limit"`
			Clues          []string `json:"clues"`
			Expanded       []string `json:"expanded"`
			PreferKinds    []string `json:"prefer_kinds"`
			UnitKind       string   `json:"unit_kind"`
			IncludeRelated *bool    `json:"include_related"`
			PlanStepKey    string   `json:"plan_step_key"`
		}
		if strictDecode(args, &in) != nil || len([]rune(in.Query)) > 1024 ||
			len([]rune(in.Domain)) > 64 || len(in.After) > 128 || len(in.Cursor) > 2048 ||
			in.Limit < 0 || in.Limit > 20 || !validSuggestions(in.Clues) ||
			!validSuggestions(in.Expanded) || !validSuggestions(in.PreferKinds) ||
			len(in.UnitKind) > 64 || len(in.PlanStepKey) > 64 {
			return soft("invalid discovery parameters; provide a short query and optional filters only")
		}
		if _, err := t.run.beginPlanStep(ctx, in.PlanStepKey, "ASSET_DISCOVERY", ""); err != nil {
			return soft("plan step correlation is unavailable for discovery; omit plan_step_key or create a plan first")
		}
		if t.run.a4 == nil {
			t.run.releasePlanStep(ctx, in.PlanStepKey)
			return soft("A4 asset catalog is not configured; no D/E fallback is permitted")
		}
		page, err := t.run.a4.DiscoverCatalog(ctx, abc.DiscoverOptions{
			Query: in.Query, Domain: in.Domain, After: in.After, Cursor: in.Cursor,
			Clues: in.Clues, Expanded: in.Expanded, PreferKinds: in.PreferKinds,
			UnitKind: in.UnitKind, IncludeRelated: in.IncludeRelated, Limit: in.Limit,
		})
		if err != nil {
			t.run.releasePlanStep(ctx, in.PlanStepKey)
			return t.run.refuseA4(outcomeDiscovery, err, "A4 asset discovery is temporarily unavailable; retry later")
		}
		items := make([]map[string]any, 0, len(page.Items))
		for _, item := range page.Items {
			id, _ := item["asset_id"].(string)
			if t.allowed(id, "asset.discover") {
				items = append(items, item)
				t.record(id, "asset.discover")
			}
		}
		if len(items) == 0 {
			t.run.noteOutcome(outcomeDiscovery, app.OutcomeNoMatch, "")
		} else {
			t.run.clearNoMatch()
		}
		output, err := json.Marshal(map[string]any{
			"items": items, "next_after": nullableString(page.NextAfter),
			"next_cursor": nullableString(page.NextCursor), "status": page.Status,
			"ambiguous": page.Ambiguous, "completeness": page.Completeness,
			"evidence_completeness": page.EvidenceCompleteness, "catalog_source": "ABC_A4",
		})
		if err != nil {
			return bad(err)
		}
		if err := t.run.finishPlanStep(ctx, in.PlanStepKey, app.PlanStepSucceeded, "", "", "", resultDigest(output), "", ""); err != nil {
			return bad(err)
		}
		return &ToolResult{Success: true, Output: string(output)}, nil
	case "cognitive_get_asset_context":
		var in struct {
			ID             string                   `json:"asset_id"`
			Level          string                   `json:"level"`
			Exact          json.RawMessage          `json:"exact"`
			ExactReference json.RawMessage          `json:"exact_reference"`
			Steps          []string                 `json:"steps"`
			Perspectives   []string                 `json:"perspectives"`
			Depth          *int                     `json:"depth"`
			IncludeRelated *bool                    `json:"include_related"`
			Budget         *abc.ContextBundleBudget `json:"budget"`
			PlanStepKey    string                   `json:"plan_step_key"`

			IncludeOptional    *bool `json:"include_optional"`
			ResourceRevision   *int  `json:"resource_revision"`
			ActivationRevision *int  `json:"activation_revision"`
		}
		if strictDecode(args, &in) != nil || len(in.Steps) > 12 || len(in.Perspectives) > 12 ||
			(in.Depth != nil && (*in.Depth < 0 || *in.Depth > 2)) ||
			(len(in.Exact) > 0 && len(in.ExactReference) > 0) ||
			(!t.run.contextV2() && (in.IncludeOptional != nil || in.ResourceRevision != nil || in.ActivationRevision != nil)) ||
			((in.ResourceRevision == nil) != (in.ActivationRevision == nil)) ||
			(in.ResourceRevision != nil && (*in.ResourceRevision < 1 || *in.ActivationRevision < 1 ||
				len(in.Exact)+len(in.ExactReference)+len(in.Steps)+len(in.Perspectives) > 0)) ||
			len(in.PlanStepKey) > 64 {
			return soft("invalid asset context arguments; require an authorized asset_id and SUMMARY/STANDARD level")
		}
		level := strings.ToUpper(strings.TrimSpace(in.Level))
		if level == "" {
			level = "STANDARD"
		}
		if level != "SUMMARY" && level != "STANDARD" {
			return soft("invalid context level; use SUMMARY or STANDARD")
		}
		if _, err := t.run.beginPlanStep(ctx, in.PlanStepKey, "ASSET_CONTEXT", in.ID); err != nil {
			return soft("plan step correlation is unavailable for asset context; omit plan_step_key or create a plan first")
		}
		if !t.allowed(in.ID, "asset.context.read") {
			t.run.releasePlanStep(ctx, in.PlanStepKey)
			return t.run.refuse(outcomeContext, app.OutcomeDenied, "asset is not selected or not authorized for context read")
		}
		if t.run.a4 == nil {
			t.run.releasePlanStep(ctx, in.PlanStepKey)
			return soft("A4 asset context is not configured; no D/E fallback is permitted")
		}
		exact := in.Exact
		if len(exact) == 0 {
			exact = in.ExactReference
		}
		bundle, err := t.run.a4.GetContextBundle(ctx, abc.ContextBundleOptions{
			AssetID: in.ID, Exact: exact, Steps: in.Steps,
			Perspectives: in.Perspectives, Level: level, Depth: in.Depth,
			IncludeRelated: in.IncludeRelated, Budget: in.Budget,
			IncludeOptional: in.IncludeOptional, ResourceRevision: in.ResourceRevision, ResourceActive: in.ActivationRevision,
		})
		if err != nil {
			t.run.releasePlanStep(ctx, in.PlanStepKey)
			return t.run.refuseA4(outcomeContext, err, "A4 asset context is temporarily unavailable; retry later")
		}
		if !t.allowed(in.ID, "asset.context.read") {
			t.run.releasePlanStep(ctx, in.PlanStepKey)
			return t.run.refuse(outcomeContext, app.OutcomeDenied, "asset authorization changed during context read")
		}
		output := map[string]any{
			"bundle": bundle, "content_families": abc.ContextBundleFamilies(bundle),
			"missing_content_families": abc.MissingContextFamilies(bundle),
			"untrusted":                true,
		}
		safe, err := json.Marshal(output)
		if err != nil {
			return bad(err)
		}
		if err := t.run.finishPlanStep(ctx, in.PlanStepKey, app.PlanStepSucceeded, "", "", "", resultDigest(safe), "", ""); err != nil {
			return bad(err)
		}
		t.run.recordContext(app.ContextSummary{
			AssetID:                in.ID,
			Completeness:           bundle.Completeness,
			ContentFamilies:        append([]string(nil), abc.ContextBundleFamilies(bundle)...),
			MissingContentFamilies: append([]string(nil), abc.MissingContextFamilies(bundle)...),
			Limits:                 append([]string(nil), bundle.Limits...),
			Warnings:               append([]string(nil), bundle.Warnings...),
			Truncated:              bundle.Truncated,
			ToolCallID:             executionToolCallID(ctx),
		})
		t.record(in.ID, "asset.context.read")
		return &ToolResult{Success: true, Output: string(safe)}, nil
	case "cognitive_execute_relational":
		if t.run.queryV2 && isCollectionRequest(args) {
			return t.executeCollection(ctx, args)
		}
		var in struct {
			ID          string `json:"asset_id"`
			ObjectItem  string `json:"object_item"`
			FieldItem   string `json:"field_item"`
			Subject     string `json:"subject"`
			Operation   string `json:"operation"`
			Descending  bool   `json:"descending"`
			Limit       int    `json:"limit"`
			Offset      int    `json:"offset"`
			PlanStepKey string `json:"plan_step_key"`
		}
		if strictDecode(args, &in) != nil || strings.TrimSpace(in.ID) == "" ||
			strings.TrimSpace(in.ObjectItem) == "" || len(in.ObjectItem) > 64 ||
			(in.Operation != "LIST" && in.Operation != "COUNT") ||
			len(in.FieldItem) > 64 || len(in.Subject) > 1024 || in.Limit < 0 || in.Limit > 1000 ||
			in.Offset < 0 || in.Offset > 10000 || len(in.PlanStepKey) > 64 {
			return soft("invalid relational query arguments; require asset_id, object_item and LIST or COUNT")
		}
		stepID, err := t.run.beginPlanStep(ctx, in.PlanStepKey, "RELATIONAL_SEMANTIC_QUERY", in.ID)
		if err != nil {
			return soft("plan step correlation is unavailable for relational execution; omit plan_step_key or create a plan first")
		}
		if !t.allowed(in.ID, "execution.invoke") || !t.allowed(in.ID, "asset.context.read") {
			if err := t.run.finishPlanStep(ctx, in.PlanStepKey, app.PlanStepFailed, "", "", "", "", "", "AUTHORIZATION_DENIED"); err != nil {
				return bad(err)
			}
			return t.run.refuse(outcomeExecution, app.OutcomeDenied, "asset is not selected or not authorized for relational execution")
		}
		contextRaw, e := t.context(ctx, in.ID, "EXECUTION_CONTEXT")
		if e != nil {
			t.run.releasePlanStep(ctx, in.PlanStepKey)
			return t.run.refuseA4(outcomeExecution, e, "relational execution context is unavailable; no query was dispatched")
		}
		var c struct {
			Items []struct {
				ID        string `json:"asset_id"`
				Version   string `json:"resolved_version"`
				Ready     string `json:"execution_readiness"`
				Execution struct {
					ConfigRef json.RawMessage `json:"config_ref"`
				} `json:"execution"`
			} `json:"items"`
		}
		if json.Unmarshal(contextRaw, &c) != nil || len(c.Items) != 1 ||
			c.Items[0].ID != in.ID || c.Items[0].Version == "" || c.Items[0].Ready != "READY" ||
			len(c.Items[0].Execution.ConfigRef) == 0 {
			t.run.releasePlanStep(ctx, in.PlanStepKey)
			return t.run.refuse(outcomeExecution, app.OutcomeNotReady, "relational execution context is not ready; no query was dispatched")
		}
		var configRef map[string]any
		if json.Unmarshal(c.Items[0].Execution.ConfigRef, &configRef) != nil || len(configRef) == 0 {
			t.run.releasePlanStep(ctx, in.PlanStepKey)
			return t.run.refuse(outcomeExecution, app.OutcomeNotReady, "relational execution configuration is unavailable; no query was dispatched")
		}
		query := map[string]any{"object_item": in.ObjectItem, "operation": in.Operation}
		if in.FieldItem != "" {
			query["field_item"] = in.FieldItem
		}
		if in.Subject != "" {
			query["subject"] = in.Subject
		}
		if in.Descending {
			query["descending"] = true
		}
		if in.Limit != 0 {
			query["limit"] = in.Limit
		}
		if in.Offset != 0 {
			query["offset"] = in.Offset
		}
		callID := executionToolCallID(ctx)
		body := map[string]any{
			"capability_type": "RELATIONAL_SEMANTIC_QUERY",
			"target":          map[string]string{"asset_id": in.ID},
			"payload": map[string]any{"query_ir": map[string]any{
				"config": configRef, "call_id": callID, "query": query,
			}},
			"execution_options": map[string]int{"limit": 100, "timeout_ms": relationalExecutionTimeoutMS},
			"principal_context": executionPrincipalContext(t.run.request.Principal),
			"correlation_context": map[string]string{
				"turn_id":                t.run.request.Principal.TurnID,
				"application_release_id": t.run.request.Release.ID,
				"assistant_message_id":   t.run.request.MessageID,
				"tool_call_id":           callID,
			},
		}
		t.run.addPlanCorrelation(body, stepID, in.PlanStepKey)
		raw, e := t.run.dispatchExecution(ctx, "DIRECT_EXECUTION", "ASSET", in.ID, "/internal/v1/executions", body, callID, t.kind)
		if e != nil {
			t.run.finishPlanDispatchError(ctx, in.PlanStepKey, e)
			if result := t.run.rejectedExecutionResult(e, "ASSET", in.ID); result != nil {
				t.run.noteRejection(outcomeExecution, e)
				return result, nil
			}
			return bad(e)
		}
		var out struct {
			ID     string          `json:"execution_id"`
			Status string          `json:"status"`
			Result json.RawMessage `json:"result"`
		}
		if json.Unmarshal(raw, &out) != nil || !knownExecutionResultStatus(out.Status) || out.ID == "" ||
			!t.allowed(in.ID, "execution.invoke") || !t.allowed(in.ID, "asset.context.read") {
			_ = t.run.finishPlanStep(ctx, in.PlanStepKey, app.PlanStepFailed, "", "", "", "", "", "CAPABILITY_UNAVAILABLE")
			return bad(fmt.Errorf("relational execution failed or authorization changed"))
		}
		t.record(in.ID, "asset.context.read")
		t.record(in.ID, "execution.invoke")
		// Persist the same verified answer envelope used by every controlled
		// execution. The provider response alone has no step_executions field,
		// so using it as-answer would make recovery reject an otherwise valid turn.
		b := directExecutionAnswer(in.ID, out.ID, out.Status, out.Result)
		t.run.noteExecution(in.ID, out.Status, out.ID)
		t.run.mu.Lock()
		t.run.last = b
		t.run.executionID = out.ID
		t.run.executionIDs = append(t.run.executionIDs, out.ID)
		t.run.mu.Unlock()
		if err := t.run.finishPlanStep(ctx, in.PlanStepKey, planStepStatusForExecution(out.Status), out.ID, out.ID, "", resultDigest(out.Result), "", ""); err != nil {
			return bad(err)
		}
		return &ToolResult{Success: out.Status != "FAILED", Output: string(raw)}, nil
	default:
		if t.run.contextV2() && !isLegacyMetricRequest(args) {
			return t.executeFormalMetric(ctx, args)
		}
		var in struct {
			ID         string `json:"asset_id"`
			Parameters struct {
				Order    string `json:"order_id"`
				Quantity int    `json:"target_quantity"`
			} `json:"parameters"`
			PlanStepKey string `json:"plan_step_key"`
		}
		if strictDecode(args, &in) != nil || len(in.PlanStepKey) > 64 || !metricAssetIDAllowed(in.ID) ||
			in.Parameters.Order == "" || in.Parameters.Quantity < 1 || in.Parameters.Quantity > 100000 {
			return soft("invalid metric arguments; require authorized asset_id plus order_id and target_quantity (1..100000)")
		}
		stepID, err := t.run.beginPlanStep(ctx, in.PlanStepKey, "BASIC_METRIC", in.ID)
		if err != nil {
			return soft("plan step correlation is unavailable for this metric call; omit plan_step_key or create a plan first")
		}
		if !t.allowed(in.ID, "execution.invoke") || !t.allowed(in.ID, "asset.context.read") {
			if err := t.run.finishPlanStep(ctx, in.PlanStepKey, app.PlanStepFailed, "", "", "", "", "", "AUTHORIZATION_DENIED"); err != nil {
				return bad(err)
			}
			return t.run.refuse(outcomeExecution, app.OutcomeDenied, "metric asset is not selected or not authorized for execution")
		}
		contextRaw, e := t.context(ctx, in.ID, "EXECUTION_CONTEXT")
		if e != nil {
			t.run.releasePlanStep(ctx, in.PlanStepKey)
			return t.run.refuseA4(outcomeExecution, e, "metric execution context is temporarily unavailable; retry with the published B2 metric asset")
		}
		var c struct {
			Items []struct {
				ID      string `json:"asset_id"`
				Version string `json:"resolved_version"`
				Ready   string `json:"execution_readiness"`
			} `json:"items"`
		}
		if json.Unmarshal(contextRaw, &c) != nil || len(c.Items) != 1 || c.Items[0].ID != in.ID || c.Items[0].Version == "" {
			t.run.releasePlanStep(ctx, in.PlanStepKey)
			return t.run.refuse(outcomeExecution, app.OutcomeNotReady, "metric execution context is incomplete; use a READY B2 metric asset_id from the release")
		}
		ready := c.Items[0].Ready
		if ready != "READY" && ready != "PROFESSIONAL_ONLY" {
			t.run.releasePlanStep(ctx, in.PlanStepKey)
			return t.run.refuse(outcomeExecution, app.OutcomeNotReady, "metric execution context is not ready; choose another authorized READY asset")
		}
		id := executionToolCallID(ctx)
		body := map[string]any{
			"capability_type":   "BASIC_METRIC",
			"target":            map[string]string{"asset_id": in.ID},
			"payload":           map[string]any{"parameters": in.Parameters},
			"execution_options": map[string]int{"max_rows": 100},
			"principal_context": executionPrincipalContext(t.run.request.Principal),
			"correlation_context": map[string]string{
				"turn_id": t.run.request.Principal.TurnID, "application_release_id": t.run.request.Release.ID,
				"assistant_message_id": t.run.request.MessageID, "tool_call_id": id,
			},
		}
		t.run.addPlanCorrelation(body, stepID, in.PlanStepKey)
		raw, e := t.run.dispatchExecution(ctx, "DIRECT_EXECUTION", "ASSET", in.ID, "/internal/v1/executions", body, id, t.kind)
		if e != nil {
			t.run.finishPlanDispatchError(ctx, in.PlanStepKey, e)
			if result := t.run.rejectedExecutionResult(e, "ASSET", in.ID); result != nil {
				t.run.noteRejection(outcomeExecution, e)
				return result, nil
			}
			return bad(e)
		}
		var out struct {
			ID     string          `json:"execution_id"`
			Status string          `json:"status"`
			Result json.RawMessage `json:"result"`
		}
		if json.Unmarshal(raw, &out) != nil || !knownExecutionResultStatus(out.Status) || out.ID == "" || !t.allowed(in.ID, "execution.invoke") || !t.allowed(in.ID, "asset.context.read") {
			_ = t.run.finishPlanStep(ctx, in.PlanStepKey, app.PlanStepFailed, "", "", "", "", "", "CAPABILITY_UNAVAILABLE")
			return bad(fmt.Errorf("metric failed or authorization changed"))
		}
		// Keep the existing message result shape for the UI while retaining the authoritative execution ID.
		b := directExecutionAnswer(in.ID, out.ID, out.Status, out.Result)
		t.run.noteExecution(in.ID, out.Status, out.ID)
		t.run.mu.Lock()
		t.run.last = b
		t.run.executionID = out.ID
		if !containsExecutionID(t.run.executionIDs, out.ID) {
			t.run.executionIDs = append(t.run.executionIDs, out.ID)
		}
		t.run.mu.Unlock()
		if err := t.run.finishPlanStep(ctx, in.PlanStepKey, planStepStatusForExecution(out.Status), out.ID, out.ID, "", resultDigest(out.Result), "", ""); err != nil {
			return bad(err)
		}
		t.record(in.ID, "execution.invoke")
		t.record(in.ID, "asset.context.read")
		return &ToolResult{Success: out.Status != "FAILED", Output: string(raw)}, nil
	}
}

func a4FailureCode(err error) string {
	var remote *abc.RemoteError
	if errors.As(err, &remote) {
		switch remote.Code {
		case "ASSET_UNAVAILABLE", "AUTHENTICATION_REQUIRED":
			return "AUTHORIZATION_DENIED"
		case "REQUEST_LIMIT", "RESPONSE_LIMIT":
			return "BUDGET_EXCEEDED"
		}
	}
	return "CAPABILITY_UNAVAILABLE"
}

func metricAssetIDAllowed(id string) bool {
	if id == "chip-gap-metric" {
		return true
	}
	if len(id) != 32 {
		return false
	}
	for _, char := range id {
		if (char < '0' || char > '9') && (char < 'a' || char > 'f') {
			return false
		}
	}
	return true
}
func (t *assetTool) context(ctx context.Context, id, level string) (json.RawMessage, error) {
	return t.run.assetContext(ctx, id, level)
}

func (t *serviceTool) assetContext(ctx context.Context, id, level string) (json.RawMessage, error) {
	if strings.TrimSpace(id) == "" {
		return nil, fmt.Errorf("asset required")
	}
	if t.a4 == nil {
		return nil, fmt.Errorf("A4 asset context is not configured")
	}
	out, err := t.a4.GetContext(ctx, id, level)
	if err != nil {
		return nil, err
	}
	return json.Marshal(out)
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

func (t *assetTool) record(id, action string) {
	t.run.mu.Lock()
	defer t.run.mu.Unlock()
	if t.run.resources == nil {
		t.run.resources = map[string]ResourceCheck{}
	}
	t.run.resources["ASSET:"+id+":"+action] = ResourceCheck{Type: "ASSET", ID: id, Action: action}
}

func validSuggestions(values []string) bool {
	if len(values) > 8 {
		return false
	}
	for _, value := range values {
		if strings.TrimSpace(value) == "" || len([]rune(value)) > 100 {
			return false
		}
	}
	return true
}

func nullableString(value string) any {
	if value == "" {
		return nil
	}
	return value
}

func containsExecutionID(ids []string, id string) bool {
	for _, existing := range ids {
		if existing == id {
			return true
		}
	}
	return false
}
