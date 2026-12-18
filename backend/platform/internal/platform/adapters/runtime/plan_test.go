package runtime

import (
	"context"
	"encoding/json"
	"fmt"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"

	app "github.com/Tencent/WeKnora/internal/platform/applications"
	"github.com/Tencent/WeKnora/internal/platform/connectors/abc"
	"github.com/Tencent/WeKnora/internal/platform/connectors/cognitive"
	"github.com/Tencent/WeKnora/internal/platform/governance"
	"github.com/Tencent/WeKnora/internal/platform/llm/chat"
)

func TestPlanToolCreatesBoundedPlan(t *testing.T) {
	request := runtimeRequest(t)
	var saved *app.ExecutionPlan
	var calls int
	save := func(_ context.Context, draft app.PlanRevisionDraft) (*app.ExecutionPlan, error) {
		calls++
		next, err := app.BuildPlanRevision(
			saved, draft, request.Principal.TenantID, request.Principal.UserID,
			request.Release.AppID, request.Release.ID, request.Principal.TurnID,
			"sha256:query",
		)
		saved = next
		return app.CloneExecutionPlan(next), err
	}
	run := &serviceTool{request: request, savePlan: save}
	tool := &planTool{run: run}
	out, err := tool.Execute(context.Background(), json.RawMessage(`{
		"expected_revision":0,
		"reason":"initial analysis",
		"steps":[
			{"key":"discover","title":"发现资产","capability_type":"ASSET_DISCOVERY"},
			{"key":"context","title":"读取上下文","capability_type":"ASSET_CONTEXT","depends_on":["discover"]},
			{"key":"query","title":"查询","capability_type":"RELATIONAL_SEMANTIC_QUERY","depends_on":["context"]}
		]
	}`))
	if err != nil || calls != 1 || saved == nil || run.planID() != saved.ID ||
		!strings.Contains(out.Output, `"status":"READY"`) ||
		!strings.Contains(out.Output, `"status":"PENDING"`) {
		t.Fatalf("plan create failed: err=%v out=%+v saved=%+v", err, out, saved)
	}
}

func TestPlanToolRejectsForbiddenExecutionAuthority(t *testing.T) {
	var calls int
	run := &serviceTool{
		request: runtimeRequest(t),
		savePlan: func(context.Context, app.PlanRevisionDraft) (*app.ExecutionPlan, error) {
			calls++
			return nil, nil
		},
	}
	tool := &planTool{run: run}
	if _, err := tool.Execute(context.Background(), json.RawMessage(`{
		"expected_revision":0,
		"reason":"bad",
		"steps":[{
			"key":"query","title":"查询","capability_type":"RELATIONAL_SEMANTIC_QUERY",
			"logical_inputs":{"sql":"select * from orders"}
		}]
	}`)); err == nil {
		t.Fatal("forbidden plan input accepted")
	}
	if calls != 0 {
		t.Fatal("invalid plan reached persistence")
	}
}

