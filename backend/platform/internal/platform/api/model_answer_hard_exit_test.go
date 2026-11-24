package api_test

import (
	"database/sql"
	"encoding/json"
	"fmt"
	"net"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strconv"
	"sync/atomic"
	"syscall"
	"testing"

	app "github.com/Tencent/WeKnora/internal/platform/applications"
)

func TestPreparedModelAnswerSIGKILLRecoveryWithRealDE(t *testing.T) {
	if os.Getenv("COGNARA_REQUIRE_FG_DE_TESTS") != "1" {
		t.Skip("real D/E process test")
	}
	t.Setenv("SSRF_WHITELIST", "127.0.0.1")
	t.Setenv("TEST_TURN_MODEL_KEY", "prepared-test-only-key")
	var calls atomic.Int32
	provider := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		var body struct {
			Messages []map[string]any `json:"messages"`
		}
		if err := json.NewDecoder(r.Body).Decode(&body); err != nil {
			t.Error(err)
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
		var delta any
		finish := "stop"
		if hasTool {
			delta = map[string]string{"content": "已核查原服务结果。此为持久保存的原模型答案。"}
		} else {
			finish = "tool_calls"
			delta = map[string]any{"tool_calls": []any{map[string]any{"index": 0, "id": "model-service-1", "type": "function", "function": map[string]string{"name": "cognitive_call_service", "arguments": `{"service_id":"replenishment-gap","arguments":{"order_id":"SO1002","target_quantity":350}}`}}}}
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
		release.ID = "prepared-release"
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
	session := decode(t, hardExitRequest(t, base, "demo-user", "POST", "/api/v1/cognitive/apps/channel-replenishment/sessions", map[string]any{}, 200))
	id := session["session_id"].(string)
	db, err := sql.Open("sqlite3", path)
	if err != nil {
		t.Fatal(err)
	}
	defer db.Close()
	if _, err = db.Exec(fmt.Sprintf(`CREATE TRIGGER reject_model_messages BEFORE UPDATE ON cognara_fg_state
WHEN json_array_length(json_extract(NEW.body, '$.sessions.%s.messages'))>0
BEGIN SELECT RAISE(ABORT,'stop final message commit'); END`, id)); err != nil {
		t.Fatal(err)
	}
	hardExitRequest(t, base, "demo-user", "POST", "/api/v1/agent-chat/"+id, map[string]string{"query": "核查SO1002需求350"}, 503)
	before := hardExitState(t, "sqlite", path)
	pending := before.Sessions[id].PendingToolTurn
	if pending == nil || pending.PreparedAnswer == nil || len(before.Sessions[id].Messages) != 0 || calls.Load() != 2 {
		t.Fatal("model did not reach durable prepared boundary")
	}
	child.stop(t)
	status, ok := child.cmd.ProcessState.Sys().(syscall.WaitStatus)
	if !ok || !status.Signaled() || status.Signal() != syscall.SIGKILL {
		t.Fatal("Go child was not actually SIGKILLed")
	}
	if _, err = db.Exec(`DROP TRIGGER reject_model_messages`); err != nil {
		t.Fatal(err)
	}
	t.Setenv("TEST_TURN_MODEL_URL", "") // Recovery cannot depend on a live model configuration.
	startHardExitProcess(t, "sqlite", path, address, de)
	hardExitRequest(t, base, "demo-outsider", "POST", "/api/v1/sessions/"+id+"/recover", map[string]any{}, 404)
	out := decode(t, hardExitRequest(t, base, "demo-user", "POST", "/api/v1/sessions/"+id+"/recover", map[string]any{}, 200))
	if out["message_id"] != pending.AssistantMessageID {
		t.Fatal("new model answer generated")
	}
	hardExitRequest(t, base, "demo-user", "POST", "/api/v1/sessions/"+id+"/recover", map[string]any{}, 200)
	after := hardExitState(t, "sqlite", path)
	v := after.Sessions[id]
	if v.ActiveTurnID != "" || v.PendingToolTurn != nil || len(v.Messages) != 2 || v.Messages[1].Content != pending.PreparedAnswer.Content || v.Messages[1].ID != pending.AssistantMessageID || calls.Load() != 2 || len(after.Usage) != len(before.Usage) || len(after.Usage) != 1 {
		t.Fatal("hard-exit recovery duplicated or lost model/business result")
	}
	success := 0
	for _, ev := range after.Audit {
		if ev.Action == "application.turn" && ev.Outcome == "success" {
			success++
		}
	}
	if success != 1 {
		t.Fatal("recovery success event not exactly once")
	}
}
