package runtime

import (
	"context"
	"encoding/json"
	"fmt"
	app "github.com/Tencent/WeKnora/internal/platform/applications"
	"github.com/Tencent/WeKnora/internal/platform/connectors/abc"
	"github.com/Tencent/WeKnora/internal/platform/connectors/cognitive"
	"github.com/Tencent/WeKnora/internal/platform/governance"
	"net/http"
	"net/http/httptest"
	"strings"
	"sync/atomic"
	"testing"
)

func TestAssetDiscoveryRestrictsReleaseAndContextHidesReceipt(t *testing.T) {
	var calls atomic.Int32
	host := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		calls.Add(1)
		switch r.URL.Path {
		case "/internal/v1/assets/discover":
			fmt.Fprint(w, `{"items":[{"asset_id":"inventory-policy","name":"库存制度"},{"asset_id":"chip-gap-metric","name":"未引用指标"}],"next_cursor":null}`)
		case "/internal/v1/assets/context":
			fmt.Fprint(w, `{"items":[{"asset_id":"inventory-policy","resolved_version":"v1","professional_content":{"definition":"先核对库存口径"},"execution_readiness":"NOT_APPLICABLE","usage_constraints":[],"related_refs":[]}],"context_receipt":"do-not-expose-this-receipt"}`)
		default:
			t.Error("unexpected request")
		}
	}))
	defer host.Close()
	request := runtimeRequest(t)
	request.Release.Config.CapabilityRefs.AssetRefs = []app.AssetRef{{AssetID: "inventory-policy"}}
	run := &serviceTool{client: &cognitive.Client{BaseURL: host.URL, ServiceToken: "fixture-service", SigningKey: []byte("fixture-key")}, request: request, authorize: func(governance.Principal, string, string, string) bool { return true }, resources: map[string]ResourceCheck{}}
	discover := &assetTool{kind: "cognitive_discover_assets", run: run}
	out, e := discover.Execute(context.Background(), json.RawMessage(`{"query":""}`))
	if e != nil || strings.Contains(out.Output, "chip-gap-metric") || !strings.Contains(out.Output, "inventory-policy") {
		t.Fatalf("discovery leaked an unselected asset: %v %+v", e, out)
	}
	tool := &assetTool{kind: "cognitive_get_asset_context", run: run}
	out, e = tool.Execute(context.Background(), json.RawMessage(`{"asset_id":"inventory-policy"}`))
	if e != nil || strings.Contains(out.Output, "context_receipt") || strings.Contains(out.Output, "do-not-expose") {
		t.Fatal("context credential exposed", e)
	}
	count := calls.Load()
	for _, args := range []string{`{"asset_id":"chip-gap-metric"}`, `{"asset_id":"inventory-policy","tenant_id":"injected"}`, `{"asset_id":"inventory-policy","version":"injected"}`} {
		out, e = tool.Execute(context.Background(), json.RawMessage(args))
		if e != nil || out == nil || out.Success {
			t.Fatalf("forbidden input accepted: err=%v out=%+v", e, out)
		}
	}
	if calls.Load() != count {
		t.Fatal("forbidden input reached backend")
	}
}

