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

func TestSeededAcceptanceAppUsesPublishedModelRuntime(t *testing.T) {
	f := setup(t)
	enableValidationMetricRoute(t, f)
	// Undo the fixture switch so this case exercises the published-model path.
	if err := f.store.Update(func(st *app.State) error {
		application := st.Apps["channel-replenishment"]
		application.Draft.ModelPrompt.ModelID = app.DefaultPublishedModelID
		for index := range application.Releases {
			application.Releases[index].Config.ModelPrompt.ModelID = app.DefaultPublishedModelID
		}
		st.Apps[application.ID] = application
		return nil
	}); err != nil {
		t.Fatal(err)
	}
	if got := f.store.Read().Apps["channel-replenishment"].Draft.ModelPrompt.ModelID; got != app.DefaultPublishedModelID {
		t.Fatalf("model_id=%q want %q", got, app.DefaultPublishedModelID)
	}

	t.Setenv("SSRF_WHITELIST", "127.0.0.1")
	t.Setenv("COGNARA_DEEPSEEK_API_KEY", "published-runtime-key")
	calls := &atomic.Int32{}
	provider := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		calls.Add(1)
		var request struct {
			Messages []map[string]any `json:"messages"`
			Tools    []any            `json:"tools"`
		}
		_ = json.NewDecoder(r.Body).Decode(&request)
		args, _ := json.Marshal(map[string]any{
			"asset_id": "chip-gap-metric",
			"parameters": map[string]any{
				"order_id":        "SO1002",
				"target_quantity": 350,
			},
		})
		finish := "tool_calls"
		delta := map[string]any{"tool_calls": []any{map[string]any{
			"index": 0, "id": "published-metric-call", "type": "function",
			"function": map[string]string{"name": "cognitive_execute", "arguments": string(args)},
		}}}
		for _, message := range request.Messages {
			if message["role"] == "tool" {
				delta = map[string]any{"content": "已根据指标执行结果说明物料缺口。"}
				finish = "stop"
				break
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
		ID: app.DefaultPublishedModelID, Name: "Published Runtime", Model: "deepseek-chat",
		BaseURL: provider.URL + "/v1", APIKeyEnv: "COGNARA_DEEPSEEK_API_KEY", HTTP: provider.Client(),
	}})
	if err != nil {
		t.Fatal(err)
	}
	f.server.Models = models

	id := f.session()
	raw := f.request("demo-user", "POST", "/api/v1/agent-chat/"+id, map[string]string{
		"query": "SO1002需求增加到350后，有多少物料缺口？",
	}, 200)
	if calls.Load() < 1 {
		t.Fatalf("published model runtime was not invoked; body=%s", raw)
	}
	if strings.Contains(string(raw), app.ValidationOnlyModelID) && !strings.Contains(string(raw), app.DefaultPublishedModelID) {
		t.Fatalf("response stayed on validation-only path: %s", raw)
	}
	answer := f.store.Read().Sessions[id].Messages[len(f.store.Read().Sessions[id].Messages)-1]
	if answer.Role != "assistant" || answer.ExecutionID == "" {
		t.Fatalf("expected model-organized execution evidence, got %+v body=%s", answer, raw)
	}
}
