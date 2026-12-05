package runtime

import (
	"context"
	"encoding/json"
	"fmt"
	app "github.com/Tencent/WeKnora/internal/platform/applications"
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
		if _, e = tool.Execute(context.Background(), json.RawMessage(args)); e == nil {
			t.Fatal("forbidden input accepted")
		}
	}
	if calls.Load() != count {
		t.Fatal("forbidden input reached backend")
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
	if _, e := tool.Execute(context.Background(), json.RawMessage(`{"asset_id":"inventory-policy"}`)); e == nil {
		t.Fatal("context leaked after revocation")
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
	if _, e := tool.Execute(context.Background(), json.RawMessage(`{"asset_id":"chip-gap-metric","parameters":{"order_id":"SO1002","target_quantity":350}}`)); e == nil || executions.Load() != 0 {
		t.Fatal("not-ready context executed")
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