func TestServiceToolCorrelatesPlanStepInDEEnvelope(t *testing.T) {
	request := runtimeRequest(t)
	plan, err := app.BuildPlanRevision(
		nil,
		app.PlanRevisionDraft{
			ExpectedRevision: 0,
			Reason:           "service execution",
			Steps: []app.PlanStepDraft{{
				Key: "service", Title: "调用补货服务", CapabilityType: "SERVICE_EXECUTION",
			}},
		},
		request.Principal.TenantID, request.Principal.UserID,
		request.Release.AppID, request.Release.ID, request.Principal.TurnID, "sha256:query",
	)
	if err != nil {
		t.Fatal(err)
	}
	var serviceCalls int
	host := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		serviceCalls++
		var body map[string]any
		if r.URL.Path != "/internal/v1/service-executions" || json.NewDecoder(r.Body).Decode(&body) != nil {
			t.Error("unexpected execution contract")
		}
		planRef, ok := body["plan"].(map[string]any)
		if !ok || planRef["plan_id"] != plan.ID || planRef["revision"] != float64(plan.Revision) {
			t.Errorf("plan correlation missing from D/E request: %v", body["plan"])
		}
		stepRef, ok := body["step"].(map[string]any)
		if !ok || stepRef["step_id"] != plan.Steps[0].ID || stepRef["index"] != float64(1) {
			t.Errorf("step correlation missing from D/E request: %v", body["step"])
		}
		correlation, ok := body["correlation_context"].(map[string]any)
		if !ok || correlation["plan_step_key"] != "service" {
			t.Errorf("plan step key missing from correlation context: %v", body["correlation_context"])
		}
		if _, found := body["steps"]; found {
			t.Error("F/G plan structure leaked into the D/E request")
		}
		w.Header().Set("Content-Type", "application/json")
		fmt.Fprint(w, `{"status":"SUCCESS","step_executions":[{"execution_id":"execution-plan-step"}]}`)
	}))
	defer host.Close()
	save := func(_ context.Context, next *app.ExecutionPlan) error {
		plan = app.CloneExecutionPlan(next)
		return nil
	}
	run := &serviceTool{
		request: request,
		client: &cognitive.Client{
			BaseURL: host.URL, ServiceToken: "fixture", SigningKey: []byte("fixture-key"),
		},
		authorize:     func(governance.Principal, string, string, string) bool { return true },
		savePlanState: save,
		plan:          app.CloneExecutionPlan(plan),
		cache:         map[string]json.RawMessage{},
		resources:     map[string]ResourceCheck{},
		executionIDs:  []string{},
	}
	if _, err = run.Execute(context.Background(), json.RawMessage(`{
		"service_id":"replenishment-gap",
		"plan_step_key":"service",
		"arguments":{"order_id":"SO1002","target_quantity":350}
	}`)); err != nil {
		t.Fatal(err)
	}
	step := plan.Steps[0]
	if serviceCalls != 1 || step.Status != app.PlanStepSucceeded ||
		step.ExecutionID != "execution-plan-step" ||
		step.EvidenceRef != "execution-plan-step" ||
		step.ResultDigest == "" || run.executionID != "execution-plan-step" {
		t.Fatalf("plan step was not correlated: calls=%d step=%+v run=%+v", serviceCalls, step, run)
	}
}

