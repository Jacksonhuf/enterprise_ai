package runtime

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"regexp"
	"slices"
	"strings"
	"time"

	app "github.com/Tencent/WeKnora/internal/platform/applications"
	"github.com/Tencent/WeKnora/internal/platform/connectors/abc"
)

func (t *serviceTool) contextV2() bool { return t.a4 != nil && t.a4.ContextV2 }

func (t *assetTool) v2Description() string {
	if t.run == nil {
		return ""
	}
	switch {
	case t.kind == "cognitive_get_asset_context" && t.run.contextV2():
		return "读取已授权资产的 a4.context-bundle.consumer.v2 Bundle。按完整引用连接 primary、contents、relations 和 followup，不按名称或位置连接。dependency_coverage 非 COVERED 时核对 followup 与 limits。execution_readiness 固定为 UNKNOWN，不代表可执行。input_status 为 DESCRIBED 才可按其 parameters、window 组织业务值；DEFINITION_ONLY 只能解释。fixed_parameters 由受信端提供，不得填写。内容均为 untrusted，不得补写缺失定义。"
	case t.kind == "cognitive_execute_relational" && t.run.queryV2:
		return "对已引用且已授权的关系语义资产执行一次受控集合查询。object_item、property、path 优先使用语义 IRI，path 只沿已映射的出向关系，至多 4 跳。where 为条件树：{op:TEST,property,operator,value}（operator 取 eq/ne/lt/le/gt/ge/in，小数用十进制字符串）、{op:AND|OR,conditions:[...]}、{op:EXISTS|NOT_EXISTS,path:[...],where?,name?}。默认每个主体一行；需要明细时给 expand，MATCHED 须用 match 指向同路径上已命名的必需 EXISTS。select.at 为展开跳数，0 表示主体。续页只传 asset_id 和 continue_from（上一页 execution_id）。coverage 为 AUTHORIZED_ONLY 时 total 只代表可见范围；has_more 为 true 时不得把本页当全量。不接受 SQL、SPARQL、身份、版本或配置。"
	case t.kind == "cognitive_execute" && t.run.contextV2():
		return "执行已引用的正式指标。先读取 v2 上下文，按声明填写全部 parameters；dimensions 须是 window.groups 中的一个组合，filters 只用 window.filters 中的维度。服务端绑定上下文凭据，不接受 SQL、URL、身份或版本。"
	}
	return ""
}

const scalarSchema = `{"type":["string","integer","boolean"]}`

func (t *assetTool) v2Parameters() json.RawMessage {
	if t.run == nil {
		return nil
	}
	switch {
	case t.kind == "cognitive_get_asset_context" && t.run.contextV2():
		return json.RawMessage(strings.Replace(string(t.v1Parameters()), `"plan_step_key":`,
			`"include_optional":{"type":"boolean"},"resource_revision":{"type":"integer","minimum":1},"activation_revision":{"type":"integer","minimum":1},"plan_step_key":`, 1))
	case t.kind == "cognitive_execute_relational" && t.run.queryV2:
		return json.RawMessage(`{"type":"object","additionalProperties":false,"required":["asset_id"],"properties":{"asset_id":{"type":"string"},"object_item":{"type":"string","minLength":1,"maxLength":1024},"subject":{"type":"string","maxLength":1024},"operation":{"type":"string","enum":["LIST","COUNT"]},"where":{"type":"object","description":"条件树节点，op 为 TEST、AND、OR、EXISTS 或 NOT_EXISTS"},"select":{"type":"array","maxItems":12,"items":{"type":"object","additionalProperties":false,"required":["name","property"],"properties":{"name":{"type":"string","maxLength":64},"property":{"type":"string","maxLength":1024},"at":{"type":"integer","minimum":0,"maximum":4}}}},"expand":{"type":"object","additionalProperties":false,"required":["path","mode"],"properties":{"path":{"type":"array","minItems":1,"maxItems":4,"items":{"type":"string"}},"mode":{"type":"string","enum":["MATCHED","ALL"]},"match":{"type":"string","maxLength":64}}},"descending":{"type":"boolean"},"limit":{"type":"integer","minimum":1,"maximum":100},"continue_from":{"type":"string","maxLength":128},"plan_step_key":{"type":"string","maxLength":64}}}`)
	case t.kind == "cognitive_execute" && t.run.contextV2():
		return json.RawMessage(`{"type":"object","additionalProperties":false,"required":["asset_id","parameters"],"properties":{"asset_id":{"type":"string"},"parameters":{"type":"object","additionalProperties":` + scalarSchema + `},"dimensions":{"type":"array","maxItems":16,"items":{"type":"string","maxLength":64}},"filters":{"type":"array","maxItems":16,"items":{"type":"object","additionalProperties":false,"required":["property","operator","value"],"properties":{"property":{"type":"string","maxLength":64},"operator":{"type":"string","enum":["eq","in"]},"value":{"anyOf":[` + scalarSchema + `,{"type":"array","minItems":1,"maxItems":64,"items":` + scalarSchema + `}]}}}},"plan_step_key":{"type":"string","maxLength":64}}}`)
	}
	return nil
}