func TestA4RuntimeDiscoveryAndContextBypassLegacyCatalog(t *testing.T) {
	asset := strings.Repeat("a", 32)
	var calls atomic.Int32
	a4 := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		calls.Add(1)
		if r.Header.Get("Authorization") != "Bearer service-token" ||
			r.Header.Get("X-Delegation-Token") != "delegation" {
			t.Error("A4 request did not carry service delegation")
		}
		switch r.URL.Path {
		case "/api/a4/assets":
			if r.URL.Query().Get("query") != "仓库风险" ||
				r.URL.Query().Get("clues") != `["仓库","风险"]` {
				t.Errorf("unexpected discovery query: %s", r.URL)
			}
			fmt.Fprintf(w, `{"items":[{"asset_id":%q,"kind":"B2_METRIC","name":"仓库风险指标","domains":["supply"],"status":"EFFECTIVE","lifecycle_revision":7,"score":110,"match_kind":"DIRECT","exact_reference":{"version":"1.0.0"},"matches":[{"score":110,"evidence":[{"clue":"仓库","match":"EXACT"}]}]}],"next_cursor":"1.next","status":"MATCHES","ambiguous":true,"completeness":"COMPLETE","evidence_completeness":"COMPLETE"}`, asset)
		case "/api/a4/context-bundle":
			var body struct {
				References []struct {
					AssetID string         `json:"asset_id"`
					Exact   map[string]any `json:"exact"`
				} `json:"references"`
				Level  string         `json:"level"`
				Depth  int            `json:"depth"`
				Budget map[string]int `json:"budget"`
			}
			if r.Method != http.MethodPost || json.NewDecoder(r.Body).Decode(&body) != nil ||
				len(body.References) != 1 || body.References[0].AssetID != asset ||
				body.References[0].Exact["digest"] != strings.Repeat("b", 64) ||
				body.Level != "STANDARD" || body.Depth != 0 ||
				body.Budget["response_bytes"] != 8192 || body.Budget["seconds"] != 3 {
				t.Error("context bundle request did not preserve exact and budget")
			}
			fmt.Fprintf(w, `{"contract_revision":"a4.context-bundle.consumer.v1","status":"OK","view":"CONSUMER","level":"STANDARD","observed_at":"2026-12-06T06:00:00Z","depth":0,"primary":[{"asset_id":%q,"exact":{"version":"1.0.0","digest":"%s","activation_revision":7}}],"contents":[{"reference":{"asset_id":%q,"exact":{"version":"1.0.0","digest":"%s","activation_revision":7}},"roles":["PRIMARY"],"label":"仓库风险指标","untrusted":true,"asset_kind":"B2_METRIC","source":"B2.2/definition","content":{"name":"仓库风险指标","definition":"只统计已确认风险"}}],"relations":[],"followup":[],"completeness":"LIMITED","limits":["DEPENDENCY_DEPTH"],"truncated":false,"warnings":["DEPENDENCY_DEPTH"]}`, asset, strings.Repeat("b", 64), asset, strings.Repeat("b", 64))
		default:
			t.Errorf("unexpected A4 path: %s", r.URL.Path)
		}
	}))
	defer a4.Close()
	request := runtimeRequest(t)
	request.Release.Config.CapabilityRefs.AssetRefs = nil
	run := &serviceTool{
		a4:      &abc.Client{BaseURL: a4.URL, Authorization: "Bearer service-token", Delegation: "delegation"},
		request: request, resources: map[string]ResourceCheck{},
		authorize: func(_ governance.Principal, kind, id, action string) bool {
			return kind == "ASSET" && id == asset &&
				(action == "asset.discover" || action == "asset.context.read")
		},
	}
	discover := &assetTool{kind: "cognitive_discover_assets", run: run}
	out, err := discover.Execute(context.Background(), json.RawMessage(
		`{"query":"仓库风险","clues":["仓库","风险"],"limit":10}`,
	))
	if err != nil || !strings.Contains(out.Output, `"ambiguous":true`) ||
		!strings.Contains(out.Output, `"catalog_source":"ABC_A4"`) ||
		!strings.Contains(out.Output, `"asset_type":"METRIC"`) ||
		!strings.Contains(out.Output, `"match_kind":"DIRECT"`) {
		t.Fatalf("A4 discovery semantics missing: %v %+v", err, out)
	}
	contextTool := &assetTool{kind: "cognitive_get_asset_context", run: run}
	out, err = contextTool.Execute(context.Background(), json.RawMessage(
		fmt.Sprintf(`{"asset_id":%q,"level":"STANDARD","exact":{"version":"1.0.0","digest":%q,"activation_revision":7},"depth":0,"budget":{"response_bytes":8192,"seconds":3}}`, asset, strings.Repeat("b", 64)),
	))
	if err != nil || !strings.Contains(out.Output, `"contract_revision":"a4.context-bundle.consumer.v1"`) ||
		!strings.Contains(out.Output, `"completeness":"LIMITED"`) ||
		!strings.Contains(out.Output, `"warnings":["DEPENDENCY_DEPTH"]`) ||
		!strings.Contains(out.Output, `"missing_content_families":["B1","B3","C1"]`) ||
		!strings.Contains(out.Output, `"untrusted":true`) {
		t.Fatalf("A4 bundle projection missing: %v %+v", err, out)
	}
	if calls.Load() != 2 || len(run.resources) != 2 {
		t.Fatalf("unexpected A4 calls/resources: %d %v", calls.Load(), run.resources)
	}
}