func TestBundleDrivenFiveStepPlanExecutesAcrossCapabilitiesAndAggregatesEvidence(t *testing.T) {
	request := runtimeRequest(t)
	assets := []string{
		strings.Repeat("a", 32), strings.Repeat("b", 32),
		strings.Repeat("c", 32), strings.Repeat("d", 32),
	}
	request.Release.Config.CapabilityRefs.AssetRefs = []app.AssetRef{
		{AssetID: assets[0]}, {AssetID: assets[1]}, {AssetID: assets[2]}, {AssetID: assets[3]},
	}
	host := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		switch r.URL.Path {
		case "/api/a4/context-bundle":
			var body struct {
				References []struct {
					AssetID string `json:"asset_id"`
				} `json:"references"`
			}
			if json.NewDecoder(r.Body).Decode(&body) != nil || len(body.References) != 1 ||
				body.References[0].AssetID != assets[0] {
				t.Error("invalid bundle request")
				return
			}
			digest := strings.Repeat("e", 64)
			w.Header().Set("Content-Type", "application/json")
			fmt.Fprintf(w, `{"contract_revision":"a4.context-bundle.consumer.v1","status":"OK","view":"CONSUMER","level":"STANDARD","observed_at":"2026-12-06T06:00:00Z","depth":1,"primary":[{"asset_id":%q,"exact":{"version":"1.0.0","digest":%q,"activation_revision":1}}],"contents":[{"reference":{"asset_id":%q,"exact":{"version":"1.0.0","digest":%q,"activation_revision":1}},"roles":["PRIMARY"],"label":"订单模型","untrusted":true,"asset_kind":"B1_MODEL","source":"B1/TTL","content":null}],"relations":[],"followup":[],"completeness":"LIMITED","limits":["DEPENDENCY_DEPTH"],"truncated":false,"warnings":["DEPENDENCY_DEPTH"]}`, assets[0], digest, assets[0], digest)
		case "/internal/v1/executions":
			var body struct {
				CapabilityType string `json:"capability_type"`
				Target         struct {
					AssetID string `json:"asset_id"`
				} `json:"target"`
			}
			if json.NewDecoder(r.Body).Decode(&body) != nil || body.CapabilityType == "" ||
				body.Target.AssetID == "" {
				t.Error("invalid execution request")
				return
			}
			w.Header().Set("Content-Type", "application/json")
			fmt.Fprintf(w, `{"execution_id":"execution-%s","status":"SUCCESS","result":{"value":1,"row_count":1}}`, body.CapabilityType)
		default:
			if !strings.HasPrefix(r.URL.Path, "/api/a4/assets/") || !strings.HasSuffix(r.URL.Path, "/context") {
				t.Errorf("unexpected request path: %s", r.URL.Path)
				return
			}
			assetID := strings.TrimSuffix(strings.TrimPrefix(r.URL.Path, "/api/a4/assets/"), "/context")
			digest := strings.Repeat("f", 64)
			w.Header().Set("Content-Type", "application/json")
			fmt.Fprintf(w, `{
				"level":%q,
				"asset":{"asset_id":%q,"kind":"B1_MODEL","name":"fixture","status":"EFFECTIVE",
					"version":{"package_version":"1.0.0","activation_revision":1}},
				"professional":{"definition_digest":%q},
				"execution":{"status":"COMPATIBLE","references":{"config_ref":
					{"key":{"asset_id":%q,"mapping_id":"orders"},"revision":1,"digest":%q}}}
			}`, r.URL.Query().Get("level"), assetID, digest, assetID, digest)
		}
	}))
	defer host.Close()
	var saved *app.ExecutionPlan
	run := &serviceTool{
		request: request,
		a4:      &abc.Client{BaseURL: host.URL},
		client: &cognitive.Client{
			BaseURL: host.URL, ServiceToken: "fixture", SigningKey: []byte("fixture-key"),
		},
		authorize: func(governance.Principal, string, string, string) bool { return true },
		savePlan: func(_ context.Context, draft app.PlanRevisionDraft) (*app.ExecutionPlan, error) {
			next, err := app.BuildPlanRevision(
				saved, draft, request.Principal.TenantID, request.Principal.UserID,
				request.Release.AppID, request.Release.ID, request.Principal.TurnID,
				"sha256:query",
			)
			if err == nil {
				saved = app.CloneExecutionPlan(next)
			}
			return next, err
		},
		savePlanState: func(_ context.Context, next *app.ExecutionPlan) error {
			saved = app.CloneExecutionPlan(next)
			return nil
		},
		cache: map[string]json.RawMessage{}, resources: map[string]ResourceCheck{},
	}
	if _, err := (&planTool{run: run}).Execute(context.Background(), json.RawMessage(`{
		"expected_revision":0,
		"reason":"bundle-driven five-step acceptance",
		"steps":[
			{"key":"bundle","title":"读取业务上下文","capability_type":"ASSET_CONTEXT","asset_id":"`+assets[0]+`"},
			{"key":"query","title":"查订单","capability_type":"RELATIONAL_SEMANTIC_QUERY","asset_id":"`+assets[0]+`","depends_on":["bundle"]},
			{"key":"metric","title":"预计准时率","capability_type":"BASIC_METRIC","asset_id":"`+assets[1]+`","depends_on":["query"]},
			{"key":"graph","title":"订单链路","capability_type":"GRAPH_QUERY","asset_id":"`+assets[2]+`","depends_on":["metric"]},
			{"key":"rule","title":"履约风险","capability_type":"BASIC_RULE","asset_id":"`+assets[3]+`","depends_on":["graph"]}
		]
	}`)); err != nil {
		t.Fatal(err)
	}
	run.plan = app.CloneExecutionPlan(saved)
	steps := []struct {
		tool *assetTool
		task *taskTool
		args string
	}{
		{tool: &assetTool{kind: "cognitive_get_asset_context", run: run}, args: `{"asset_id":"` + assets[0] + `","level":"STANDARD","plan_step_key":"bundle"}`},
		{tool: &assetTool{kind: "cognitive_execute_relational", run: run}, args: `{"asset_id":"` + assets[0] + `","object_item":"CustomerOrder","operation":"LIST","limit":10,"plan_step_key":"query"}`},
		{task: &taskTool{run: run}, args: `{"capability_type":"BASIC_METRIC","asset_id":"` + assets[1] + `","payload":{"metric_ref":"metric.order.projected_otd_rate","inputs":{}},"plan_step_key":"metric"}`},
		{task: &taskTool{run: run}, args: `{"capability_type":"GRAPH_QUERY","asset_id":"` + assets[2] + `","payload":{"start":{"entity":"CustomerOrder","id":"SO1002"},"relations":["triggers"],"depth":2},"plan_step_key":"graph"}`},
		{task: &taskTool{run: run}, args: `{"capability_type":"BASIC_RULE","asset_id":"` + assets[3] + `","payload":{"rule_ref":"rule.atp.can_commit","inputs":{"qty":350}},"plan_step_key":"rule"}`},
	}
	for _, step := range steps {
		var err error
		if step.tool != nil {
			_, err = step.tool.Execute(context.Background(), json.RawMessage(step.args))
		} else {
			_, err = step.task.Execute(context.Background(), json.RawMessage(step.args))
		}
		if err != nil {
			t.Fatal(err)
		}
	}
	run.mu.Lock()
	run.plan = app.CloneExecutionPlan(saved)
	run.mu.Unlock()
	aggregate := app.AggregatePlanEvidence(saved)
	if saved == nil || saved.Status != app.PlanStatusCompleted || len(saved.Steps) != 5 ||
		!aggregate.Complete || len(aggregate.Steps) != 5 || len(aggregate.MissingEvidence) != 0 {
		t.Fatalf("five-step plan did not close: plan=%+v evidence=%+v", saved, aggregate)
	}
	for _, step := range saved.Steps {
		if step.Status != app.PlanStepSucceeded || step.ResultDigest == "" ||
			(step.CapabilityType != "ASSET_CONTEXT" && (step.ExecutionID == "" || step.EvidenceRef == "")) {
			t.Fatalf("step evidence incomplete: %+v", step)
		}
	}
}