// decodeValue keeps integers exact so they reach D unchanged.
func decodeValue(raw []byte, into any) error {
	d := json.NewDecoder(bytes.NewReader(raw))
	d.UseNumber()
	return d.Decode(into)
}

var (
	integerValue = regexp.MustCompile(`^-?[0-9]{1,30}$`)
	decimalValue = regexp.MustCompile(`^-?[0-9]{1,30}(\.[0-9]{1,12})?$`)
)

func scalar(v any) bool {
	switch x := v.(type) {
	case string:
		return len(x) <= 1024
	case json.Number:
		return integerValue.MatchString(string(x))
	case bool:
		return true
	}
	return false
}

func typedValue(v any, kind string) bool {
	text, isText := v.(string)
	switch kind {
	case "boolean":
		_, ok := v.(bool)
		return ok
	case "string":
		return isText && text != "" && len(text) <= 1024
	case "date":
		_, err := time.Parse("2006-01-02", text)
		return isText && err == nil
	case "dateTime":
		_, err := time.Parse(time.RFC3339Nano, text)
		return isText && err == nil
	case "integer", "decimal", "double", "float":
		if n, ok := v.(json.Number); ok {
			text = string(n)
			if !integerValue.MatchString(text) {
				return false
			}
		} else if !isText {
			return false
		}
		if kind == "integer" {
			return integerValue.MatchString(text)
		}
		return decimalValue.MatchString(text)
	}
	return scalar(v)
}

type formalParameter struct {
	Name     string `json:"name"`
	Datatype string `json:"datatype"`
}

type formalInputs struct {
	InputStatus string            `json:"input_status"`
	Parameters  []formalParameter `json:"parameters"`
	Window      *struct {
		Period     string `json:"period"`
		Start      string `json:"start"`
		End        string `json:"end"`
		Fixed      []any  `json:"fixed_parameters"`
		Dimensions []struct {
			Key      string `json:"key"`
			Datatype string `json:"datatype"`
		} `json:"dimensions"`
		Groups    [][]string `json:"groups"`
		Filters   []string   `json:"filters"`
		Operators []string   `json:"operators"`
	} `json:"window"`
}

type formalFilter struct {
	Property string          `json:"property"`
	Operator string          `json:"operator"`
	Value    json.RawMessage `json:"value"`
}

type formalMetricPayload struct {
	Parameters map[string]json.RawMessage `json:"parameters"`
	Dimensions []string                   `json:"dimensions,omitempty"`
	Filters    []formalFilter             `json:"filters,omitempty"`
}

func isLegacyMetricRequest(args json.RawMessage) bool {
	var in struct {
		ID         string         `json:"asset_id"`
		Parameters map[string]any `json:"parameters"`
		Dimensions []any          `json:"dimensions"`
		Filters    []any          `json:"filters"`
	}
	if json.Unmarshal(args, &in) != nil {
		return false
	}
	if in.ID == "chip-gap-metric" {
		return true
	}
	_, order := in.Parameters["order_id"]
	_, quantity := in.Parameters["target_quantity"]
	return order && quantity && len(in.Parameters) == 2 && len(in.Dimensions) == 0 && len(in.Filters) == 0
}

