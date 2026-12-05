package runtime

import (
	"context"
	"encoding/json"
	"fmt"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"

	"github.com/Tencent/WeKnora/internal/models/chat"
	app "github.com/Tencent/WeKnora/internal/platform/applications"
	"github.com/Tencent/WeKnora/internal/platform/connectors/cognitive"
	"github.com/Tencent/WeKnora/internal/platform/governance"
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
