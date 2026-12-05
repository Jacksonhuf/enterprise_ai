package api_test

import (
	"encoding/json"
	"fmt"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
	"time"

	agentruntime "github.com/Tencent/WeKnora/internal/platform/adapters/runtime"
	app "github.com/Tencent/WeKnora/internal/platform/applications"
)

func TestPlanToolCreatesTurnBoundPlanAndReadOnlyEvidence(t *testing.T) {
	f := setup(t)
	t.Setenv("SSRF_WHITELIST", "127.0.0.1")
	t.Setenv("COGNARA_PLAN_MODEL_KEY", "local-plan-fixture")
	provider := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		var request struct {
			Messages []map[string]any `json:"messages"`
		}
		_ = json.NewDecoder(r.Body).Decode(&request)
		hasTool := false
		for _, message := range request.Messages {
			hasTool = hasTool || message["role"] == "tool"
		}
		var delta any
		finish := "stop"
		if !hasTool {
			finish = "tool_calls"
			delta = map[string]any{"tool_calls": []any{map[string]any{
				"index": 0, "id": "plan-provider-call", "type": "function",
				"function": map[string]string{
					"name": "cognitive_update_plan",
					"arguments": `{"expected_revision":0,"reason":"initial bounded analysis","steps":[` +
						`{"key":"discover","title":"发现订单资产","capability_type":"ASSET_DISCOVERY"},` +
						`{"key":"orders","title":"查询订单","capability_type":"RELATIONAL_SEMANTIC_QUERY","depends_on":["discover"]},` +
						`{"key":"graph","title":"查询订单链路","capability_type":"GRAPH_QUERY","depends_on":["orders"]},` +
						`{"key":"rule","title":"判断履约风险","capability_type":"BASIC_RULE","depends_on":["graph"]}]}`,
				},
			}}}
		} else {
			delta = map[string]string{"content": "已创建四步计划，等待执行。"}
		}
		raw, _ := json.Marshal(map[string]any{"choices": []any{map[string]any{
			"index": 0, "delta": delta, "finish_reason": finish,
		}}})
		w.Header().Set("Content-Type", "text/event-stream")
		fmt.Fprintf(w, "data: %s\n\ndata: [DONE]\n\n", raw)
	}))
	defer provider.Close()
	models, err := agentruntime.New([]agentruntime.ModelConfig{{
		ID: "plan-model", Name: "计划模型夹具", Model: "fixture",
		BaseURL: provider.URL + "/v1", APIKeyEnv: "COGNARA_PLAN_MODEL_KEY",
		HTTP: provider.Client(),
	}})
	if err != nil {
		t.Fatal(err)
	}
	f.server.Models = models
	if err := f.store.Update(func(st *app.State) error {
		a := st.Apps["channel-replenishment"]
		release, _ := app.Current(a)
		release.ID = "release-plan-fixture"
		release.Config.ModelPrompt.ModelID = "plan-model"
		release.Config.CapabilityRefs = app.CapabilityRefs{
			ToolNames: []string{
				"cognitive_update_plan", "cognitive_discover_assets",
				"cognitive_get_asset_context", "cognitive_execute_relational",
				"cognitive_execute", "cognitive_execute_task",
			},
		}
		a.Releases = append(a.Releases, release)
		a.CurrentReleaseID = &release.ID
		st.Apps[a.ID] = a
		return nil
	}); err != nil {
		t.Fatal(err)
	}
	sessionID := f.session()
	f.request("demo-user", "POST", "/api/v1/agent-chat/"+sessionID,
		map[string]string{"query": "分析订单履约风险"}, 200)
	detail := decode(t, f.request("demo-user", "GET", "/api/v1/sessions/"+sessionID, nil, 200))
	session := detail["session"].(map[string]any)
	messages := session["messages"].([]any)
	assistant := messages[len(messages)-1].(map[string]any)
	planID, _ := assistant["plan_id"].(string)
	if planID == "" || assistant["plan_revision"].(float64) != 1 {
		t.Fatalf("assistant plan projection missing: %v", assistant)
	}
	planResponse := decode(t, f.request(
		"demo-user", "GET", "/api/v1/sessions/"+sessionID+"/plans/"+planID, nil, 200,
	))
	plan := planResponse["plan"].(map[string]any)
	steps := plan["steps"].([]any)
	if plan["status"] != app.PlanStatusReady || len(steps) != 4 ||
		plan["turn_id"] == "" || plan["tenant_id"] != "42" {
		t.Fatalf("unexpected plan: %v", plan)
	}
	if steps[0].(map[string]any)["status"] != app.PlanStepReady ||
		steps[1].(map[string]any)["status"] != app.PlanStepPending {
		t.Fatalf("plan dependency statuses are wrong: %v", steps)
	}
	evidence := decode(t, f.request(
		"demo-user", "GET",
		"/api/v1/sessions/"+sessionID+"/plans/"+planID+"/evidence",
		nil, 200,
	))
	evidenceSteps := evidence["steps"].([]any)
	if evidence["plan_id"] != planID || evidence["plan_revision"].(float64) != 1 ||
		evidence["complete"] != false || len(evidenceSteps) != 4 {
		t.Fatalf("unexpected plan evidence aggregate: %v", evidence)
	}
	f.request("demo-outsider", "GET", "/api/v1/sessions/"+sessionID+"/plans/"+planID, nil, 404)
	f.request("demo-outsider", "GET", "/api/v1/sessions/"+sessionID+"/plans/"+planID+"/evidence", nil, 404)
}