func TestTaskToolRejectsAuthorityBearingPayload(t *testing.T) {
	request := runtimeRequest(t)
	request.Release.Config.CapabilityRefs.AssetRefs = []app.AssetRef{{AssetID: "asset-rule"}}
	run := &serviceTool{
		request:   request,
		authorize: func(governance.Principal, string, string, string) bool { return true },
		resources: map[string]ResourceCheck{},
	}
	tool := &taskTool{run: run}
	for _, args := range []string{
		`{"capability_type":"BASIC_RULE","asset_id":"asset-rule","payload":{"tenant_id":"43"}}`,
		`{"capability_type":"BASIC_RULE","asset_id":"asset-rule","payload":{"nested":{"config_ref":"injected"}}}`,
		`{"capability_type":"BASIC_RULE","asset_id":"asset-rule","payload":{"scope_ref":"injected"}}`,
		`{"capability_type":"RELATIONAL_SEMANTIC_QUERY","asset_id":"asset-rule","payload":{}}`,
	} {
		if result, err := tool.Execute(context.Background(), json.RawMessage(args)); err != nil || result == nil || result.Success {
			t.Fatalf("authority-bearing or unsupported task accepted: %s", args)
		}
	}
	if run.calls != 0 {
		t.Fatal("invalid structured task consumed execution budget")
	}
}