func TestA4RuntimeFailureDoesNotFallBackToDE(t *testing.T) {
	var deCalls atomic.Int32
	de := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		deCalls.Add(1)
		fmt.Fprint(w, `{"items":[]}`)
	}))
	defer de.Close()
	a4 := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.WriteHeader(http.StatusServiceUnavailable)
		fmt.Fprint(w, `{"error":{"code":"UNAVAILABLE"}}`)
	}))
	defer a4.Close()
	run := &serviceTool{
		client:  &cognitive.Client{BaseURL: de.URL, ServiceToken: "service", SigningKey: []byte("signing-key")},
		a4:      &abc.Client{BaseURL: a4.URL},
		request: runtimeRequest(t), resources: map[string]ResourceCheck{},
		authorize: func(governance.Principal, string, string, string) bool { return true },
	}
	tool := &assetTool{kind: "cognitive_discover_assets", run: run}
	out, err := tool.Execute(context.Background(), json.RawMessage(`{"query":"orders"}`))
	if err != nil || out == nil || out.Success {
		t.Fatalf("A4 outage unexpectedly succeeded: err=%v out=%+v", err, out)
	}
	if deCalls.Load() != 0 {
		t.Fatal("A4 mode silently fell back to the D/E bridge")
	}
}

func TestA4ContextBundleFailureDoesNotFallBackToDE(t *testing.T) {
	asset := strings.Repeat("a", 32)
	var deCalls atomic.Int32
	de := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
		deCalls.Add(1)
		fmt.Fprint(w, `{"items":[]}`)
	}))
	defer de.Close()
	a4 := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
		w.WriteHeader(http.StatusRequestEntityTooLarge)
		fmt.Fprint(w, `{"error":{"code":"RESPONSE_LIMIT"}}`)
	}))
	defer a4.Close()
	run := &serviceTool{
		client: &cognitive.Client{BaseURL: de.URL, ServiceToken: "service", SigningKey: []byte("signing-key")},
		a4:     &abc.Client{BaseURL: a4.URL}, request: runtimeRequest(t), resources: map[string]ResourceCheck{},
		authorize: func(governance.Principal, string, string, string) bool { return true },
	}
	tool := &assetTool{kind: "cognitive_get_asset_context", run: run}
	out, err := tool.Execute(context.Background(), json.RawMessage(fmt.Sprintf(`{"asset_id":%q,"budget":{"response_bytes":1}}`, asset)))
	if err != nil || out == nil || out.Success {
		t.Fatalf("A4 bundle budget failure unexpectedly succeeded: err=%v out=%+v", err, out)
	}
	if deCalls.Load() != 0 {
		t.Fatal("A4 bundle failure silently fell back to D/E")
	}
}

func TestBundleFailureCodeMapsBudgetAuthorizationAndAvailability(t *testing.T) {
	for _, tc := range []struct {
		name string
		err  error
		want string
	}{
		{
			name: "request budget",
			err:  &abc.RemoteError{Status: http.StatusRequestEntityTooLarge, Code: "REQUEST_LIMIT"},
			want: "BUDGET_EXCEEDED",
		},
		{
			name: "response budget",
			err:  &abc.RemoteError{Status: http.StatusRequestEntityTooLarge, Code: "RESPONSE_LIMIT"},
			want: "BUDGET_EXCEEDED",
		},
		{
			name: "revoked or unavailable",
			err:  &abc.RemoteError{Status: http.StatusNotFound, Code: "ASSET_UNAVAILABLE"},
			want: "AUTHORIZATION_DENIED",
		},
		{
			name: "upstream unavailable",
			err:  &abc.RemoteError{Status: http.StatusServiceUnavailable, Code: "UNAVAILABLE"},
			want: "CAPABILITY_UNAVAILABLE",
		},
	} {
		t.Run(tc.name, func(t *testing.T) {
			if got := a4FailureCode(tc.err); got != tc.want {
				t.Fatalf("code = %q, want %q", got, tc.want)
			}
		})
	}
}