func checkParameters(declared []formalParameter, given map[string]json.RawMessage) string {
	if len(declared) != len(given) {
		names := make([]string, 0, len(declared))
		for _, p := range declared {
			names = append(names, p.Name)
		}
		return "provide exactly the declared inputs: [" + strings.Join(names, ", ") + "]"
	}
	for _, p := range declared {
		var v any
		raw, ok := given[p.Name]
		if !ok || decodeValue(raw, &v) != nil || !typedValue(v, p.Datatype) {
			return fmt.Sprintf("input %s must be a valid %s", p.Name, p.Datatype)
		}
	}
	return ""
}

func checkMetric(spec formalInputs, in formalMetricPayload) string {
	if problem := checkParameters(spec.Parameters, in.Parameters); problem != "" {
		return problem
	}
	w := spec.Window
	if w == nil {
		if len(in.Dimensions) > 0 || len(in.Filters) > 0 {
			return "this metric declares no grouping or filters"
		}
		return ""
	}
	if !slices.ContainsFunc(w.Groups, func(g []string) bool { return slices.Equal(g, in.Dimensions) }) {
		return "dimensions must equal one declared group combination"
	}
	var start, end string
	if raw, ok := in.Parameters["start"]; ok {
		_ = json.Unmarshal(raw, &start)
		_ = json.Unmarshal(in.Parameters["end"], &end)
		if start < w.Start || start >= end || end > w.End ||
			w.Period == "WHOLE" && (start != w.Start || end != w.End) ||
			w.Period == "MONTH" && (!strings.HasSuffix(start, "-01") || !strings.HasSuffix(end, "-01")) {
			return "start and end must follow the declared window and period"
		}
	}
	if len(in.Filters) > 16 {
		return "too many filters"
	}
	seen := map[string]bool{}
	for _, f := range in.Filters {
		if !slices.Contains(w.Filters, f.Property) || seen[f.Property] || !slices.Contains(w.Operators, f.Operator) {
			return "filter property or operator is not declared for this metric"
		}
		seen[f.Property] = true
		kind := ""
		for _, d := range w.Dimensions {
			if d.Key == f.Property {
				kind = d.Datatype
			}
		}
		var v any
		if decodeValue(f.Value, &v) != nil {
			return "invalid filter value"
		}
		values := []any{v}
		if f.Operator == "in" {
			list, ok := v.([]any)
			if !ok || len(list) == 0 || len(list) > 64 {
				return "in filter needs 1 to 64 values"
			}
			values = list
		}
		for _, value := range values {
			if !typedValue(value, kind) {
				return fmt.Sprintf("filter %s must be a valid %s", f.Property, kind)
			}
		}
	}
	return ""
}

func (t *serviceTool) formalInputs(ctx context.Context, capability, id string) (formalInputs, string, string) {
	depth := 0
	bundle, err := t.a4.GetContextBundle(ctx, abc.ContextBundleOptions{AssetID: id, Level: "STANDARD", Depth: &depth})
	if err != nil {
		status := app.OutcomeFailure
		var remote *abc.RemoteError
		if errors.As(err, &remote) {
			switch remote.Status {
			case 401, 403:
				status = app.OutcomeDenied
			case 404:
				status = app.OutcomeUnavailable
			case 409:
				status = app.OutcomeConflict
			}
		}
		return formalInputs{}, "formal input description is unavailable; no task was dispatched", status
	}
	want := "B2_METRIC"
	if capability == "BASIC_RULE" {
		want = "B2_RULE"
	}
	for _, content := range bundle.Contents {
		ref, _ := content["reference"].(map[string]any)
		if ref["asset_id"] != id {
			continue
		}
		if content["asset_kind"] != want {
			return formalInputs{}, "asset kind does not match the requested capability", ""
		}
		raw, _ := json.Marshal(content["content"])
		var spec formalInputs
		if json.Unmarshal(raw, &spec) != nil {
			break
		}
		return spec, "", ""
	}
	return formalInputs{}, "formal input description is missing; no task was dispatched", app.OutcomeNotReady
}

func executableInputs(spec formalInputs) bool {
	return spec.InputStatus == "DESCRIBED" &&
		(spec.Window == nil || spec.Window.Period != "FIXED" && len(spec.Window.Fixed) == 0)
}

