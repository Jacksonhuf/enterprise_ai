package api_test

import (
	"bytes"
	"crypto/sha256"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"net/http/httptest"
	"strings"
	"sync/atomic"
	"testing"

	agentruntime "github.com/Tencent/WeKnora/internal/platform/adapters/runtime"
	app "github.com/Tencent/WeKnora/internal/platform/applications"
)

func configureJournalModel(t *testing.T, f *fixture) *atomic.Int32 {
	return configureJournalModelAnswer(t, f, true)
}

func configureJournalModelAnswer(t *testing.T, f *fixture, giveFinal bool) *atomic.Int32 {
	t.Helper()
	t.Setenv("SSRF_WHITELIST", "127.0.0.1")
	t.Setenv("COGNARA_JOURNAL_MODEL_KEY", "journal-protocol-key")
	calls := &atomic.Int32{}
	provider := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		var request struct {
			Stream   bool             `json:"stream"`
			Messages []map[string]any `json:"messages"`
		}
		if err := json.NewDecoder(r.Body).Decode(&request); err != nil {
			t.Error(err)
			return
		}
		calls.Add(1)
		if !request.Stream {
			fmt.Fprint(w, `{"choices":[{"message":{"role":"assistant","content":"OK"},"finish_reason":"stop"}]}`)
			return
		}
		hasTool := false
		rejected := false
		for _, m := range request.Messages {
			if m["role"] == "tool" {
				hasTool = true
				content, _ := m["content"].(string)
				if strings.Contains(content, `"status":"REJECTED"`) {
					rejected = true
					if !strings.Contains(content, `"code":"INVALID_REQUEST"`) || strings.Contains(content, "unsupported order") {
						t.Errorf("model received unsafe or incomplete rejection: %s", content)
					}
				}
			}
		}
		var delta any
		finish := "stop"
		if hasTool {
			delta = map[string]string{"content": "已完成两次服务核查，请以服务结果和历史数据时点为准。"}
			if rejected {
				delta = map[string]string{"content": "工具没有提供这个订单的计算结果，请确认订单编号。"}
			}
			if !giveFinal {
				delta = map[string]string{}
			}
		} else {
			tools := []any{}
			for i, quantity := range []int{350, 360} {
				args, _ := json.Marshal(map[string]any{"service_id": "replenishment-gap", "arguments": map[string]any{"order_id": "SO1002", "target_quantity": quantity}})
				tools = append(tools, map[string]any{"index": i, "id": fmt.Sprintf("model-call-%d", i), "type": "function", "function": map[string]string{"name": "cognitive_call_service", "arguments": string(args)}})
			}
			delta = map[string]any{"tool_calls": tools}
			finish = "tool_calls"
		}
		body, _ := json.Marshal(map[string]any{"choices": []any{map[string]any{"index": 0, "delta": delta, "finish_reason": finish}}})
		w.Header().Set("Content-Type", "text/event-stream")
		fmt.Fprintf(w, "data: %s\n\ndata: [DONE]\n\n", body)
	}))
	t.Cleanup(provider.Close)
	models, err := agentruntime.New([]agentruntime.ModelConfig{{ID: "journal-model", Name: "日志协议夹具", Model: "fixture", BaseURL: provider.URL + "/v1", APIKeyEnv: "COGNARA_JOURNAL_MODEL_KEY", HTTP: provider.Client()}})
	if err != nil {
		t.Fatal(err)
	}
	f.server.Models = models
	if err = f.store.Update(func(st *app.State) error {
		a := st.Apps["channel-replenishment"]
		release, _ := app.Current(a)
		release.ID = "journal-release"
		release.Config.ModelPrompt.ModelID = "journal-model"
		a.Releases = append(a.Releases, release)
		a.CurrentReleaseID = &release.ID
		st.Apps[a.ID] = a
		return nil
	}); err != nil {
		t.Fatal(err)
	}
	return calls
}

type inspectModelJournal struct {
	t    *testing.T
	f    *fixture
	next http.RoundTripper
	seen atomic.Int32
}

