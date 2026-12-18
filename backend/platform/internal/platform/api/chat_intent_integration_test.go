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
)

func configureIntentModel(t *testing.T, f *fixture) *atomic.Int32 {
	t.Helper()
	t.Setenv("SSRF_WHITELIST", "127.0.0.1")
	t.Setenv("COGNARA_INTENT_MODEL_KEY", "intent-protocol-key")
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
		lastUser, hasTool := "", false
		for _, message := range request.Messages {
			switch message["role"] {
			case "user":
				lastUser, _ = message["content"].(string)
			case "tool":
				hasTool = true
			}
		}
		delta := map[string]any{"content": "已根据上一轮执行证据回答。"}
		finish := "stop"
		switch lastUser {
		case "你好":
			delta["content"] = "你好，我可以协助查阅业务资料。"
		case "查一下补货缺口":
			delta["content"] = "请明确订单号和目标数量。"
		case "为什么会有快照？你查到了什么业务逻辑吗？是什么？":
		default:
			if !hasTool {
				args, _ := json.Marshal(map[string]any{
					"service_id": "replenishment-gap",
					"arguments":  map[string]any{"order_id": "SO1002", "target_quantity": 350},
				})
				delta = map[string]any{"tool_calls": []any{map[string]any{
					"index": 0, "id": "intent-service-call", "type": "function",
					"function": map[string]string{"name": "cognitive_call_service", "arguments": string(args)},
				}}}
				finish = "tool_calls"
			}
		}
		body, _ := json.Marshal(map[string]any{"choices": []any{map[string]any{
			"index": 0, "delta": delta, "finish_reason": finish,
		}}})
		w.Header().Set("Content-Type", "text/event-stream")
		fmt.Fprintf(w, "data: %s\n\ndata: [DONE]\n\n", body)
	}))
	t.Cleanup(provider.Close)
	models, err := agentruntime.New([]agentruntime.ModelConfig{{
		ID: "intent-model", Name: "意图协议夹具", Model: "fixture",
		BaseURL: provider.URL + "/v1", APIKeyEnv: "COGNARA_INTENT_MODEL_KEY", HTTP: provider.Client(),
	}})
	if err != nil {
		t.Fatal(err)
	}
	f.server.Models = models
	if err = f.store.Update(func(st *app.State) error {
		application := st.Apps["channel-replenishment"]
		release, _ := app.Current(application)
		release.ID = "intent-release"
		release.Config.ModelPrompt.ModelID = "intent-model"
		application.Releases = append(application.Releases, release)
		application.CurrentReleaseID = &release.ID
		st.Apps[application.ID] = application
		return nil
	}); err != nil {
		t.Fatal(err)
	}
	return calls
}

func TestChatIntentClarificationAndHistoricalEvidenceIsolation(t *testing.T) {
	f := setupDE(t)
	modelCalls := configureIntentModel(t, f)
	id := f.session()

	greeting := f.request("demo-user", "POST", "/api/v1/agent-chat/"+id, map[string]string{"query": "你好"}, 200)
	if !strings.Contains(string(greeting), "你好，我可以协助查阅业务资料。") {
		t.Fatalf("greeting failed: %s", greeting)
	}
	missing := f.request("demo-user", "POST", "/api/v1/agent-chat/"+id, map[string]string{"query": "查一下补货缺口"}, 200)
	if !strings.Contains(string(missing), "请明确订单号和目标数量") {
		t.Fatalf("missing input was not clarified: %s", missing)
	}
	if modelCalls.Load() != 2 {
		t.Fatalf("conversation and clarification must both reach the model: %d", modelCalls.Load())
	}

	f.request("demo-user", "POST", "/api/v1/agent-chat/"+id, map[string]string{"query": "查询 SO1002，目标数量350的补货缺口"}, 200)
	serviceTurn := f.store.Read().Sessions[id].Messages[len(f.store.Read().Sessions[id].Messages)-1]
	if len(serviceTurn.Resources) != 1 || serviceTurn.Resources[0].Type != "SERVICE" || serviceTurn.ExecutionID == "" {
		t.Fatalf("explicit business turn lost service evidence: %+v", serviceTurn)
	}

	beforeFollowUp := modelCalls.Load()
	f.request("demo-user", "POST", "/api/v1/agent-chat/"+id, map[string]string{"query": "为什么会有快照？你查到了什么业务逻辑吗？是什么？"}, 200)
	saved := f.store.Read().Sessions[id]
	followUp := saved.Messages[len(saved.Messages)-1]
	if followUp.Content != "已根据上一轮执行证据回答。" || len(followUp.HistoryResources) != 1 || followUp.HistoryResources[0] != serviceTurn.Resources[0] {
		t.Fatalf("follow-up lost model answer or history authorization: %+v", followUp)
	}
	if len(followUp.Resources) != 0 || followUp.ExecutionID != "" || followUp.Result != nil {
		t.Fatalf("historical evidence leaked into current answer: %+v", followUp)
	}
	if saved.ActiveTurnID != "" || saved.PendingToolTurn != nil || saved.PendingServiceTurn != nil {
		t.Fatalf("turn state was not cleared: %+v", saved)
	}
	if modelCalls.Load() != beforeFollowUp+1 {
		t.Fatalf("follow-up unexpectedly replayed tools: before=%d after=%d", beforeFollowUp, modelCalls.Load())
	}
}
