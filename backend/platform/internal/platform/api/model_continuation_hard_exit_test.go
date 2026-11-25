package api_test

import (
	"encoding/json"
	"fmt"
	"net"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"sync/atomic"
	"syscall"
	"testing"
	"time"

	app "github.com/Tencent/WeKnora/internal/platform/applications"
)

func TestModelContinuationSIGKILLBeforeFinalAnswerWithRealDE(t *testing.T) {
	if os.Getenv("COGNARA_REQUIRE_FG_DE_TESTS") != "1" {
		t.Skip("real D/E process test")
	}
	t.Setenv("SSRF_WHITELIST", "127.0.0.1")
	t.Setenv("TEST_TURN_MODEL_KEY", "continuation-test-key")
	var calls atomic.Int32
	var hold atomic.Bool
	hold.Store(true)
	entered := make(chan struct{}, 1)
	provider := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		var body struct {
			Messages []map[string]any `json:"messages"`
			Tools    []any            `json:"tools"`
		}
		if json.NewDecoder(r.Body).Decode(&body) != nil {
			w.WriteHeader(400)
			return
		}
		calls.Add(1)
		hasTool := false
		for _, m := range body.Messages {
			if m["role"] == "tool" {
				hasTool = true
			}
		}
		if hasTool && hold.Load() {
			entered <- struct{}{}
			<-r.Context().Done()
			return
		}
		finish := "stop"
		var delta any
		if hasTool {
			if len(body.Tools) != 0 {
				t.Error("resumed model enabled tools")
			}
			delta = map[string]string{"content": "使用中断前已保存的原结果完成说明，不重复业务执行。"}
		} else {
			finish = "tool_calls"
			delta = map[string]any{"tool_calls": []any{map[string]any{"index": 0, "id": "original-model-call", "type": "function", "function": map[string]string{"name": "cognitive_call_service", "arguments": `{"service_id":"replenishment-gap","arguments":{"order_id":"SO1002","target_quantity":350}}`}}}}
		}
		raw, _ := json.Marshal(map[string]any{"choices": []any{map[string]any{"index": 0, "delta": delta, "finish_reason": finish}}})
		w.Header().Set("Content-Type", "text/event-stream")
		fmt.Fprintf(w, "data: %s\n\ndata: [DONE]\n\n", raw)
	}))
	defer provider.Close()
	t.Setenv("TEST_TURN_MODEL_URL", provider.URL)
	address := net.JoinHostPort("127.0.0.1", strconv.Itoa(freeTCPPort(t)))
	base := "http://" + address
	de, stopDE := startFgAPI(t, hardExitToken, base, t.TempDir(), "rules")
	t.Cleanup(stopDE)
	path := filepath.Join(t.TempDir(), "state.db")
	store, err := app.OpenSQLite(path)
	if err != nil {
		t.Fatal(err)
	}
	if err = store.Update(func(st *app.State) error {
		a := st.Apps["channel-replenishment"]
		release, _ := app.Current(a)
		release.ID = "continuation-release"
		release.Config.ModelPrompt.ModelID = "prepared-model"
		a.Releases = append(a.Releases, release)
		a.CurrentReleaseID = &release.ID
		st.Apps[a.ID] = a
		return nil
	}); err != nil {
		t.Fatal(err)
	}
	store.Close()
	child := startHardExitProcess(t, "sqlite", path, address, de)
	id := decode(t, hardExitRequest(t, base, "demo-user", "POST", "/api/v1/cognitive/apps/channel-replenishment/sessions", map[string]any{}, 200))["session_id"].(string)
	done := make(chan error, 1)
	go func() {
		req, _ := http.NewRequest("POST", base+"/api/v1/agent-chat/"+id, strings.NewReader(`{"query":"核查SO1002目标350"}`))
		req.Header.Set("Authorization", "Bearer demo-user")
		req.Header.Set("Content-Type", "application/json")
		res, err := (&http.Client{Timeout: 15 * time.Second}).Do(req)
		if res != nil {
			res.Body.Close()
		}
		done <- err
	}()
	select {
	case <-entered:
	case <-time.After(10 * time.Second):
		t.Fatal("model never reached saved tool boundary")
	}
	before := hardExitState(t, "sqlite", path)
	pending := before.Sessions[id].PendingToolTurn
	if pending == nil || pending.Continuation == nil || pending.PreparedAnswer != nil || len(before.Sessions[id].Messages) != 0 {
		t.Fatal("no durable context before unfinished inference")
	}
	child.stop(t)
	status, ok := child.cmd.ProcessState.Sys().(syscall.WaitStatus)
	if !ok || !status.Signaled() || status.Signal() != syscall.SIGKILL {
		t.Fatal("Go process not SIGKILLed")
	}
	if err = <-done; err == nil {
		t.Fatal("original HTTP request unexpectedly completed")
	}
	hold.Store(false)
	waiting := startHardExitProcess(t, "sqlite", path, address, de)
	hardExitRequest(t, base, "demo-user", "POST", "/api/v1/sessions/"+id+"/recover", map[string]any{}, 409)
	if calls.Load() != 2 {
		t.Fatal("unexpired original chat lease allowed resumed inference")
	}
	waiting.stop(t)
	expireChatLease(t, "sqlite", path, id)
	startHardExitProcess(t, "sqlite", path, address, de)
	out := decode(t, hardExitRequest(t, base, "demo-user", "POST", "/api/v1/sessions/"+id+"/recover", map[string]any{}, 200))
	if out["reasoning_resumed"] != true || out["tools_enabled"] != false || out["message_id"] != pending.AssistantMessageID {
		t.Fatal(out)
	}
	after := hardExitState(t, "sqlite", path)
	v := after.Sessions[id]
	if v.ActiveTurnID != "" || v.PendingToolTurn != nil || len(v.Messages) != 2 || v.Messages[1].ID != pending.AssistantMessageID || calls.Load() != 3 || len(after.Usage) != len(before.Usage) || len(after.Usage) != 1 {
		t.Fatal("continuation duplicated business or lost original turn")
	}
	success := 0
	for _, ev := range after.Audit {
		if ev.Action == "application.turn" && ev.Outcome == "success" {
			success++
		}
	}
	if success != 1 {
		t.Fatal("continuation event duplicated")
	}
}