type rejectServiceTransport struct {
	next   http.RoundTripper
	calls  atomic.Int32
	status int
	after  int32
}

func (x *rejectServiceTransport) RoundTrip(r *http.Request) (*http.Response, error) {
	if r.URL.Path != "/internal/v1/service-executions" {
		return x.next.RoundTrip(r)
	}
	if x.calls.Add(1) <= x.after {
		return x.next.RoundTrip(r)
	}
	return &http.Response{
		StatusCode: x.status,
		Header:     make(http.Header),
		Body:       io.NopCloser(strings.NewReader(`{"error":{"code":"INVALID_REQUEST","message":"unsupported order"}}`)),
		Request:    r,
	}, nil
}

func (x *inspectModelJournal) RoundTrip(r *http.Request) (*http.Response, error) {
	if r.URL.Path == "/internal/v1/service-executions" {
		raw, err := io.ReadAll(r.Body)
		if err != nil {
			return nil, err
		}
		r.Body = io.NopCloser(bytes.NewReader(raw))
		key := r.Header.Get("Idempotency-Key")
		digest := fmt.Sprintf("sha256:%x", sha256.Sum256(raw))
		found := false
		for _, session := range x.f.store.ReadOperational().Sessions {
			pending := session.PendingToolTurn
			if pending == nil {
				continue
			}
			for _, record := range pending.Calls {
				if record.IdempotencyKey == key {
					found = record.State == "STARTED" && record.RequestDigest == digest && record.Operation == "SERVICE_EXECUTION" && record.ResourceID == "replenishment-gap" && pending.TurnID == session.ActiveTurnID
				}
			}
		}
		if !found {
			x.t.Error("execution dispatched without durable request receipt")
		}
		x.seen.Add(1)
	}
	return x.next.RoundTrip(r)
}

func TestModelToolJournalBlocksUncertainRunAcrossReopen(t *testing.T) {
	for _, realDE := range []bool{false, true} {
		for _, sqlite := range []bool{false, true} {
			name := "mock-json"
			if realDE {
				name = "de-json"
			}
			if sqlite {
				name += "-sqlite"
			}
			t.Run(name, func(t *testing.T) {
				f, loss, restart := recoveryFixture(t, realDE, sqlite)
				models := configureJournalModel(t, f)
				inspector := &inspectModelJournal{t: t, f: f, next: f.client.HTTP.Transport}
				f.client.HTTP.Transport = inspector
				id := f.session()
				f.request("demo-user", "POST", "/api/v1/agent-chat/"+id, map[string]string{"query": "核查SO1002的两个需求量"}, 503)
				saved := f.store.Read().Sessions[id]
				pending := saved.PendingToolTurn
				if saved.ActiveTurnID == "" || pending == nil || len(pending.Calls) != 1 || pending.Calls[0].State != "UNCERTAIN" || len(saved.Messages) != 0 {
					t.Fatalf("missing uncertainty checkpoint: %+v", pending)
				}
				if loss.serviceCalls.Load() != 1 || inspector.seen.Load() != 1 {
					t.Fatal("model dispatched another call after uncertainty")
				}
				checkpoint, _ := json.Marshal(pending)
				if bytes.Contains(checkpoint, []byte("journal-protocol-key")) || bytes.Contains(checkpoint, []byte("target_quantity")) {
					t.Fatal("journal stores credential or raw tool arguments")
				}
				key := pending.Calls[0].IdempotencyKey
				modelCount := models.Load()
				usage := len(f.store.Read().Usage)
				restart()
				reloaded := f.store.Read().Sessions[id].PendingToolTurn
				if reloaded == nil || reloaded.Calls[0].IdempotencyKey != key {
					t.Fatal("journal lost on reopen")
				}
				view := f.request("demo-user", "GET", "/api/v1/sessions/"+id, nil, 200)
				if bytes.Contains(view, []byte("pending_tool_turn")) || bytes.Contains(view, []byte(key)) {
					t.Fatal("journal leaked to browser")
				}
				f.request("demo-outsider", "POST", "/api/v1/sessions/"+id+"/recover", map[string]any{}, 404)

				lookupPath := "/api/v1/sessions/" + id + "/tool-executions/lookup"
				f.request("demo-outsider", "POST", lookupPath, map[string]any{}, 404)
				f.request("demo-engineer", "POST", lookupPath, map[string]any{}, 404)
				f.request("demo-user", "POST", lookupPath, map[string]any{"idempotency_key": "forged"}, 400)
				for _, state := range []string{"COMPLETED", "COMPLETED", "UNKNOWN"} {
					loss.unknown.Store(state == "UNKNOWN")
					out := f.request("demo-user", "POST", lookupPath, map[string]any{}, 200)
					view := decode(t, out)
					calls := view["calls"].([]any)
					if len(calls) != 1 || calls[0].(map[string]any)["execution_state"] != state || view["reasoning_resumed"] != false || view["safe_to_resubmit_same_key"] != false {
						t.Fatalf("invalid lookup status: %s", out)
					}
					if bytes.Contains(out, []byte(key)) || bytes.Contains(out, []byte(pending.Calls[0].RequestDigest)) || bytes.Contains(out, []byte("service_result")) {
						t.Fatal("lookup exposed internal receipt or result")
					}
				}
				if loss.lookupCalls.Load() != 3 || f.store.Read().Sessions[id].ActiveTurnID != saved.ActiveTurnID || len(f.store.Read().Sessions[id].Messages) != 0 {
					t.Fatal("lookup mutated or unlocked model turn")
				}
				f.request("demo-user", "POST", "/api/v1/sessions/"+id+"/recover", map[string]any{}, 409)
				f.request("demo-user", "POST", "/api/v1/agent-chat/"+id, map[string]string{"query": "重新核查"}, 409)
				if models.Load() != modelCount || loss.serviceCalls.Load() != 1 || len(f.store.Read().Usage) != usage {
					t.Fatal("uncertain turn was re-executed")
				}
			})
		}
	}
}

