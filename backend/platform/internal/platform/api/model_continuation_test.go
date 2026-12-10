package api_test

import (
	"bytes"
	"encoding/json"
	"fmt"
	"net/http"
	"net/http/httptest"
	"path/filepath"
	"strings"
	"sync/atomic"
	"testing"

	agentruntime "github.com/Tencent/WeKnora/internal/platform/adapters/runtime"
	app "github.com/Tencent/WeKnora/internal/platform/applications"
)

type continuationProvider struct {
	allowOriginalTools             atomic.Bool
	blockInitial                   atomic.Bool
	initialEntered, initialRelease chan struct{}
	fail, moreTools, block         atomic.Bool
	moreToolsLimit                 atomic.Int32
	extraToolRounds                atomic.Int32
	calls, explanations            atomic.Int32
	forbidden                      atomic.Int32
	entered, release               chan struct{}
	releaseSecond                  chan struct{}
}

func TestModelContinuationRechecksStateAfterInference(t *testing.T) {
	for _, mode := range []string{"revoke", "changed"} {
		t.Run(mode, func(t *testing.T) {
			f, loss, p, id, _ := continuationFixture(t, false, false)
			p.fail.Store(false)
			p.block.Store(true)
			released := false
			defer func() {
				if !released {
					close(p.release)
				}
			}()
			result := make(chan int, 1)
			go func() {
				req, _ := http.NewRequest("POST", f.host.URL+"/api/v1/sessions/"+id+"/recover", strings.NewReader("{}"))
				req.Header.Set("Authorization", "Bearer demo-user")
				req.Header.Set("Content-Type", "application/json")
				res, err := http.DefaultClient.Do(req)
				if err != nil {
					result <- 0
					return
				}
				defer res.Body.Close()
				result <- res.StatusCode
			}()
			<-p.entered
			f.request("demo-user", "POST", "/api/v1/sessions/"+id+"/recover", map[string]any{}, 409)
			if err := f.store.Update(func(st *app.State) error {
				if mode == "revoke" {
					for i, g := range st.Grants {
						if g.Action == "service.invoke" {
							st.Grants[i].Active = false
						}
					}
				} else {
					v := st.Sessions[id]
					v.PendingToolTurn.Continuation = nil
					st.Sessions[id] = v
				}
				return nil
			}); err != nil {
				t.Fatal(err)
			}
			close(p.release)
			released = true
			want := 403
			if mode == "changed" {
				want = 409
			}
			if got := <-result; got != want {
				t.Fatalf("resume status=%d want%d", got, want)
			}
			if len(f.store.Read().Sessions[id].Messages) != 0 || loss.serviceCalls.Load() != 1 {
				t.Fatal("stale continuation committed or dispatched business")
			}
		})
	}
}

