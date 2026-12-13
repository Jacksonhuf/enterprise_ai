package runtime

import (
	"context"
	"encoding/json"
	"fmt"

	app "github.com/Tencent/WeKnora/internal/platform/applications"
	"github.com/Tencent/WeKnora/internal/platform/connectors/abc"
	"github.com/Tencent/WeKnora/internal/platform/connectors/cognitive"
	"github.com/Tencent/WeKnora/internal/platform/governance"
	"github.com/Tencent/WeKnora/internal/platform/llm/chat"
	"net/http"
	"net/http/httptest"
	"strings"
	"sync/atomic"
	"testing"
)

func fixtureModel(t *testing.T, toolArgs string) (*Registry, *atomic.Int32) {
	t.Helper()
	t.Setenv("COGNARA_TEST_MODEL_KEY", "local-protocol-fixture-key")
	t.Setenv("SSRF_WHITELIST", "127.0.0.1")
	calls := &atomic.Int32{}
	host := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path != "/v1/chat/completions" || r.Header.Get("Authorization") != "Bearer local-protocol-fixture-key" {
			t.Errorf("bad protocol or auth")
		}
		var req struct {
			Stream   bool             `json:"stream"`
			Tools    []any            `json:"tools"`
			Messages []map[string]any `json:"messages"`
		}
		json.NewDecoder(r.Body).Decode(&req)
		calls.Add(1)
		if !req.Stream {
			w.Header().Set("Content-Type", "application/json")
			fmt.Fprint(w, `{"choices":[{"message":{"role":"assistant","content":"OK"},"finish_reason":"stop"}]}`)
			return
		}
		w.Header().Set("Content-Type", "text/event-stream")
		hasResult := false
		for _, m := range req.Messages {
			if m["role"] == "tool" {
				hasResult = true
			}
		}
		var chunk any
		if !hasResult {
			wantTools := map[string]bool{
				"cognitive_execute":           true,
				"cognitive_call_service":      true,
				"cognitive_discover_assets":   true,
				"cognitive_get_asset_context": true,
				"cognitive_update_plan":       true,
			}
			if len(req.Tools) != len(wantTools) {
				t.Errorf("expected the five selected controlled tools, got %d", len(req.Tools))
			}
			for _, raw := range req.Tools {
				tool, _ := raw.(map[string]any)
				function, _ := tool["function"].(map[string]any)
				name, _ := function["name"].(string)
				if !wantTools[name] {
					t.Errorf("unexpected controlled tool %q", name)
				}
				params, _ := function["parameters"].(map[string]any)
				if len(params) == 0 {
					t.Errorf("controlled tool %q missing parameters schema", name)
				}
				delete(wantTools, name)
			}
			if len(wantTools) != 0 {
				t.Errorf("missing controlled tools: %v", wantTools)
			}
			chunk = map[string]any{"choices": []any{map[string]any{"index": 0, "delta": map[string]any{"tool_calls": []any{map[string]any{"index": 0, "id": "provider-call", "type": "function", "function": map[string]any{"name": "cognitive_call_service", "arguments": toolArgs}}}}, "finish_reason": "tool_calls"}}}
		} else {
			chunk = map[string]any{"choices": []any{map[string]any{"index": 0, "delta": map[string]string{"content": "芯片原始缺口为276.6，需核对历史时点，不承诺交期。"}, "finish_reason": "stop"}}}
		}
		b, _ := json.Marshal(chunk)
		fmt.Fprintf(w, "data: %s\n\ndata: [DONE]\n\n", b)
	}))
	t.Cleanup(host.Close)
	models, e := New([]ModelConfig{{ID: "fixture-model", Name: "协议验证模型", Model: "fixture", BaseURL: host.URL + "/v1", APIKeyEnv: "COGNARA_TEST_MODEL_KEY", HTTP: host.Client()}})
	if e != nil {
		t.Fatal(e)
	}
	return models, calls
}
func runtimeRequest(t *testing.T) Request {
	st, e := app.Open("")
	if e != nil {
		t.Fatal(e)
	}
	rel, _ := app.Current(st.Read().Apps["channel-replenishment"])
	rel.Config.ModelPrompt.ModelID = "fixture-model"
	p, _ := governance.DemoIdentity("demo-user")
	p.ApplicationID = rel.AppID
	p.ReleaseID = rel.ID
	p.TurnID = "turn-test"
	p.Purpose = "application_turn"
	return Request{Principal: p, Release: rel, Session: app.Session{ID: "session-test"}, MessageID: "message-test", Query: "SO1002需求增加到350"}
}
func TestReusedEngineCallsControlledService(t *testing.T) {
	models, calls := fixtureModel(t, `{"service_id":"replenishment-gap","arguments":{"order_id":"SO1002","target_quantity":350}}`)
	var serviceCalls atomic.Int32
	host := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		serviceCalls.Add(1)
		if r.URL.Path != "/internal/v1/service-executions" || r.Header.Get("Idempotency-Key") == "" || r.Header.Get("X-Delegation-Token") == "" {
			t.Error("missing contract binding")
		}
		var input map[string]any
		json.NewDecoder(r.Body).Decode(&input)
		ref := input["service_ref"].(map[string]any)
		if ref["version"] != "v1.1" {
			t.Error("version not server-bound")
		}
		w.Header().Set("Content-Type", "application/json")
		fmt.Fprint(w, `{"status":"SUCCESS","result":{"summary":"原始缺口276.6"},"step_executions":[{"execution_id":"execution-test"}]}`)
	}))
	defer host.Close()
	engine := &Engine{Models: models, Client: &cognitive.Client{BaseURL: host.URL, ServiceToken: "fixture", SigningKey: []byte("fixture-key")}, Authorize: func(governance.Principal, string, string, string) bool { return true }}
	out, e := engine.Run(context.Background(), runtimeRequest(t))
	if e != nil {
		t.Fatal(e)
	}
	if calls.Load() != 2 || serviceCalls.Load() != 1 || out.ExecutionID != "execution-test" || !strings.Contains(out.Content, "276.6") {
		t.Fatalf("engine did not complete model/tool/model loop: %+v", out)
	}
	if e = models.Test(context.Background(), "fixture-model"); e != nil {
		t.Fatal(e)
	}
	if models.List()[1].Status != "VERIFIED" {
		t.Fatal("connection test not recorded")
	}

	request := runtimeRequest(t)
	request.Release.Config.ModelPrompt.ModelID = "weknora:fixture-chat"
	engine.Models = nil
	engine.ResolveHostModel = func(_ context.Context, id string) (chat.Chat, error) {
		if id != "weknora:fixture-chat" {
			t.Fatalf("expected the model ID from the release, got %q", id)
		}
		return models.Client("fixture-model")
	}
	calls.Store(0)
	serviceCalls.Store(0)
	out, e = engine.Run(context.Background(), request)
	if e != nil || calls.Load() != 2 || serviceCalls.Load() != 1 || out.ExecutionID != "execution-test" {
		t.Fatalf("host model did not complete the controlled loop: %+v, %v", out, e)
	}
}