func TestRecoveryMarksStartedPlanStepUncertain(t *testing.T) {
	f := setup(t)
	sessionID := f.session()
	const turnID = "turn-plan-uncertain"
	var planID string
	if err := f.store.Update(func(st *app.State) error {
		v := st.Sessions[sessionID]
		a := st.Apps[v.AppID]
		release, ok := app.Current(a)
		if !ok {
			t.Fatal("missing application release")
		}
		plan, err := app.BuildPlanRevision(
			nil,
			app.PlanRevisionDraft{
				ExpectedRevision: 0,
				Reason:           "uncertain recovery",
				Steps: []app.PlanStepDraft{
					{Key: "service", Title: "调用服务", CapabilityType: "SERVICE_EXECUTION"},
					{Key: "followup", Title: "解释结果", CapabilityType: "ASSET_CONTEXT", DependsOn: []string{"service"}},
				},
			},
			v.TenantID, v.OwnerID, v.AppID, release.ID, turnID, "sha256:query",
		)
		if err != nil {
			return err
		}
		plan.Steps[0].Status = app.PlanStepRunning
		plan.Steps[0].ToolCallID = "tool-uncertain"
		plan.Status = app.PlanStatusRunning
		v.ActiveTurnID = turnID
		v.ActivePlan = plan
		v.RunLeaseID = "chat_journal_v1_000000000000000000000000"
		v.RunLeaseUntil = time.Now().Add(-time.Minute).UnixMilli()
		v.PendingToolTurn = &app.PendingToolTurn{
			TurnID: turnID, ReleaseID: release.ID, AssistantMessageID: "assistant-uncertain",
			UserMessage: app.Message{
				ID: "user-uncertain", SessionID: sessionID, Role: "user",
				Content: "分析订单", Completed: true,
			},
			ReadOnlyEvidence: false,
			Calls: []app.ToolCallReceipt{{
				ID: "tool-uncertain", ToolName: "cognitive_call_service",
				Operation: "SERVICE_EXECUTION", IdempotencyKey: "tool-uncertain",
				RequestDigest: "sha256:" + strings.Repeat("a", 64),
				ResourceType:  "SERVICE", ResourceID: "replenishment-gap",
				State: "STARTED",
			}},
		}
		planID = plan.ID
		st.Sessions[sessionID] = v
		return nil
	}); err != nil {
		t.Fatal(err)
	}
	f.request("demo-user", "POST", "/api/v1/sessions/"+sessionID+"/recover", map[string]any{}, 409)
	plan := f.store.Read().Sessions[sessionID].ActivePlan
	if plan == nil || plan.ID != planID || plan.Status != app.PlanStatusPartial ||
		plan.Steps[0].Status != app.PlanStepUncertain ||
		plan.Steps[0].ErrorCode != "EXECUTION_UNCERTAIN" ||
		plan.Steps[1].Status != app.PlanStepSkipped {
		t.Fatalf("recovery did not persist uncertain plan state: %+v", plan)
	}
}