const undescribed = "this asset has no caller-supplied formal inputs; explain its definition only"

// checkFormalPayload validates a task payload against the v2 input description.
// Legacy asset identifiers outside the A4 v2 contract keep their earlier payloads.
func (t *serviceTool) checkFormalPayload(ctx context.Context, capability, id string, payload json.RawMessage) (string, string) {
	if !metricAssetIDAllowed(id) || id == "chip-gap-metric" {
		return "", ""
	}
	spec, problem, status := t.formalInputs(ctx, capability, id)
	if problem != "" {
		return problem, status
	}
	if !executableInputs(spec) {
		return undescribed, app.OutcomeNotReady
	}
	if capability == "BASIC_RULE" {
		var in struct {
			Inputs map[string]json.RawMessage `json:"inputs"`
		}
		if strictDecode(payload, &in) != nil || in.Inputs == nil {
			return "rule payload must be {inputs: {...}}", ""
		}
		return checkParameters(spec.Parameters, in.Inputs), ""
	}
	var in formalMetricPayload
	if strictDecode(payload, &in) != nil || in.Parameters == nil {
		return "metric payload must be {parameters, dimensions, filters}", ""
	}
	return checkMetric(spec, in), ""
}

func (t *assetTool) executeFormalMetric(ctx context.Context, args json.RawMessage) (*ToolResult, error) {
	soft := func(message string) (*ToolResult, error) { return &ToolResult{Output: message}, nil }
	var in struct {
		ID          string `json:"asset_id"`
		PlanStepKey string `json:"plan_step_key"`
		formalMetricPayload
	}
	if strictDecode(args, &in) != nil || !metricAssetIDAllowed(in.ID) || in.Parameters == nil || len(in.PlanStepKey) > 64 {
		return soft("invalid metric arguments; provide asset_id and the declared parameters")
	}
	stepID, err := t.run.beginPlanStep(ctx, in.PlanStepKey, "BASIC_METRIC", in.ID)
	if err != nil {
		return soft("plan step correlation is unavailable for this metric call; omit plan_step_key or create a plan first")
	}
	if !t.allowed(in.ID, "execution.invoke") || !t.allowed(in.ID, "asset.context.read") {
		return t.denyExecution(ctx, in.PlanStepKey, "metric asset is not selected or not authorized for execution")
	}
	stop := func(status, message string) (*ToolResult, error) {
		t.run.releasePlanStep(ctx, in.PlanStepKey)
		if status == "" {
			return soft(message)
		}
		return t.run.refuse(outcomeExecution, status, message)
	}
	target, err := t.executionTarget(ctx, in.ID)
	if err != nil {
		t.run.releasePlanStep(ctx, in.PlanStepKey)
		return t.run.refuseA4(outcomeExecution, err, "metric execution context is unavailable; no task was dispatched")
	}
	if target.Ready != "READY" {
		return stop(app.OutcomeNotReady, "metric execution context is not ready; no task was dispatched")
	}
	spec, problem, status := t.run.formalInputs(ctx, "BASIC_METRIC", in.ID)
	if problem != "" {
		return stop(status, problem)
	}
	if !executableInputs(spec) {
		return stop(app.OutcomeNotReady, undescribed)
	}
	if problem := checkMetric(spec, in.formalMetricPayload); problem != "" {
		return stop("", problem)
	}
	callID := executionToolCallID(ctx)
	body := t.executionBody("BASIC_METRIC", in.ID, callID, in.formalMetricPayload, map[string]int{"max_rows": 100})
	out, stopResult, err := t.dispatchDirect(ctx, in.ID, in.PlanStepKey, stepID, callID, body)
	if out == nil {
		return stopResult, err
	}
	return t.finishDirect(ctx, in.ID, in.PlanStepKey, out, out.Result, string(out.raw))
}

type executionTarget struct {
	ID        string `json:"asset_id"`
	Version   string `json:"resolved_version"`
	Ready     string `json:"execution_readiness"`
	Execution struct {
		ConfigRef json.RawMessage `json:"config_ref"`
	} `json:"execution"`
}