func TestModelMultiToolJournalClearsOnlyWithCompletedMessage(t *testing.T) {
	f, loss, _ := recoveryFixture(t, false, false)
	loss.lose.Store(false)
	configureJournalModel(t, f)
	inspector := &inspectModelJournal{t: t, f: f, next: f.client.HTTP.Transport}
	f.client.HTTP.Transport = inspector
	id := f.session()
	response := f.request("demo-user", "POST", "/api/v1/agent-chat/"+id, map[string]string{"query": "核查SO1002的两个需求量"}, 200)
	if !strings.Contains(string(response), "execution_id") {
		t.Fatal("missing completed message")
	}
	session := f.store.Read().Sessions[id]
	if session.ActiveTurnID != "" || session.PendingToolTurn != nil || len(session.Messages) != 2 || inspector.seen.Load() != 2 || loss.serviceCalls.Load() != 2 {
		t.Fatalf("multi-tool turn not committed once: %+v", session)
	}
}

func TestModelTerminalServiceRejectionReturnsModelAnswerAndUnlocksSession(t *testing.T) {
	f, _, _ := recoveryFixture(t, false, true)
	modelCalls := configureJournalModel(t, f)
	reject := &rejectServiceTransport{next: f.client.HTTP.Transport, status: http.StatusBadRequest}
	f.client.HTTP.Transport = reject
	id := f.session()

	response := f.request("demo-user", "POST", "/api/v1/agent-chat/"+id, map[string]string{"query": "换 SO1003，目标数量 500"}, 200)
	if !bytes.Contains(response, []byte("工具没有提供这个订单的计算结果，请确认订单编号。")) || bytes.Contains(response, []byte("INVALID_REQUEST")) {
		t.Fatalf("model answer not returned to the user: %s", response)
	}
	saved := f.store.Read().Sessions[id]
	if saved.ActiveTurnID != "" || saved.PendingToolTurn != nil || saved.PendingServiceTurn != nil ||
		len(saved.Messages) != 2 || saved.Messages[1].Role != "assistant" ||
		saved.Messages[1].ExecutionID != "" || len(saved.Messages[1].ExecutionIDs) != 0 {
		t.Fatalf("rejected turn was not closed safely: %+v", saved)
	}
	if reject.calls.Load() != 2 || modelCalls.Load() != 2 {
		t.Fatalf("service calls=%d, model calls=%d", reject.calls.Load(), modelCalls.Load())
	}
	f.request("demo-user", "POST", "/api/v1/agent-chat/"+id, map[string]string{"query": "再次查询"}, 200)
	if reject.calls.Load() != 4 {
		t.Fatal("rejected turn permanently blocked the session")
	}
}

