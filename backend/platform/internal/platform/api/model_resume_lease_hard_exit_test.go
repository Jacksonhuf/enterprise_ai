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

func TestResumeLeaseSIGKILLWaitsForExpiryBeforeReclaim(t *testing.T) {
	if os.Getenv("COGNARA_REQUIRE_FG_DE_TESTS") != "1" {
		t.Skip("real D/E process test")
	}
	t.Setenv("SSRF_WHITELIST", "127.0.0.1")
	t.Setenv("TEST_TURN_MODEL_KEY", "resume-lease-test-key")
	var calls atomic.Int32
	var hold atomic.Bool
	hold.Store(true)
	var recovering atomic.Bool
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
		if hasTool && !recovering.Load() {
			w.WriteHeader(400)
			fmt.Fprint(w, `{"error":{"message":"injected final inference failure"}}`)
			return
		}
		if hasTool && hold.Load() {
			entered <- struct{}{}
			<-r.Context().Done()
			return
		}
		var delta any
		finish := "stop"
		if hasTool {
			delta = map[string]string{"content": "租约接管后使用原结果完成说明，不再派发业务。"}
		} else {
			finish = "tool_calls"
			delta = map[string]any{"tool_calls": []any{map[string]any{"index": 0, "id": "original-call", "type": "function", "function": map[string]string{"name": "cognitive_call_service", "arguments": `{"service_id":"replenishment-gap","arguments":{"order_id":"SO1002","target_quantity":350}}`}}}}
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
		release.ID = "lease-release"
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
	hardExitRequest(t, base, "demo-user", "POST", "/api/v1/agent-chat/"+id, map[string]string{"query": "核查SO1002目标350"}, 503)
	originalCalls := calls.Load()
	recovering.Store(true)
	done := make(chan error, 1)
	go func() {
		req, _ := http.NewRequest("POST", base+"/api/v1/sessions/"+id+"/recover", strings.NewReader("{}"))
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
		t.Fatal("resumed inference did not start")
	}
	before := hardExitState(t, "sqlite", path)
	resumeCalls := calls.Load()
	if resumeCalls != originalCalls+1 {
		t.Fatal("resume started more than one model request")
	}
	pending := before.Sessions[id].PendingToolTurn
	if pending.ResumeAttempts != 1 || pending.ResumeLeaseID == "" || pending.ResumeLeaseUntil <= time.Now().UnixMilli() {
		t.Fatal("no durable lease before process exit")
	}
	child.stop(t)
	status, ok := child.cmd.ProcessState.Sys().(syscall.WaitStatus)
	if !ok || !status.Signaled() || status.Signal() != syscall.SIGKILL {
		t.Fatal("Go process not SIGKILLed")
	}
	if err = <-done; err == nil {
		t.Fatal("killed resume unexpectedly completed")
	}
	hold.Store(false)
	startHardExitProcess(t, "sqlite", path, address, de)
	hardExitRequest(t, base, "demo-user", "POST", "/api/v1/sessions/"+id+"/recover", map[string]any{}, 409)
	if calls.Load() != resumeCalls {
		t.Fatal("live stale lease did not block a new model request")
	}
	// Test-only expiry advancement; production clients have no lease-reset endpoint.
	store, err = app.OpenSQLite(path)
	if err != nil {
		t.Fatal(err)
	}
	if err = store.Update(func(st *app.State) error {
		v := st.Sessions[id]
		v.PendingToolTurn.ResumeLeaseUntil = time.Now().Add(-time.Second).UnixMilli()
		st.Sessions[id] = v
		return nil
	}); err != nil {
		t.Fatal(err)
	}
	store.Close()
	hardExitRequest(t, base, "demo-user", "POST", "/api/v1/sessions/"+id+"/recover", map[string]any{}, 200)
	after := hardExitState(t, "sqlite", path)
	v := after.Sessions[id]
	if v.ActiveTurnID != "" || v.PendingToolTurn != nil || len(v.Messages) != 2 || calls.Load() != resumeCalls+1 || len(after.Usage) != 1 || len(after.Usage) != len(before.Usage) {
		t.Fatal("expired lease reclaim lost turn or duplicated business")
	}
}