func configureContinuationModel(t *testing.T, f *fixture) *continuationProvider {
	t.Helper()
	t.Setenv("SSRF_WHITELIST", "127.0.0.1")
	t.Setenv("BOUNDED_MODEL_KEY", "bounded-protocol-only-key")
	p := &continuationProvider{entered: make(chan struct{}, 1), release: make(chan struct{}), initialEntered: make(chan struct{}, 1), initialRelease: make(chan struct{})}
	p.allowOriginalTools.Store(true)
	p.fail.Store(true)
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		var req struct {
			Messages   []map[string]any `json:"messages"`
			Tools      []any            `json:"tools"`
			ToolChoice string           `json:"tool_choice"`
		}
		if err := json.NewDecoder(r.Body).Decode(&req); err != nil {
			w.WriteHeader(400)
			return
		}
		p.calls.Add(1)
		hasTool := false
		for _, m := range req.Messages {
			if content, ok := m["content"].(string); ok && strings.Contains(content, "LEGACY_PRIVATE_DO_NOT_RESEND") {
				p.forbidden.Add(1)
			}
			if m["role"] == "tool" {
				hasTool = true
			}
		}
		if !hasTool && p.blockInitial.Load() {
			p.initialEntered <- struct{}{}
			select {
			case <-p.initialRelease:
			case <-r.Context().Done():
				return
			}
		}
		if hasTool && p.fail.Load() {
			w.WriteHeader(400)
			fmt.Fprint(w, `{"error":{"message":"injected final inference failure"}}`)
			return
		}
		finish := "stop"
		var delta any
		more := p.moreTools.Load()
		if limit := p.moreToolsLimit.Load(); hasTool && limit > 0 {
			more = p.extraToolRounds.Add(1) <= limit
		}
		if !hasTool || more {
			finish = "tool_calls"
			quantity, callID := 350, "model-original-call"
			if hasTool {
				quantity, callID = 360, "model-second-call"
			}
			delta = map[string]any{"tool_calls": []any{map[string]any{"index": 0, "id": callID, "type": "function", "function": map[string]string{"name": "cognitive_call_service", "arguments": fmt.Sprintf(`{"service_id":"replenishment-gap","arguments":{"order_id":"SO1002","target_quantity":%d}}`, quantity)}}}}
		} else {
			if !p.allowOriginalTools.Load() && (len(req.Tools) != 0 || req.ToolChoice != "" && req.ToolChoice != "none") {
				t.Error("resume request enabled tools")
			}
			ordinal := p.explanations.Add(1)
			if p.block.Load() {
				p.entered <- struct{}{}
				release := p.release
				if ordinal == 2 && p.releaseSecond != nil {
					release = p.releaseSecond
				}
				select {
				case <-release:
				case <-r.Context().Done():
					return
				}
			}
			delta = map[string]string{"content": "根据已保存的原执行结果，现完成最终说明；不新增任何业务执行。"}
		}
		raw, _ := json.Marshal(map[string]any{"choices": []any{map[string]any{"index": 0, "delta": delta, "finish_reason": finish}}})
		w.Header().Set("Content-Type", "text/event-stream")
		fmt.Fprintf(w, "data: %s\n\ndata: [DONE]\n\n", raw)
	}))
	t.Cleanup(server.Close)
	models, err := agentruntime.New([]agentruntime.ModelConfig{{ID: "bounded-model", Name: "bounded model fixture", Model: "fixture", BaseURL: server.URL + "/v1", APIKeyEnv: "BOUNDED_MODEL_KEY", HTTP: server.Client()}})
	if err != nil {
		t.Fatal(err)
	}
	f.server.Models = models
	if err = f.store.Update(func(st *app.State) error {
		a := st.Apps["channel-replenishment"]
		r, _ := app.Current(a)
		r.ID = "bounded-release"
		r.Config.ModelPrompt.ModelID = "bounded-model"
		a.Releases = append(a.Releases, r)
		a.CurrentReleaseID = &r.ID
		st.Apps[a.ID] = a
		return nil
	}); err != nil {
		t.Fatal(err)
	}
	return p
}

func continuationFixture(t *testing.T, realDE, sqlite bool) (*fixture, *lostServiceResponse, *continuationProvider, string, func()) {
	f, loss, restart := recoveryFixtureAt(t, realDE, sqlite, filepath.Join(t.TempDir(), "state"))
	loss.lose.Store(false)
	p := configureContinuationModel(t, f)
	id := f.session()
	f.request("demo-user", "POST", "/api/v1/agent-chat/"+id, map[string]any{"query": "核查SO1002需求350", "disable_title": true}, 503)
	v := f.store.Read().Sessions[id]
	if v.PendingToolTurn == nil || v.PendingToolTurn.Continuation == nil || v.PendingToolTurn.PreparedAnswer != nil || len(v.Messages) != 0 {
		t.Fatal("tool boundary not saved before failing inference")
	}
	return f, loss, p, id, restart
}