func TestEnginePreservesExecutionIDsAcrossMultipleControlledCalls(t *testing.T) {
	t.Setenv("COGNARA_TEST_MODEL_KEY", "local-protocol-fixture-key")
	t.Setenv("SSRF_WHITELIST", "127.0.0.1")
	var modelCalls atomic.Int32
	modelHost := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		var req struct {
			Messages []map[string]any `json:"messages"`
		}
		_ = json.NewDecoder(r.Body).Decode(&req)
		modelCalls.Add(1)
		toolResults := 0
		for _, message := range req.Messages {
			if message["role"] == "tool" {
				toolResults++
			}
		}
		w.Header().Set("Content-Type", "text/event-stream")
		if toolResults < 2 {
			chunk := map[string]any{"choices": []any{map[string]any{
				"index": 0,
				"delta": map[string]any{"tool_calls": []any{
					map[string]any{"index": 0, "id": "multi-call-1", "type": "function", "function": map[string]any{"name": "cognitive_call_service", "arguments": `{"service_id":"replenishment-gap","arguments":{"order_id":"SO1002","target_quantity":350}}`}},
					map[string]any{"index": 1, "id": "multi-call-2", "type": "function", "function": map[string]any{"name": "cognitive_call_service", "arguments": `{"service_id":"replenishment-gap","arguments":{"order_id":"SO1002","target_quantity":360}}`}},
				}},
				"finish_reason": "tool_calls",
			}}}
			data, _ := json.Marshal(chunk)
			fmt.Fprintf(w, "data: %s\n\ndata: [DONE]\n\n", data)
			return
		}
		fmt.Fprint(w, "data: {\"choices\":[{\"index\":0,\"delta\":{\"content\":\"两次缺口计算均已完成。\"},\"finish_reason\":\"stop\"}]}\n\ndata: [DONE]\n\n")
	}))
	defer modelHost.Close()
	models, err := New([]ModelConfig{{ID: "fixture-model", Name: "fixture", Model: "fixture", BaseURL: modelHost.URL + "/v1", APIKeyEnv: "COGNARA_TEST_MODEL_KEY", HTTP: modelHost.Client()}})
	if err != nil {
		t.Fatal(err)
	}

	var serviceCalls atomic.Int32
	serviceHost := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		call := serviceCalls.Add(1)
		w.Header().Set("Content-Type", "application/json")
		fmt.Fprintf(w, `{"status":"SUCCESS","result":{"summary":"缺口"},"step_executions":[{"execution_id":"exec-%d-a"},{"execution_id":"exec-%d-b"}]}`, call, call)
	}))
	defer serviceHost.Close()
	engine := &Engine{
		Models:    models,
		Client:    &cognitive.Client{BaseURL: serviceHost.URL, ServiceToken: "fixture", SigningKey: []byte("fixture-key")},
		Authorize: func(governance.Principal, string, string, string) bool { return true },
	}
	result, err := engine.Run(context.Background(), runtimeRequest(t))
	if err != nil {
		t.Fatal(err)
	}
	if modelCalls.Load() != 2 || serviceCalls.Load() != 2 {
		t.Fatalf("calls=%d service_calls=%d", modelCalls.Load(), serviceCalls.Load())
	}
	primaryFound := false
	if len(result.ExecutionIDs) != 4 {
		t.Fatalf("execution projection lost controlled calls: %+v", result)
	}
	want := map[string]bool{"exec-1-a": true, "exec-1-b": true, "exec-2-a": true, "exec-2-b": true}
	for _, executionID := range result.ExecutionIDs {
		if executionID == result.ExecutionID {
			primaryFound = true
		}
		delete(want, executionID)
	}
	if len(want) != 0 || !primaryFound {
		t.Fatalf("missing execution IDs: %v in %v", want, result.ExecutionIDs)
	}
}