func TestPlanStepAuthorizationRevocationStopsDependents(t *testing.T) {
	request := runtimeRequest(t)
	request.Release.Config.CapabilityRefs.AssetRefs = []app.AssetRef{
		{AssetID: "asset-rule-1"}, {AssetID: "asset-rule-2"}, {AssetID: "asset-rule-3"},
	}
	plan, err := app.BuildPlanRevision(
		nil,
		app.PlanRevisionDraft{
			ExpectedRevision: 0,
			Reason:           "revocation acceptance",
			Steps: []app.PlanStepDraft{
				{Key: "one", Title: "第一步", CapabilityType: "BASIC_RULE", AssetID: "asset-rule-1"},
				{Key: "two", Title: "第二步", CapabilityType: "BASIC_RULE", AssetID: "asset-rule-2", DependsOn: []string{"one"}},
				{Key: "three", Title: "第三步", CapabilityType: "BASIC_RULE", AssetID: "asset-rule-3", DependsOn: []string{"two"}},
			},
		},
		request.Principal.TenantID, request.Principal.UserID,
		request.Release.AppID, request.Release.ID, request.Principal.TurnID, "sha256:query",
	)
	if err != nil {
		t.Fatal(err)
	}
	plan.Steps[0].Status = app.PlanStepSucceeded
	plan.Steps[0].ExecutionID = "execution-one"
	plan.Steps[0].EvidenceRef = "evidence-one"
	plan.Steps[0].ResultDigest = "sha256:one"
	plan.Steps[1].Status = app.PlanStepReady
	app.RecomputePlanStatus(plan)
	saved := app.CloneExecutionPlan(plan)
	run := &serviceTool{
		request:   request,
		authorize: func(governance.Principal, string, string, string) bool { return false },
		savePlanState: func(_ context.Context, next *app.ExecutionPlan) error {
			saved = app.CloneExecutionPlan(next)
			return nil
		},
		plan: app.CloneExecutionPlan(plan), resources: map[string]ResourceCheck{},
	}
	if result, err := (&taskTool{run: run}).Execute(context.Background(), json.RawMessage(
		`{"capability_type":"BASIC_RULE","asset_id":"asset-rule-2","payload":{"rule_ref":"rule.atp.can_commit","inputs":{"qty":1}},"plan_step_key":"two"}`,
	)); err != nil || result == nil || result.Success {
		t.Fatal("revoked plan step was accepted")
	}
	run.mu.Lock()
	run.plan = app.CloneExecutionPlan(saved)
	run.mu.Unlock()
	if saved.Steps[0].Status != app.PlanStepSucceeded ||
		saved.Steps[1].Status != app.PlanStepFailed ||
		saved.Steps[1].ErrorCode != "AUTHORIZATION_DENIED" ||
		saved.Steps[2].Status != app.PlanStepSkipped ||
		saved.Status != app.PlanStatusFailed {
		t.Fatalf("revoked plan step did not fail closed: %+v", saved)
	}
}

func TestPlanOnlyContinuationSurvivesCheckpoint(t *testing.T) {
	request := runtimeRequest(t)
	plan, err := app.BuildPlanRevision(
		nil,
		app.PlanRevisionDraft{
			ExpectedRevision: 0,
			Reason:           "initial analysis",
			Steps: []app.PlanStepDraft{{
				Key: "discover", Title: "发现资产", CapabilityType: "ASSET_DISCOVERY",
			}},
		},
		request.Principal.TenantID, request.Principal.UserID,
		request.Release.AppID, request.Release.ID, request.Principal.TurnID, "sha256:query",
	)
	if err != nil {
		t.Fatal(err)
	}
	messages := []chat.Message{
		{Role: "system", Content: "trusted"},
		{Role: "user", Content: "分析"},
		{Role: "assistant", ToolCalls: []chat.ToolCall{{
			ID: "plan-call", Type: "function",
			Function: chat.FunctionCall{
				Name:      "cognitive_update_plan",
				Arguments: `{"expected_revision":0,"reason":"initial analysis","steps":[{"key":"discover","title":"发现资产","capability_type":"ASSET_DISCOVERY"}]}`,
			},
		}}},
		{Role: "tool", Name: "cognitive_update_plan", ToolCallID: "plan-call", Content: `{"plan_id":"plan-1"}`},
	}
	tool := &serviceTool{plan: plan}
	var saved *app.ModelContinuation
	model := &continuationModel{
		tool: tool,
		save: func(_ context.Context, c *app.ModelContinuation) error {
			saved = c
			return nil
		},
	}
	if err = model.checkpoint(context.Background(), messages); err != nil {
		t.Fatal(err)
	}
	if saved == nil || saved.Plan == nil || saved.Plan.ID != plan.ID ||
		saved.CallCount != 0 || saved.ExecutionID != "" {
		t.Fatalf("plan-only checkpoint was not persisted: %+v", saved)
	}
	if _, err = ContinuationMessages(*saved); err != nil {
		t.Fatalf("plan-only continuation rejected: %v", err)
	}
	ids, err := ContinuationExecutionCallIDs(*saved)
	if err != nil || len(ids) != 0 {
		t.Fatalf("plan-only continuation created execution ids: %v %v", ids, err)
	}
	if err = ValidateContinuationReceipts(*saved, nil); err != nil {
		t.Fatalf("plan-only continuation receipt validation failed: %v", err)
	}
}