func TestModelRejectionWithoutFinalAnswerReturnsStatusOnly(t *testing.T) {
	f, _, _ := recoveryFixture(t, false, true)
	modelCalls := configureJournalModelAnswer(t, f, false)
	reject := &rejectServiceTransport{next: f.client.HTTP.Transport, status: http.StatusBadRequest}
	f.client.HTTP.Transport = reject
	id := f.session()
	out := f.request("demo-user", "POST", "/api/v1/agent-chat/"+id, map[string]string{"query": "换 SO1003，目标数量 500"}, 400)
	saved := f.store.Read().Sessions[id]
	if !bytes.Contains(out, []byte(`"TOOL_REJECTED"`)) || saved.ActiveTurnID != "" || saved.PendingToolTurn != nil || len(saved.Messages) != 0 || modelCalls.Load() != 2 || reject.calls.Load() != 2 {
		t.Fatalf("known rejection was not closed without assistant message: %s %+v", out, saved)
	}
}

func TestModelMixedRejectionAndSuccessCheckpointRecoversWithoutReplay(t *testing.T) {
	f, loss, _ := recoveryFixture(t, false, false)
	loss.lose.Store(false)
	modelCalls := configureJournalModelAnswer(t, f, false)
	reject := &rejectServiceTransport{next: f.client.HTTP.Transport, status: http.StatusBadRequest, after: 1}
	f.client.HTTP.Transport = reject
	id := f.session()
	f.request("demo-user", "POST", "/api/v1/agent-chat/"+id, map[string]string{"query": "查询两个订单数量"}, 503)
	saved := f.store.Read().Sessions[id]
	pending := saved.PendingToolTurn
	if saved.ActiveTurnID == "" || pending == nil || pending.Continuation == nil || pending.Continuation.ExecutionID == "" || len(pending.Calls) != 2 || pending.Calls[0].State != "RESPONSE_RECEIVED" || pending.Calls[1].State != "REJECTED" || len(saved.Messages) != 0 {
		t.Fatalf("mixed turn lost success evidence or its recovery boundary: %+v", saved)
	}
	// Repoint the same release model to a provider that gives a final answer.
	resumedCalls := configureJournalModel(t, f)
	out := f.request("demo-user", "POST", "/api/v1/sessions/"+id+"/recover", map[string]any{}, 200)
	saved = f.store.Read().Sessions[id]
	if !bytes.Contains(out, []byte(`"state":"COMPLETED"`)) || saved.ActiveTurnID != "" || saved.PendingToolTurn != nil || len(saved.Messages) != 2 || saved.Messages[1].ExecutionID != pending.Continuation.ExecutionID || reject.calls.Load() != 2 || modelCalls.Load() != 2 || resumedCalls.Load() != 1 {
		t.Fatalf("mixed turn did not recover exactly once from its checkpoint: %s %+v", out, saved)
	}
}

func TestModelRetryableServiceStatusRemainsUncertain(t *testing.T) {
	for _, status := range []int{408, 429, 503} {
		t.Run(fmt.Sprint(status), func(t *testing.T) {
			f, _, _ := recoveryFixture(t, false, false)
			modelCalls := configureJournalModel(t, f)
			reject := &rejectServiceTransport{next: f.client.HTTP.Transport, status: status}
			f.client.HTTP.Transport = reject
			id := f.session()
			f.request("demo-user", "POST", "/api/v1/agent-chat/"+id, map[string]string{"query": "查询订单"}, 503)
			saved := f.store.Read().Sessions[id]
			if saved.ActiveTurnID == "" || saved.PendingToolTurn == nil || len(saved.PendingToolTurn.Calls) != 1 || saved.PendingToolTurn.Calls[0].State != "UNCERTAIN" || len(saved.Messages) != 0 || modelCalls.Load() != 1 || reject.calls.Load() != 1 {
				t.Fatalf("ambiguous response released turn or advanced model: %+v", saved)
			}
		})
	}
}