func TestA4ContextBundleRevocationBeforeOutputIsDenied(t *testing.T) {
	asset := strings.Repeat("a", 32)
	digest := strings.Repeat("b", 64)
	var revoked atomic.Bool
	a4 := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
		revoked.Store(true)
		fmt.Fprintf(w, `{"contract_revision":"a4.context-bundle.consumer.v1","status":"OK","view":"CONSUMER","level":"STANDARD","observed_at":"2026-12-06T06:00:00Z","depth":1,"primary":[{"asset_id":%q,"exact":{"version":"v1","digest":%q,"activation_revision":1}}],"contents":[],"relations":[],"followup":[],"completeness":"LIMITED","limits":["DEPENDENCY_DEPTH"],"truncated":false,"warnings":["DEPENDENCY_DEPTH"]}`, asset, digest)
	}))
	defer a4.Close()
	run := &serviceTool{
		a4: &abc.Client{BaseURL: a4.URL}, request: runtimeRequest(t), resources: map[string]ResourceCheck{},
		authorize: func(governance.Principal, string, string, string) bool { return !revoked.Load() },
	}
	tool := &assetTool{kind: "cognitive_get_asset_context", run: run}
	out, err := tool.Execute(context.Background(), json.RawMessage(fmt.Sprintf(`{"asset_id":%q}`, asset)))
	if err != nil || out == nil || out.Success {
		t.Fatalf("A4 bundle leaked after revocation: err=%v out=%+v", err, out)
	}
	if len(run.resources) != 0 {
		t.Fatalf("revoked bundle was recorded as authorized: %v", run.resources)
	}
}

func TestContextRevocationBeforeOutputIsDenied(t *testing.T) {
	var revoked atomic.Bool
	host := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		revoked.Store(true)
		fmt.Fprint(w, `{"items":[{"asset_id":"inventory-policy","resolved_version":"v1"}],"context_receipt":"opaque"}`)
	}))
	defer host.Close()
	run := &serviceTool{client: &cognitive.Client{BaseURL: host.URL, ServiceToken: "fixture-service", SigningKey: []byte("fixture-key")}, request: runtimeRequest(t), authorize: func(governance.Principal, string, string, string) bool { return !revoked.Load() }, resources: map[string]ResourceCheck{}}
	tool := &assetTool{kind: "cognitive_get_asset_context", run: run}
	out, e := tool.Execute(context.Background(), json.RawMessage(`{"asset_id":"inventory-policy"}`))
	if e != nil || out == nil || out.Success {
		t.Fatalf("context leaked after revocation: err=%v out=%+v", e, out)
	}
}
func TestCognitiveExecuteAcceptsA4MetricAssetID(t *testing.T) {
	asset := strings.Repeat("a", 32)
	var executions atomic.Int32
	host := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		switch r.URL.Path {
		case "/internal/v1/assets/context":
			fmt.Fprintf(w, `{"context_receipt":"receipt","items":[{"asset_id":%q,"resolved_version":"v1","execution_readiness":"READY"}]}`, asset)
		case "/internal/v1/executions":
			executions.Add(1)
			var body struct {
				Capability string `json:"capability_type"`
				Target     struct {
					ID string `json:"asset_id"`
				} `json:"target"`
			}
			if json.NewDecoder(r.Body).Decode(&body) != nil || body.Capability != "BASIC_METRIC" || body.Target.ID != asset {
				t.Errorf("unexpected metric body for A4 asset")
			}
			fmt.Fprint(w, `{"status":"SUCCESS","execution_id":"metric-a4","result":{"value":180,"detail":{"gap":180}}}`)
		default:
			t.Errorf("unexpected path %s", r.URL.Path)
		}
	}))
	defer host.Close()
	request := runtimeRequest(t)
	request.Release.Config.CapabilityRefs.AssetRefs = []app.AssetRef{{AssetID: asset}}
	run := &serviceTool{
		client:    &cognitive.Client{BaseURL: host.URL, ServiceToken: "fixture-service", SigningKey: []byte("fixture-key")},
		request:   request,
		authorize: func(governance.Principal, string, string, string) bool { return true },
		resources: map[string]ResourceCheck{},
	}
	tool := &assetTool{kind: "cognitive_execute", run: run}
	args, _ := json.Marshal(map[string]any{
		"asset_id": asset,
		"parameters": map[string]any{
			"order_id":        "SO1002",
			"target_quantity": 350,
		},
	})
	if _, err := tool.Execute(context.Background(), args); err != nil {
		t.Fatal(err)
	}
	if executions.Load() != 1 {
		t.Fatalf("A4 metric asset was not executed: %d", executions.Load())
	}
}