func TestUnselectedServiceAndIdentityInjectionNeverDispatch(t *testing.T) {
	for _, args := range []string{`{"service_id":"unselected","arguments":{"order_id":"SO1002","target_quantity":350}}`, `{"service_id":"replenishment-gap","tenant_id":"other","arguments":{"order_id":"SO1002","target_quantity":350}}`} {
		models, _ := fixtureModel(t, args)
		engine := &Engine{Models: models, Client: &cognitive.Client{BaseURL: "http://127.0.0.1:1", ServiceToken: "fixture-service", SigningKey: []byte("fixture-key")}, Authorize: func(governance.Principal, string, string, string) bool { return true }}
		out, e := engine.Run(context.Background(), runtimeRequest(t))
		if e == nil && (out.ExecutionID != "" || len(out.ServiceResult) != 0) {
			t.Fatalf("unsafe tool call accepted: %+v", out)
		}
		if e == nil && !strings.Contains(out.Content, "尚不能生成业务结论") {
			t.Fatalf("unsafe call should not yield a verified business answer: %+v", out)
		}
	}
}

func TestSoftRejectedWriteToolAllowsModelRetry(t *testing.T) {
	t.Setenv("COGNARA_TEST_MODEL_KEY", "local-protocol-fixture-key")
	t.Setenv("SSRF_WHITELIST", "127.0.0.1")
	var modelCalls atomic.Int32
	modelHost := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		var req struct {
			Messages []map[string]any `json:"messages"`
		}
		_ = json.NewDecoder(r.Body).Decode(&req)
		modelCalls.Add(1)
		toolResults := 0
		for _, message := range req.Messages {
			if message["role"] == "tool" {
				toolResults++
			}
		}
		w.Header().Set("Content-Type", "text/event-stream")
		args := `{"service_id":"unselected","arguments":{"order_id":"SO1002","target_quantity":350}}`
		if toolResults >= 1 {
			args = `{"service_id":"replenishment-gap","arguments":{"order_id":"SO1002","target_quantity":350}}`
		}
		if toolResults < 2 {
			chunk := map[string]any{"choices": []any{map[string]any{
				"index": 0,
				"delta": map[string]any{"tool_calls": []any{map[string]any{
					"index": 0, "id": fmt.Sprintf("retry-call-%d", toolResults+1), "type": "function",
					"function": map[string]any{"name": "cognitive_call_service", "arguments": args},
				}}},
				"finish_reason": "tool_calls",
			}}}
			data, _ := json.Marshal(chunk)
			fmt.Fprintf(w, "data: %s\n\ndata: [DONE]\n\n", data)
			return
		}
		fmt.Fprint(w, "data: {\"choices\":[{\"index\":0,\"delta\":{\"content\":\"已按授权服务完成缺口核对。\"},\"finish_reason\":\"stop\"}]}\n\ndata: [DONE]\n\n")
	}))
	defer modelHost.Close()
	models, err := New([]ModelConfig{{ID: "fixture-model", Name: "fixture", Model: "fixture", BaseURL: modelHost.URL + "/v1", APIKeyEnv: "COGNARA_TEST_MODEL_KEY", HTTP: modelHost.Client()}})
	if err != nil {
		t.Fatal(err)
	}
	var serviceCalls atomic.Int32
	serviceHost := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		serviceCalls.Add(1)
		w.Header().Set("Content-Type", "application/json")
		fmt.Fprint(w, `{"status":"SUCCESS","result":{"summary":"原始缺口276.6"},"step_executions":[{"execution_id":"execution-retry"}]}`)
	}))
	defer serviceHost.Close()
	engine := &Engine{
		Models:    models,
		Client:    &cognitive.Client{BaseURL: serviceHost.URL, ServiceToken: "fixture", SigningKey: []byte("fixture-key")},
		Authorize: func(governance.Principal, string, string, string) bool { return true },
	}
	out, err := engine.Run(context.Background(), runtimeRequest(t))
	if err != nil {
		t.Fatal(err)
	}
	if modelCalls.Load() != 3 || serviceCalls.Load() != 1 || out.ExecutionID != "execution-retry" {
		t.Fatalf("soft reject did not allow a successful retry: model=%d service=%d out=%+v", modelCalls.Load(), serviceCalls.Load(), out)
	}
}
func TestRegistryNoCredentialLeakAndDefaultDeny(t *testing.T) {
	models, _ := fixtureModel(t, "")
	b, _ := json.Marshal(models.List())
	if strings.Contains(string(b), "local-protocol-fixture-key") {
		t.Fatal("credential leaked")
	}
	if _, e := models.Client("unknown"); e == nil {
		t.Fatal("unknown model accepted")
	}
	t.Setenv("COGNARA_TEST_MODEL_KEY", "")
	if _, e := models.Client("fixture-model"); e == nil {
		t.Fatal("missing credential accepted")
	}
	if models.List()[1].Status != "MISSING_CREDENTIAL" {
		t.Fatal("missing credential not visible")
	}
	if _, e := New([]ModelConfig{{ID: "invalid", Name: "bad", Model: "bad", BaseURL: "https://user:password@example.com", APIKeyEnv: "KEY"}}); e == nil {
		t.Fatal("embedded credential URL accepted")
	}
}

