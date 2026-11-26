package api_test

import (
	"bytes"
	"net/http"
	"net/http/httptest"
	"path/filepath"
	"strings"
	"testing"
	"time"

	api "github.com/Tencent/WeKnora/internal/platform/api"
	app "github.com/Tencent/WeKnora/internal/platform/applications"
)

func originalChatLeaseFixture(t *testing.T) (*fixture, *fixture, *lostServiceResponse, *continuationProvider, string) {
	t.Helper()
	path := filepath.Join(t.TempDir(), "shared.db")
	f, loss, _ := recoveryFixtureAt(t, false, true, path)
	loss.lose.Store(false)
	p := configureContinuationModel(t, f)
	id := f.session()
	store, err := app.OpenSQLite(path)
	if err != nil {
		t.Fatal(err)
	}
	server := &api.Server{AllowDemoIdentities: true, Store: store, Models: f.server.Models, Client: f.client, ServiceToken: f.client.ServiceToken, SigningKey: f.client.SigningKey}
	host := httptest.NewServer(server.Handler())
	t.Cleanup(func() { host.Close(); store.Close() })
	return f, &fixture{t, store, host, f.client, server}, loss, p, id
}

func asynchronousChat(f *fixture, id string) <-chan int {
	result := make(chan int, 1)
	go func() {
		req, _ := http.NewRequest("POST", f.host.URL+"/api/v1/agent-chat/"+id, strings.NewReader(`{"query":"核查SO1002目标350"}`))
		req.Header.Set("Authorization", "Bearer demo-user")
		req.Header.Set("Content-Type", "application/json")
		res, err := (&http.Client{Timeout: 25 * time.Second}).Do(req)
		if err != nil {
			result <- 0
			return
		}
		defer res.Body.Close()
		result <- res.StatusCode
	}()
	return result
}

func TestOriginalChatLeaseHeartbeatAndCrossHostStop(t *testing.T) {
	f, g, loss, p, id := originalChatLeaseFixture(t)
	if err := f.store.Update(func(st *app.State) error {
		v := st.Sessions[id]
		v.Messages = []app.Message{{ID: "prior-answer", SessionID: id, Role: "assistant", Content: "previous authorized result", Completed: true, AuthorizationProfile: 1, Resources: []app.ResourceUse{{Type: "SERVICE", ID: "replenishment-gap", Action: "service.invoke"}}}}
		st.Sessions[id] = v
		return nil
	}); err != nil {
		t.Fatal(err)
	}
	p.fail.Store(false)
	p.block.Store(true)
	p.allowOriginalTools.Store(true)
	released := false
	defer func() {
		if !released {
			close(p.release)
		}
	}()
	done := asynchronousChat(f, id)
	waitForExplanation(t, p)
	saved := g.store.Read().Sessions[id]
	if saved.RunLeaseID == "" || saved.RunLeaseUntil <= time.Now().UnixMilli() || saved.PendingToolTurn.Continuation == nil {
		t.Fatal("original chat has no durable lease/boundary")
	}
	g.request("demo-user", "POST", "/api/v1/sessions/"+id+"/recover", map[string]any{}, 409)
	g.request("demo-user", "POST", "/api/v1/agent-chat/"+id, map[string]string{"query": "重复"}, 409)
	g.request("demo-user", "POST", "/api/v1/sessions/"+id+"/stop", map[string]string{"message_id": "prior-answer"}, 200)
	if g.store.Read().Sessions[id].ActiveTurnID != saved.ActiveTurnID {
		t.Fatal("cross-host stop released the original turn")
	}
	view := g.request("demo-user", "GET", "/api/v1/sessions/"+id, nil, 200)
	if bytes.Contains(view, []byte(saved.RunLeaseID)) || bytes.Contains(view, []byte("run_lease")) {
		t.Fatal("run lease exposed to browser")
	}
	list := g.request("demo-user", "GET", "/api/v1/sessions?app_id=channel-replenishment", nil, 200)
	if bytes.Contains(list, []byte("run_lease")) {
		t.Fatal("list exposed run lease")
	}
	meta := decode(t, view)["session"].(map[string]any)
	rename := g.request("demo-user", "PUT", "/api/v1/sessions/"+id, map[string]string{"title": "运行中改名", "expected_revision": meta["revision"].(string)}, 200)
	if bytes.Contains(rename, []byte("run_lease")) || g.store.Read().Sessions[id].RunLeaseID != saved.RunLeaseID {
		t.Fatal("rename exposed or cleared running lease")
	}
	deadline := time.Now().Add(13 * time.Second)
	renewed := false
	for time.Now().Before(deadline) {
		if g.store.Read().Sessions[id].RunLeaseUntil > saved.RunLeaseUntil {
			renewed = true
			break
		}
		time.Sleep(50 * time.Millisecond)
	}
	if !renewed {
		t.Fatal("original chat heartbeat did not extend lease")
	}
	close(p.release)
	released = true
	if recoveryStatus(t, done) != 200 {
		t.Fatal("original lease owner did not complete")
	}
	v := g.store.Read().Sessions[id]
	if v.ActiveTurnID != "" || v.RunLeaseID != "" || v.RunLeaseUntil != 0 || len(v.Messages) != 3 || loss.serviceCalls.Load() != 1 {
		t.Fatal("lease/message cleanup incorrect")
	}
}