func TestNotReadyMetricNeverExecutes(t *testing.T) {
	var executions atomic.Int32
	host := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path == "/internal/v1/executions" {
			executions.Add(1)
		}
		fmt.Fprint(w, `{"items":[{"asset_id":"chip-gap-metric","resolved_version":"v1","execution_readiness":"NOT_READY"}],"context_receipt":"opaque"}`)
	}))
	defer host.Close()
	run := &serviceTool{client: &cognitive.Client{BaseURL: host.URL, ServiceToken: "fixture-service", SigningKey: []byte("fixture-key")}, request: runtimeRequest(t), authorize: func(governance.Principal, string, string, string) bool { return true }, resources: map[string]ResourceCheck{}}
	tool := &assetTool{kind: "cognitive_execute", run: run}
	out, err := tool.Execute(context.Background(), json.RawMessage(`{"asset_id":"chip-gap-metric","parameters":{"order_id":"SO1002","target_quantity":350}}`))
	if err != nil || out == nil || out.Success || executions.Load() != 0 {
		t.Fatalf("not-ready context should soft-reject without dispatch: err=%v out=%+v executions=%d", err, out, executions.Load())
	}
}

func TestSoftRejectedMetricReleasesPlanStepForRetry(t *testing.T) {
	request := runtimeRequest(t)
	request.Release.Config.CapabilityRefs.AssetRefs = []app.AssetRef{{AssetID: "chip-gap-metric"}}
	plan, err := app.BuildPlanRevision(
		nil,
		app.PlanRevisionDraft{
			ExpectedRevision: 0,
			Reason:           "metric soft reject",
			Steps: []app.PlanStepDraft{{
				Key: "metric", Title: "缺口", CapabilityType: "BASIC_METRIC", AssetID: "chip-gap-metric",
			}},
		},
		request.Principal.TenantID, request.Principal.UserID,
		request.Release.AppID, request.Release.ID, request.Principal.TurnID, "sha256:query",
	)
	if err != nil {
		t.Fatal(err)
	}
	saved := app.CloneExecutionPlan(plan)
	host := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		fmt.Fprint(w, `{"items":[{"asset_id":"chip-gap-metric","resolved_version":"v1","execution_readiness":"NOT_READY"}],"context_receipt":"opaque"}`)
	}))
	defer host.Close()
	run := &serviceTool{
		client:    &cognitive.Client{BaseURL: host.URL, ServiceToken: "fixture-service", SigningKey: []byte("fixture-key")},
		request:   request,
		authorize: func(governance.Principal, string, string, string) bool { return true },
		resources: map[string]ResourceCheck{},
		plan:      app.CloneExecutionPlan(plan),
		savePlanState: func(_ context.Context, next *app.ExecutionPlan) error {
			saved = app.CloneExecutionPlan(next)
			return nil
		},
	}
	tool := &assetTool{kind: "cognitive_execute", run: run}
	out, err := tool.Execute(context.Background(), json.RawMessage(`{"asset_id":"chip-gap-metric","parameters":{"order_id":"SO1002","target_quantity":350},"plan_step_key":"metric"}`))
	if err != nil || out == nil || out.Success {
		t.Fatalf("expected soft reject: err=%v out=%+v", err, out)
	}
	if saved.Steps[0].Status != app.PlanStepReady || saved.Steps[0].ToolCallID != "" {
		t.Fatalf("soft reject left plan step unusable for retry: %+v", saved.Steps[0])
	}
	_, err = run.beginPlanStep(context.Background(), "metric", "BASIC_METRIC", "chip-gap-metric")
	if err != nil {
		t.Fatalf("released plan step could not be retried: %v", err)
	}
}