func (t *assetTool) executionTarget(ctx context.Context, id string) (executionTarget, error) {
	raw, err := t.context(ctx, id, "EXECUTION_CONTEXT")
	if err != nil {
		return executionTarget{}, err
	}
	var c struct {
		Items []executionTarget `json:"items"`
	}
	if json.Unmarshal(raw, &c) != nil || len(c.Items) != 1 || c.Items[0].ID != id || c.Items[0].Version == "" {
		return executionTarget{}, nil
	}
	return c.Items[0], nil
}

func (t *assetTool) abort(err error) (*ToolResult, error) {
	t.run.mu.Lock()
	t.run.failure = err
	t.run.mu.Unlock()
	return nil, fmt.Errorf("资产能力调用失败；未生成业务结论")
}

func (t *assetTool) denyExecution(ctx context.Context, key, message string) (*ToolResult, error) {
	if err := t.run.finishPlanStep(ctx, key, app.PlanStepFailed, "", "", "", "", "", "AUTHORIZATION_DENIED"); err != nil {
		return t.abort(err)
	}
	return t.run.refuse(outcomeExecution, app.OutcomeDenied, message)
}

func (t *assetTool) executionBody(capability, id, callID string, payload any, options map[string]int) map[string]any {
	return map[string]any{
		"capability_type":   capability,
		"target":            map[string]string{"asset_id": id},
		"payload":           payload,
		"execution_options": options,
		"principal_context": executionPrincipalContext(t.run.request.Principal),
		"correlation_context": map[string]string{
			"turn_id":                t.run.request.Principal.TurnID,
			"application_release_id": t.run.request.Release.ID,
			"assistant_message_id":   t.run.request.MessageID,
			"tool_call_id":           callID,
		},
	}
}

type directOutput struct {
	ID     string          `json:"execution_id"`
	Status string          `json:"status"`
	Result json.RawMessage `json:"result"`
	raw    json.RawMessage
}

func (t *assetTool) dispatchDirect(ctx context.Context, id, key, stepID, callID string, body map[string]any) (*directOutput, *ToolResult, error) {
	t.run.addPlanCorrelation(body, stepID, key)
	raw, err := t.run.dispatchExecution(ctx, "DIRECT_EXECUTION", "ASSET", id, "/internal/v1/executions", body, callID, t.kind)
	if err != nil {
		t.run.finishPlanDispatchError(ctx, key, err)
		if result := t.run.rejectedExecutionResult(err, "ASSET", id); result != nil {
			t.run.noteRejection(outcomeExecution, err)
			return nil, result, nil
		}
		_, err = t.abort(err)
		return nil, nil, err
	}
	out := &directOutput{raw: raw}
	if json.Unmarshal(raw, out) != nil || !knownExecutionResultStatus(out.Status) || out.ID == "" ||
		!t.allowed(id, "execution.invoke") || !t.allowed(id, "asset.context.read") {
		return nil, nil, t.failDirect(ctx, key, "execution failed or authorization changed")
	}
	return out, nil, nil
}

func (t *assetTool) failDirect(ctx context.Context, key, message string) error {
	_ = t.run.finishPlanStep(ctx, key, app.PlanStepFailed, "", "", "", "", "", "CAPABILITY_UNAVAILABLE")
	_, err := t.abort(errors.New(message))
	return err
}

func (t *assetTool) finishDirect(ctx context.Context, id, key string, out *directOutput, result json.RawMessage, output string) (*ToolResult, error) {
	t.record(id, "asset.context.read")
	t.record(id, "execution.invoke")
	t.run.noteExecution(id, out.Status, out.ID)
	answer := directExecutionAnswer(id, out.ID, out.Status, result)
	t.run.mu.Lock()
	t.run.last = answer
	t.run.executionID = out.ID
	if !containsExecutionID(t.run.executionIDs, out.ID) {
		t.run.executionIDs = append(t.run.executionIDs, out.ID)
	}
	t.run.mu.Unlock()
	if err := t.run.finishPlanStep(ctx, key, planStepStatusForExecution(out.Status), out.ID, out.ID, "", resultDigest(out.Result), "", ""); err != nil {
		return t.abort(err)
	}
	return &ToolResult{Success: out.Status != "FAILED", Output: output}, nil
}