func TestModelAnswerWithoutVerifiedExecutionRejected(t *testing.T) {
	t.Setenv("COGNARA_TEST_MODEL_KEY", "local-protocol-fixture-key")
	t.Setenv("SSRF_WHITELIST", "127.0.0.1")
	host := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "text/event-stream")
		fmt.Fprint(w, "data: {\"choices\":[{\"index\":0,\"delta\":{\"content\":\"芯片缺口为0，可以直接承诺交期\"},\"finish_reason\":\"stop\"}]}\n\ndata: [DONE]\n\n")
	}))
	defer host.Close()
	models, err := New([]ModelConfig{{ID: "fixture-model", Name: "fixture", Model: "fixture", BaseURL: host.URL + "/v1", APIKeyEnv: "COGNARA_TEST_MODEL_KEY", HTTP: host.Client()}})
	if err != nil {
		t.Fatal(err)
	}
	engine := &Engine{Models: models}
	result, err := engine.Run(context.Background(), runtimeRequest(t))
	if err != nil || !strings.Contains(result.Content, "尚不能生成业务结论") || strings.Contains(result.Content, "缺口为0") || len(result.ServiceResult) != 0 {
		t.Fatalf("unsupported model conclusion accepted: %+v %v", result, err)
	}
}

func TestContextOnlyToolCanProduceVerifiedAnswer(t *testing.T) {
	t.Setenv("COGNARA_TEST_MODEL_KEY", "local-protocol-fixture-key")
	t.Setenv("SSRF_WHITELIST", "127.0.0.1")
	modelHost := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		var req struct {
			Messages []map[string]any `json:"messages"`
		}
		_ = json.NewDecoder(r.Body).Decode(&req)
		hasResult := false
		for _, message := range req.Messages {
			hasResult = hasResult || message["role"] == "tool"
		}
		w.Header().Set("Content-Type", "text/event-stream")
		if !hasResult {
			fmt.Fprint(w, "data: {\"choices\":[{\"index\":0,\"delta\":{\"tool_calls\":[{\"index\":0,\"id\":\"context-call\",\"type\":\"function\",\"function\":{\"name\":\"cognitive_get_asset_context\",\"arguments\":\"{\\\"asset_id\\\":\\\"inventory-policy\\\"}\"}}]},\"finish_reason\":\"tool_calls\"}]}\n\ndata: [DONE]\n\n")
			return
		}
		fmt.Fprint(w, "data: {\"choices\":[{\"index\":0,\"delta\":{\"content\":\"资产为渠道库存管理制度。\"},\"finish_reason\":\"stop\"}]}\n\ndata: [DONE]\n\n")
	}))
	defer modelHost.Close()
	models, err := New([]ModelConfig{{ID: "fixture-model", Name: "fixture", Model: "fixture", BaseURL: modelHost.URL + "/v1", APIKeyEnv: "COGNARA_TEST_MODEL_KEY", HTTP: modelHost.Client()}})
	if err != nil {
		t.Fatal(err)
	}
	a4Host := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path != "/api/a4/context-bundle" {
			t.Errorf("unexpected path %s", r.URL.Path)
		}
		w.Header().Set("Content-Type", "application/json")
		fmt.Fprint(w, `{"contract_revision":"a4.context-bundle.consumer.v1","status":"OK","view":"CONSUMER","level":"STANDARD","observed_at":"2026-12-13T00:00:00Z","depth":1,"primary":[{"asset_id":"inventory-policy","exact":{"version":"v1","digest":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","activation_revision":1}}],"contents":[{"reference":{"asset_id":"inventory-policy"},"label":"渠道库存管理制度","asset_kind":"B3_METHOD","source":"B3","content":{"name":"渠道库存管理制度"}}],"relations":[],"followup":[],"completeness":"COMPLETE","limits":[],"truncated":false,"warnings":[]}`)
	}))
	defer a4Host.Close()
	request := runtimeRequest(t)
	request.Release.Config.CapabilityRefs.AssetRefs = []app.AssetRef{{AssetID: "inventory-policy"}}
	request.Release.Config.CapabilityRefs.ToolNames = []string{"cognitive_get_asset_context"}
	engine := &Engine{
		Models:    models,
		Client:    &cognitive.Client{BaseURL: "http://127.0.0.1:1", ServiceToken: "fixture", SigningKey: []byte("fixture-key")},
		ABC:       &abc.Client{BaseURL: a4Host.URL},
		Authorize: func(governance.Principal, string, string, string) bool { return true },
	}
	result, err := engine.Run(context.Background(), request)
	if err != nil || !strings.Contains(result.Content, "渠道库存管理制度") || result.ExecutionID != "" || len(result.CheckedResources) != 1 {
		t.Fatalf("context-only answer rejected: %+v %v", result, err)
	}
}