func TestRelationalAssetExecutesOnlyBoundQueryIR(t *testing.T) {
	asset := strings.Repeat("a", 32)
	configDigest := strings.Repeat("b", 64)
	var executions atomic.Int32
	host := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		switch r.URL.Path {
		case "/internal/v1/assets/context":
			fmt.Fprintf(w, `{"items":[{"asset_id":%q,"resolved_version":"1.1.0","execution_readiness":"READY","execution":{"config_ref":{"key":{"asset_id":%q,"mapping_id":"orders"},"revision":1,"digest":%q}}}],"context_receipt":"opaque"}`, asset, asset, configDigest)
		case "/internal/v1/executions":
			executions.Add(1)
			var body struct {
				Capability string `json:"capability_type"`
				Target     struct {
					ID string `json:"asset_id"`
				} `json:"target"`
				ExecutionOptions struct {
					TimeoutMS int `json:"timeout_ms"`
				} `json:"execution_options"`
				Payload struct {
					QueryIR struct {
						Config map[string]any `json:"config"`
						CallID string         `json:"call_id"`
						Query  map[string]any `json:"query"`
					} `json:"query_ir"`
				} `json:"payload"`
			}
			if json.NewDecoder(r.Body).Decode(&body) != nil || body.Capability != "RELATIONAL_SEMANTIC_QUERY" ||
				body.Target.ID != asset || body.Payload.QueryIR.CallID == "" ||
				body.Payload.QueryIR.Config["digest"] != configDigest ||
				body.Payload.QueryIR.Query["object_item"] != "customer-order" ||
				body.Payload.QueryIR.Query["operation"] != "COUNT" ||
				body.ExecutionOptions.TimeoutMS != relationalExecutionTimeoutMS {
				t.Error("relational request was not bound to the selected asset and ConfigRef")
			}
			fmt.Fprint(w, `{"execution_id":"execution-relational","status":"SUCCESS","result":{"rows":[{"count":"4"}],"row_count":1}}`)
		default:
			t.Errorf("unexpected request path %s", r.URL.Path)
		}
	}))
	defer host.Close()
	request := runtimeRequest(t)
	request.Release.Config.CapabilityRefs.AssetRefs = []app.AssetRef{{AssetID: asset}}
	run := &serviceTool{
		client:  &cognitive.Client{BaseURL: host.URL, ServiceToken: "fixture-service", SigningKey: []byte("fixture-key")},
		request: request, resources: map[string]ResourceCheck{},
		authorize: func(governance.Principal, string, string, string) bool { return true },
	}
	tool := &assetTool{kind: "cognitive_execute_relational", run: run}
	out, err := tool.Execute(context.Background(), json.RawMessage(fmt.Sprintf(
		`{"asset_id":%q,"object_item":"customer-order","operation":"COUNT"}`, asset,
	)))
	if err != nil || executions.Load() != 1 || !strings.Contains(out.Output, `"execution_id":"execution-relational"`) {
		t.Fatalf("relational execution failed: %v %+v", err, out)
	}
	if run.executionID != "execution-relational" ||
		run.resources["ASSET:"+asset+":execution.invoke"].Action != "execution.invoke" {
		t.Fatal("relational execution was not recorded")
	}
	var saved struct {
		Status string `json:"status"`
		Steps  []struct {
			ID string `json:"execution_id"`
		} `json:"step_executions"`
	}
	if json.Unmarshal(run.last, &saved) != nil || saved.Status != "SUCCESS" ||
		len(saved.Steps) != 1 || saved.Steps[0].ID != "execution-relational" {
		t.Fatalf("relational recovery evidence was not normalized: %s", run.last)
	}
}
