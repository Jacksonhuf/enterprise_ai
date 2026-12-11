package api_test

import (
	"encoding/json"
	"fmt"
	"net/http"
	"net/http/httptest"
	"strings"
	"sync/atomic"
	"testing"

	agentruntime "github.com/Tencent/WeKnora/internal/platform/adapters/runtime"
	app "github.com/Tencent/WeKnora/internal/platform/applications"
	"github.com/Tencent/WeKnora/internal/platform/connectors/abc"
)

const integrationAssetID = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"

func configureAssetPlanModel(t *testing.T, f *fixture) *atomic.Int32 {
	t.Helper()
	t.Setenv("SSRF_WHITELIST", "127.0.0.1")
	t.Setenv("COGNARA_ASSET_PLAN_MODEL_KEY", "asset-plan-fixture")
	calls := &atomic.Int32{}
	provider := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		var request struct {
			Messages []map[string]any `json:"messages"`
		}
		if err := json.NewDecoder(r.Body).Decode(&request); err != nil {
			t.Error(err)
			return
		}
		calls.Add(1)
		toolCalls := 0
		for _, message := range request.Messages {
			if message["role"] == "tool" {
				toolCalls++
			}
		}
		var delta map[string]any
		finish := "tool_calls"
		switch toolCalls {
		case 0:
			delta = toolCall("plan-call", "cognitive_update_plan", map[string]any{
				"expected_revision": 0,
				"reason":            "A4_ASSET_AND_SERVICE_ANALYSIS",
				"steps": []map[string]any{
					{
						"key": "discover-step", "title": "发现补货缺口资产",
						"capability_type": "ASSET_DISCOVERY",
					},
					{
						"key": "context-step", "title": "读取正式资产上下文",
						"capability_type": "ASSET_CONTEXT", "asset_id": integrationAssetID,
						"depends_on": []string{"discover-step"},
					},
					{
						"key": "service-step", "title": "调用补货缺口服务",
						"capability_type": "SERVICE_EXECUTION",
						"depends_on":      []string{"context-step"},
					},
				},
			})
		case 1:
			delta = toolCall("discover-call", "cognitive_discover_assets", map[string]any{
				"query": "SO1002补货缺口", "domain": "supply", "limit": 5,
				"plan_step_key": "discover-step",
			})
		case 2:
			delta = toolCall("context-call", "cognitive_get_asset_context", map[string]any{
				"asset_id": integrationAssetID, "level": "STANDARD",
				"plan_step_key": "context-step",
			})
		case 3:
			delta = toolCall("service-call", "cognitive_call_service", map[string]any{
				"service_id":    "replenishment-gap",
				"plan_step_key": "service-step",
				"arguments":     map[string]any{"order_id": "SO1002", "target_quantity": 350},
			})
		default:
			delta = map[string]any{"content": "资产上下文、计划和服务执行均已完成。"}
			finish = "stop"
		}
		body, _ := json.Marshal(map[string]any{"choices": []any{map[string]any{
			"index": 0, "delta": delta, "finish_reason": finish,
		}}})
		w.Header().Set("Content-Type", "text/event-stream")
		fmt.Fprintf(w, "data: %s\n\ndata: [DONE]\n\n", body)
	}))
	t.Cleanup(provider.Close)
	models, err := agentruntime.New([]agentruntime.ModelConfig{{
		ID: "asset-plan-model", Name: "资产计划协议夹具", Model: "fixture",
		BaseURL: provider.URL + "/v1", APIKeyEnv: "COGNARA_ASSET_PLAN_MODEL_KEY", HTTP: provider.Client(),
	}})
	if err != nil {
		t.Fatal(err)
	}
	f.server.Models = models
	if err = f.store.Update(func(st *app.State) error {
		application := st.Apps["channel-replenishment"]
		release, _ := app.Current(application)
		release.ID = "asset-plan-release"
		release.Config.ModelPrompt.ModelID = "asset-plan-model"
		application.Releases = append(application.Releases, release)
		application.CurrentReleaseID = &release.ID
		st.Apps[application.ID] = application
		// G1 remains authoritative for the exact A4 asset returned by discovery.
		// Provisioning the context grant also permits discovery for compatibility;
		// the runtime still records both actions separately.
		st.Grants = append(st.Grants, app.Grant{
			ID: "grant-asset-plan-context", TenantID: "42", SubjectType: "APPLICATION",
			SubjectID: application.ID, ResourceType: "ASSET", ResourceID: integrationAssetID,
			Action: "asset.context.read", Scope: "east", Active: true,
		})
		return nil
	}); err != nil {
		t.Fatal(err)
	}
	return calls
}