func TestModelContinuationResumesToolFreeAfterReopen(t *testing.T) {
	for _, realDE := range []bool{false, true} {
		for _, sqlite := range []bool{false, true} {
			t.Run(fmt.Sprintf("de=%t/sqlite=%t", realDE, sqlite), func(t *testing.T) {
				f, loss, p, id, restart := continuationFixture(t, realDE, sqlite)
				saved := f.store.Read().Sessions[id]
				pending := saved.PendingToolTurn
				models := f.server.Models
				raw, _ := json.Marshal(pending)
				if bytes.Contains(raw, []byte("bounded-protocol-only-key")) || bytes.Contains(raw, []byte("reasoning_content")) {
					t.Fatal("credential or hidden reasoning persisted")
				}
				restart()
				f.server.Models = models
				view := f.request("demo-user", "GET", "/api/v1/sessions/"+id, nil, 200)
				if bytes.Contains(view, []byte("continuation")) || bytes.Contains(view, []byte(pending.Calls[0].IdempotencyKey)) {
					t.Fatal("continuation exposed to browser")
				}
				path := "/api/v1/sessions/" + id + "/recover"
				f.request("demo-outsider", "POST", path, map[string]any{}, 404)
				p.fail.Store(false)
				usage := len(f.store.Read().Usage)
				out := decode(t, f.request("demo-user", "POST", path, map[string]any{}, 200))
			if out["reasoning_resumed"] != true || out["tools_enabled"] != false || out["message_id"] != pending.AssistantMessageID {
					t.Fatal(out)
				}
				current := f.store.Read().Sessions[id]
				if current.ActiveTurnID != "" || current.PendingToolTurn != nil || len(current.Messages) != 2 || current.Messages[1].ID != pending.AssistantMessageID || current.Title != saved.Title {
					t.Fatal("resumption lost original turn or title policy")
				}
				f.request("demo-user", "POST", path, map[string]any{}, 200)
				if loss.serviceCalls.Load() != 1 || loss.lookupCalls.Load() != 0 || p.explanations.Load() != 1 || len(f.store.Read().Usage) != usage {
					t.Fatal("resumption dispatched business or duplicated explanation")
				}
			})
		}
	}
}

func TestModelContinuationCanExecuteNewToolAfterRecovery(t *testing.T) {
	for _, realDE := range []bool{false, true} {
		for _, sqlite := range []bool{false, true} {
			t.Run(fmt.Sprintf("de=%t/sqlite=%t", realDE, sqlite), func(t *testing.T) {
				f, loss, p, id, _ := continuationFixture(t, realDE, sqlite)
				p.fail.Store(false)
				p.moreToolsLimit.Store(1)
				path := "/api/v1/sessions/" + id + "/recover?allow_new_tools=true"
				before := loss.serviceCalls.Load()
				out := decode(t, f.request("demo-user", "POST", path, map[string]any{}, 200))
				if out["tools_enabled"] != true || out["reasoning_resumed"] != true {
					t.Fatal(out)
				}
				current := f.store.Read().Sessions[id]
				if loss.serviceCalls.Load() != before+1 || current.PendingToolTurn != nil ||
					current.ActiveTurnID != "" || len(current.Messages) != 2 {
					t.Fatalf("recovered tool round did not commit once: calls=%d state=%+v",
						loss.serviceCalls.Load(), current)
				}
			})
		}
	}
}

func TestModelContinuationRevocationStopsModelRequest(t *testing.T) {
	f, loss, p, id, _ := continuationFixture(t, false, false)
	if err := f.store.Update(func(st *app.State) error {
		for i, g := range st.Grants {
			if g.Action == "service.invoke" {
				st.Grants[i].Active = false
			}
		}
		return nil
	}); err != nil {
		t.Fatal(err)
	}
	before := p.calls.Load()
	p.fail.Store(false)
	f.request("demo-user", "POST", "/api/v1/sessions/"+id+"/recover", map[string]any{}, 403)
	if p.calls.Load() != before || loss.serviceCalls.Load() != 1 || f.store.Read().Sessions[id].PendingToolTurn.ResumeAttempts != 0 {
		t.Fatal("revoked context was sent to model")
	}
}