func TestModelRejectedCheckpointRecoversAsFailureWithoutExecution(t *testing.T) {
	f, _, _ := recoveryFixture(t, false, false)
	id := f.session()
	user := app.Message{
		ID: app.ID("message"), SessionID: id, Role: "user", Content: "换 SO1003，目标数量 500",
		CreatedAt: app.Now(), Completed: true,
	}
	assistantID := app.ID("message")
	turn := app.ID("turn")
	recoveryRequest, _ := json.Marshal(map[string]any{
		"service_ref": map[string]string{"service_id": "replenishment-gap"},
		"arguments":   map[string]any{"order_id": "SO1003", "target_quantity": 500},
	})
	var releaseID string
	if err := f.store.Update(func(st *app.State) error {
		session := st.Sessions[id]
		application := st.Apps[session.AppID]
		release, ok := app.Current(application)
		if !ok {
			t.Fatal("missing application release")
		}
		releaseID = release.ID
		session.ActiveTurnID = turn
		session.PendingToolTurn = &app.PendingToolTurn{
			TurnID: turn, ReleaseID: releaseID, AssistantMessageID: assistantID, UserMessage: user,
			Calls: []app.ToolCallReceipt{{
				ID: "rejected-call", IdempotencyKey: "rejected-call",
				ToolName: "cognitive_call_service", Operation: "SERVICE_EXECUTION",
				RequestDigest: fmt.Sprintf("sha256:%x", sha256.Sum256(recoveryRequest)),
				ResourceType:  "SERVICE", ResourceID: "replenishment-gap",
				RecoveryRequest: recoveryRequest, State: "REJECTED",
				ResponseStatus: http.StatusBadRequest, ErrorCode: "INVALID_REQUEST",
			}},
		}
		st.Sessions[id] = session
		return nil
	}); err != nil {
		t.Fatal(err)
	}
	response := f.request("demo-user", "POST", "/api/v1/sessions/"+id+"/recover", map[string]any{}, 200)
	if !bytes.Contains(response, []byte(`"state":"FAILED"`)) || !bytes.Contains(response, []byte(`"reason":"TOOL_REJECTED"`)) {
		t.Fatalf("invalid recovery response: %s", response)
	}
	saved := f.store.Read().Sessions[id]
	if saved.ActiveTurnID != "" || saved.PendingToolTurn != nil || len(saved.Messages) != 0 || bytes.Contains(response, []byte(`"message_id"`)) {
		t.Fatalf("rejected checkpoint not closed: %+v", saved)
	}
}

func TestModelJournalStopKeepsUncertainTurn(t *testing.T) {
	f, loss, _ := recoveryFixture(t, false, false)
	loss.lose.Store(false)
	configureJournalModel(t, f)
	id := f.session()
	f.request("demo-user", "POST", "/api/v1/agent-chat/"+id, map[string]string{"query": "核查两个需求量"}, 200)
	previous := f.store.Read().Sessions[id].Messages[1].ID
	loss.lose.Store(true)
	f.request("demo-user", "POST", "/api/v1/agent-chat/"+id, map[string]string{"query": "再次核查"}, 503)
	f.request("demo-user", "POST", "/api/v1/sessions/"+id+"/stop", map[string]string{"message_id": previous}, 200)
	saved := f.store.Read().Sessions[id]
	if saved.ActiveTurnID == "" || saved.PendingToolTurn == nil {
		t.Fatal("stop released uncertain model turn")
	}
	f.request("demo-user", "POST", "/api/v1/agent-chat/"+id, map[string]string{"query": "重试"}, 409)
	if loss.serviceCalls.Load() != 3 {
		t.Fatal("stop caused another business execution")
	}
}