func TestExpiredOriginalChatCannotCommitAfterRecoveryTakeover(t *testing.T) {
	f, g, loss, p, id := originalChatLeaseFixture(t)
	p.fail.Store(false)
	p.block.Store(true)
	p.allowOriginalTools.Store(true)
	released := false
	defer func() {
		if !released {
			close(p.release)
		}
	}()
	old := asynchronousChat(f, id)
	waitForExplanation(t, p)
	if err := g.store.Update(func(st *app.State) error {
		v := st.Sessions[id]
		v.RunLeaseUntil = time.Now().Add(-time.Second).UnixMilli()
		st.Sessions[id] = v
		return nil
	}); err != nil {
		t.Fatal(err)
	}
	p.block.Store(false)
	p.allowOriginalTools.Store(false)
	g.request("demo-user", "POST", "/api/v1/sessions/"+id+"/recover", map[string]any{}, 200)
	close(p.release)
	released = true
	status := recoveryStatus(t, old)
	if status != 409 && status != 503 {
		t.Fatalf("late original chat committed: %d", status)
	}
	v := g.store.Read().Sessions[id]
	if len(v.Messages) != 2 || v.ActiveTurnID != "" || v.RunLeaseID != "" || loss.serviceCalls.Load() != 1 {
		t.Fatal("takeover duplicated original business or messages")
	}
	success := 0
	for _, ev := range g.store.Read().Audit {
		if ev.Action == "application.turn" && ev.Outcome == "success" {
			success++
		}
	}
	if success != 1 {
		t.Fatal("late original chat duplicated completion event")
	}
}

func TestExpiredOriginalChatCannotStartBusinessAfterTakeover(t *testing.T) {
	f, g, loss, p, id := originalChatLeaseFixture(t)
	p.blockInitial.Store(true)
	released := false
	defer func() {
		if !released {
			close(p.initialRelease)
		}
	}()
	old := asynchronousChat(f, id)
	select {
	case <-p.initialEntered:
	case <-time.After(10 * time.Second):
		t.Fatal("initial model request did not start")
	}
	if err := g.store.Update(func(st *app.State) error {
		v := st.Sessions[id]
		v.RunLeaseUntil = time.Now().Add(-time.Second).UnixMilli()
		st.Sessions[id] = v
		return nil
	}); err != nil {
		t.Fatal(err)
	}
	// The versioned journal proves that no business dispatch was accepted.
	out := decode(t, g.request("demo-user", "POST", "/api/v1/sessions/"+id+"/recover", map[string]any{}, 200))
	if out["state"] != "ABANDONED_BEFORE_EXECUTION" || out["safe_to_resubmit_same_key"] != false {
		t.Fatal(out)
	}
	// A different host accepts a genuinely new turn before the stale model returns.
	if err := g.store.Update(func(st *app.State) error {
		a := st.Apps["channel-replenishment"]
		for i := range a.Releases {
			a.Releases[i].Config.ModelPrompt.ModelID = "validation-only"
		}
		st.Apps[a.ID] = a
		return nil
	}); err != nil {
		t.Fatal(err)
	}
	g.request("demo-user", "POST", "/api/v1/agent-chat/"+id, map[string]string{"query": "你好"}, 200)
	close(p.initialRelease)
	released = true
	if recoveryStatus(t, old) != 503 {
		t.Fatal("stale original model call was accepted")
	}
	if loss.serviceCalls.Load() != 0 || len(g.store.Read().Sessions[id].Messages) != 2 || g.store.Read().Sessions[id].ActiveTurnID != "" {
		t.Fatal("old owner dispatched business or abandoned turn stayed locked")
	}
	g.request("demo-user", "POST", "/api/v1/sessions/"+id+"/recover", map[string]any{}, 200)
}

func TestOriginalChatHeartbeatLossCancelsItsModelRequest(t *testing.T) {
	f, g, loss, p, id := originalChatLeaseFixture(t)
	p.fail.Store(false)
	p.block.Store(true)
	p.allowOriginalTools.Store(true)
	defer close(p.release)
	done := asynchronousChat(f, id)
	waitForExplanation(t, p)
	if err := g.store.Update(func(st *app.State) error {
		v := st.Sessions[id]
		v.RunLeaseID = "replacement-owner"
		st.Sessions[id] = v
		return nil
	}); err != nil {
		t.Fatal(err)
	}
	select {
	case status := <-done:
		if status != 503 && status != 409 {
			t.Fatalf("old model continued after heartbeat ownership loss: %d", status)
		}
	case <-time.After(18 * time.Second):
		t.Fatal("heartbeat did not stop lost-owner model request")
	}
	v := g.store.Read().Sessions[id]
	if v.RunLeaseID != "replacement-owner" || len(v.Messages) != 0 || loss.serviceCalls.Load() != 1 {
		t.Fatal("old heartbeat/cleanup modified replacement owner's state")
	}
}