func TestModelContinuationInvalidatedBeforeNextBusinessCall(t *testing.T) {
	f, loss, _ := recoveryFixture(t, false, false)
	loss.lose.Store(false)
	p := configureContinuationModel(t, f)
	p.fail.Store(false)
	p.moreTools.Store(true)
	next := f.client.HTTP.Transport
	var calls atomic.Int32
	f.client.HTTP.Transport = lookupTransport(func(r *http.Request) (*http.Response, error) {
		if r.URL.Path == "/internal/v1/service-executions" && calls.Add(1) == 2 {
			loss.lose.Store(true)
			p.fail.Store(true)
		}
		return next.RoundTrip(r)
	})
	id := f.session()
	f.request("demo-user", "POST", "/api/v1/agent-chat/"+id, map[string]string{"query": "核查两个需求量"}, 503)
	v := f.store.Read().Sessions[id]
	if v.PendingToolTurn == nil || len(v.PendingToolTurn.Calls) != 2 || v.PendingToolTurn.Calls[1].State != "UNCERTAIN" || v.PendingToolTurn.Continuation == nil {
		t.Fatal("completed model boundary was not retained for guarded recovery")
	}
	before := p.calls.Load()
	f.request("demo-user", "POST", "/api/v1/sessions/"+id+"/recover", map[string]any{}, 409)
	if p.calls.Load() != before || loss.serviceCalls.Load() != 2 {
		t.Fatal("uncertain second call recovered from stale context")
	}
}

func TestModelContinuationRechecksHistoricalResourceBeforeSending(t *testing.T) {
	f, loss, _ := recoveryFixture(t, false, false)
	loss.lose.Store(false)
	p := configureContinuationModel(t, f)
	id := f.session()
	if err := f.store.Update(func(st *app.State) error {
		v := st.Sessions[id]
		v.Messages = []app.Message{{ID: "prior-context", SessionID: id, Role: "assistant", Content: "authorized prior inventory context", Completed: true, AuthorizationProfile: 1,
			Resources: []app.ResourceUse{{Type: "ASSET", ID: "inventory-policy", Action: "asset.context.read"}}}}
		st.Sessions[id] = v
		return nil
	}); err != nil {
		t.Fatal(err)
	}
	f.request("demo-user", "POST", "/api/v1/agent-chat/"+id, map[string]string{"query": "核查SO1002"}, 503)
	v := f.store.Read().Sessions[id]
	if v.PendingToolTurn == nil || v.PendingToolTurn.Continuation == nil {
		t.Fatal("history boundary missing")
	}
	if err := f.store.Update(func(st *app.State) error {
		for i, g := range st.Grants {
			if g.ResourceID == "inventory-policy" && g.Action == "asset.context.read" {
				st.Grants[i].Active = false
			}
		}
		return nil
	}); err != nil {
		t.Fatal(err)
	}
	before := p.calls.Load()
	p.fail.Store(false)
	f.request("demo-user", "POST", "/api/v1/sessions/"+id+"/recover", map[string]any{}, 403)
	if p.calls.Load() != before || loss.serviceCalls.Load() != 1 {
		t.Fatal("revoked historical context was sent to model")
	}
}

func TestModelContinuationRejectsUntrackedLegacyHistory(t *testing.T) {
	f, loss, _ := recoveryFixture(t, false, false)
	loss.lose.Store(false)
	p := configureContinuationModel(t, f)
	id := f.session()
	if err := f.store.Update(func(st *app.State) error {
		v := st.Sessions[id]
		v.Messages = []app.Message{{ID: "legacy", SessionID: id, Role: "assistant", Content: "LEGACY_PRIVATE_DO_NOT_RESEND", ReleaseID: "bounded-release", Completed: true}}
		st.Sessions[id] = v
		return nil
	}); err != nil {
		t.Fatal(err)
	}
	f.request("demo-user", "POST", "/api/v1/agent-chat/"+id, map[string]string{"query": "核查SO1002"}, 503)
	v := f.store.Read().Sessions[id]
	if p.forbidden.Load() != 0 || v.PendingToolTurn == nil || v.PendingToolTurn.Continuation != nil {
		t.Fatal("untracked legacy history was resent or made resumable")
	}
	f.request("demo-user", "POST", "/api/v1/sessions/"+id+"/recover", map[string]any{}, 409)
}