func toolCall(id, name string, arguments any) map[string]any {
	raw, _ := json.Marshal(arguments)
	return map[string]any{"tool_calls": []any{map[string]any{
		"index": 0, "id": id, "type": "function",
		"function": map[string]string{"name": name, "arguments": string(raw)},
	}}}
}

func TestChatRunsDiscoverContextPlanServiceAndEvidence(t *testing.T) {
	f := setupDE(t)
	configureAssetPlanModel(t, f)
	var discoverCalls, bundleCalls atomic.Int32
	a4 := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		switch r.URL.Path {
		case "/api/a4/assets":
			discoverCalls.Add(1)
			_ = json.NewEncoder(w).Encode(map[string]any{
				"items": []map[string]any{{
					"asset_id": integrationAssetID, "kind": "B1_MODEL",
					"name": "渠道补货缺口指标", "status": "EFFECTIVE", "lifecycle_revision": 1,
				}},
				"status": "MATCHES", "completeness": "COMPLETE",
			})
		case "/api/a4/context-bundle":
			bundleCalls.Add(1)
			_ = json.NewEncoder(w).Encode(map[string]any{
				"contract_revision": abc.ContextBundleContractRevision,
				"status":            "OK",
				"view":              "CONSUMER",
				"level":             "STANDARD",
				"primary": []map[string]any{{
					"asset_id": integrationAssetID,
					"exact": map[string]any{
						"version": "v1.1", "digest": strings.Repeat("a", 64), "activation_revision": 1,
					},
				}},
				"contents": []map[string]any{{
					"reference":  map[string]any{"asset_id": integrationAssetID},
					"asset_kind": "B1_METRIC",
					"content":    map[string]any{"definition": "SO1002补货缺口指标"},
					"source":     "A4",
					"label":      "补货缺口",
				}},
				"completeness": "COMPLETE", "limits": []string{}, "warnings": []string{},
			})
		default:
			http.NotFound(w, r)
		}
	}))
	defer a4.Close()
	f.server.CatalogMode = "abc"
	f.server.ABCBaseURL = a4.URL
	f.server.CatalogSource = "ABC_A4"
	id := f.session()
	f.request("demo-user", "POST", "/api/v1/agent-chat/"+id, map[string]string{
		"query": "查询 SO1002 补货缺口资产，目标数量 350，读取上下文，制定计划并调用补货服务",
	}, 200)

	saved := f.store.Read().Sessions[id]
	answer := saved.Messages[len(saved.Messages)-1]
	if discoverCalls.Load() != 1 || bundleCalls.Load() != 1 {
		t.Fatalf("A4 calls discover=%d bundle=%d", discoverCalls.Load(), bundleCalls.Load())
	}
	if answer.PlanID == "" || answer.PlanRevision == 0 || answer.ExecutionID == "" || len(answer.Resources) < 3 {
		t.Fatalf("incomplete answer evidence: %+v", answer)
	}
	if saved.ActivePlan == nil || saved.ActivePlan.ID != answer.PlanID || len(saved.ActivePlan.Steps) != 3 {
		t.Fatalf("incomplete plan: %+v", saved.ActivePlan)
	}
	for _, step := range saved.ActivePlan.Steps {
		if step.Status != app.PlanStepSucceeded || step.ExecutionID == "" && step.CapabilityType == "SERVICE_EXECUTION" ||
			step.EvidenceRef == "" && step.CapabilityType == "SERVICE_EXECUTION" || step.ResultDigest == "" {
			t.Fatalf("plan step lacks verified outcome: %+v", step)
		}
	}
	resourceKey := map[string]bool{}
	for _, resource := range answer.Resources {
		resourceKey[resource.Type+":"+resource.Action] = true
	}
	for _, key := range []string{
		"ASSET:asset.discover",
		"ASSET:asset.context.read",
		"SERVICE:service.invoke",
	} {
		if !resourceKey[key] {
			t.Fatalf("missing resource %s: %+v", key, answer.Resources)
		}
	}
	evidence := f.request("demo-user", "GET", "/api/v1/sessions/"+id+"/plans/"+answer.PlanID+"/evidence", nil, 200)
	view := decode(t, evidence)
	if view["complete"] != true {
		t.Fatalf("plan evidence incomplete: %s", evidence)
	}
}
