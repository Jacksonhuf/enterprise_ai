package api_test

import (
	"bytes"
	"context"
	"encoding/json"
	"io"
	"net/http"
	"os"
	"path/filepath"
	"testing"
	"time"

	"github.com/Tencent/WeKnora/internal/platform/connectors/cognitive"
	"github.com/Tencent/WeKnora/internal/platform/governance"
)

func TestFGDESyncRestartKeepsInterruptedExecutionBlocked(t *testing.T) {
	if os.Getenv("COGNARA_REQUIRE_FG_DE_TESTS") != "1" {
		t.Skip("D/E process integration requires COGNARA_REQUIRE_FG_DE_TESTS=1")
	}
	f := setup(t)
	t.Setenv("DE_FG_VALIDATE_DELAY_MS", "30000")
	t.Setenv("DE_FG_ASYNC_ABORT", "1")
	data := t.TempDir()
	base, kill := startFgAPI(t, f.client.ServiceToken, f.host.URL, data, "rules")
	f.client.BaseURL = base
	id := f.session()
	type response struct {
		status int
		err    error
	}
	done := make(chan response, 1)
	go func() {
		req, err := http.NewRequest("POST", f.host.URL+"/api/v1/agent-chat/"+id, bytes.NewBufferString(`{"query":"SO1002需求增加到350"}`))
		if err != nil {
			done <- response{err: err}
			return
		}
		req.Header.Set("Authorization", "Bearer demo-user")
		req.Header.Set("Content-Type", "application/json")
		res, err := (&http.Client{Timeout: 15 * time.Second}).Do(req)
		if err != nil {
			done <- response{err: err}
			return
		}
		io.Copy(io.Discard, res.Body)
		res.Body.Close()
		done <- response{status: res.StatusCode}
	}()
	deadline := time.Now().Add(10 * time.Second)
	target := ""
	for time.Now().Before(deadline) {
		raw, _ := os.ReadFile(filepath.Join(data, "fg_in_flight.json"))
		var rows map[string]map[string]any
		if json.Unmarshal(raw, &rows) == nil {
			for key, row := range rows {
				if row["state"] == "RUNNING" {
					target = key
				}
			}
		}
		if target != "" {
			break
		}
		time.Sleep(20 * time.Millisecond)
	}
	// startFgAPI's stop sends os.Process.Kill (SIGKILL on Linux) and waits for exit.
	kill()
	if target == "" {
		t.Fatal("D/E never persisted running service checkpoint")
	}
	select {
	case result := <-done:
		if result.err != nil || result.status != 503 {
			t.Fatalf("lost D/E response: %+v", result)
		}
	case <-time.After(10 * time.Second):
		t.Fatal("Go request did not observe D/E exit")
	}
	saved := f.store.Read().Sessions[id]
	if saved.PendingServiceTurn == nil || saved.ActiveTurnID == "" {
		t.Fatal("Go discarded uncertain execution")
	}
	t.Setenv("DE_FG_VALIDATE_DELAY_MS", "0")
	base, stop := startFgAPI(t, f.client.ServiceToken, f.host.URL, data, "rules")
	t.Cleanup(stop)
	f.client.BaseURL = base
	raw, err := os.ReadFile(filepath.Join(data, "fg_in_flight.json"))
	if err != nil {
		t.Fatal(err)
	}
	var rows map[string]map[string]any
	if json.Unmarshal(raw, &rows) != nil || rows[target]["state"] != "INTERRUPTED" {
		t.Fatalf("stale live service after restart: %s", raw)
	}
	f.request("demo-user", "POST", "/api/v1/sessions/"+id+"/recover", map[string]any{}, 409)
	p, _ := governance.DemoIdentity("demo-user")
	p.ApplicationID = saved.AppID
	p.ReleaseID = saved.PendingServiceTurn.ReleaseID
	p.TurnID = saved.ActiveTurnID
	p.Purpose = "execution_cancel"
	_, err = f.client.Do(context.Background(), p, "POST", "/internal/v1/service-executions/"+target+"/cancel", map[string]any{"reason": "user_stop"}, "cancel-interrupted")
	if remote, ok := err.(*cognitive.RemoteError); !ok || remote.Status != 409 {
		t.Fatalf("cancel falsely accepted after D/E restart: %v", err)
	}
	p.Purpose = "application_turn"
	_, err = f.client.Do(context.Background(), p, "POST", "/internal/v1/service-executions", map[string]any{
		"service_ref": map[string]string{"service_id": "replenishment-gap", "version": "v1.1"},
		"channel":     "INTERNAL_APPLICATION",
		"arguments":   map[string]any{"order_id": "SO1002", "target_quantity": 350},
		"correlation_context": map[string]string{
			"turn_id":                saved.PendingServiceTurn.TurnID,
			"application_release_id": saved.PendingServiceTurn.ReleaseID,
			"assistant_message_id":   saved.PendingServiceTurn.AssistantMessageID,
			"tool_call_id":           saved.PendingServiceTurn.IdempotencyKey,
		},
	}, saved.PendingServiceTurn.IdempotencyKey)
	if remote, ok := err.(*cognitive.RemoteError); !ok || remote.Status != 409 {
		t.Fatalf("interrupted service re-executed: %v", err)
	}
	f.request("demo-user", "POST", "/api/v1/agent-chat/"+id, map[string]string{"query": "重试"}, 409)
	current := f.store.Read().Sessions[id]
	if current.ActiveTurnID != saved.ActiveTurnID || len(current.Messages) != 0 || len(f.store.Read().Usage) != 0 {
		t.Fatal("restart unlocked turn or created business usage")
	}
	if _, err = os.Stat(filepath.Join(data, "fg_abort_signals.json")); !os.IsNotExist(err) {
		t.Fatalf("stale execution received an abort signal: %v", err)
	}
}
