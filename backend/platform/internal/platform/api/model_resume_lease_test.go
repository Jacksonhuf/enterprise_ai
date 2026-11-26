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

func resumeLeaseFixture(t *testing.T) (*fixture, *fixture, *lostServiceResponse, *continuationProvider, string) {
	t.Helper()
	path := filepath.Join(t.TempDir(), "shared.db")
	f, loss, _ := recoveryFixtureAt(t, false, true, path)
	loss.lose.Store(false)
	p := configureContinuationModel(t, f)
	id := f.session()
	f.request("demo-user", "POST", "/api/v1/agent-chat/"+id, map[string]string{"query": "核查SO1002目标350"}, 503)
	if f.store.Read().Sessions[id].PendingToolTurn.Continuation == nil {
		t.Fatal("missing original boundary")
	}
	store, err := app.OpenSQLite(path)
	if err != nil {
		t.Fatal(err)
	}
	server := &api.Server{AllowDemoIdentities: true, Store: store, Models: f.server.Models, Client: f.client, ServiceToken: f.client.ServiceToken, SigningKey: f.client.SigningKey}
	host := httptest.NewServer(server.Handler())
	t.Cleanup(func() { host.Close(); store.Close() })
	g := &fixture{t, store, host, f.client, server}
	return f, g, loss, p, id
}

func asynchronousRecovery(f *fixture, id string) <-chan int {
	result := make(chan int, 1)
	go func() {
		req, _ := http.NewRequest("POST", f.host.URL+"/api/v1/sessions/"+id+"/recover", strings.NewReader("{}"))
		req.Header.Set("Authorization", "Bearer demo-user")
		req.Header.Set("Content-Type", "application/json")
		res, err := (&http.Client{Timeout: 15 * time.Second}).Do(req)
		if err != nil {
			result <- 0
			return
		}
		defer res.Body.Close()
		result <- res.StatusCode
	}()
	return result
}

func waitForExplanation(t *testing.T, p *continuationProvider) {
	t.Helper()
	select {
	case <-p.entered:
	case <-time.After(10 * time.Second):
		t.Fatal("resume inference did not start")
	}
}

func recoveryStatus(t *testing.T, result <-chan int) int {
	t.Helper()
	select {
	case status := <-result:
		return status
	case <-time.After(10 * time.Second):
		t.Fatal("resume request did not finish")
		return 0
	}
}

func TestModelResumeLeaseSerializesDistinctHosts(t *testing.T) {
	f, g, loss, p, id := resumeLeaseFixture(t)
	p.fail.Store(false)
	p.block.Store(true)
	released := false
	defer func() {
		if !released {
			close(p.release)
		}
	}()
	first := asynchronousRecovery(f, id)
	waitForExplanation(t, p)
	lease := g.store.Read().Sessions[id].PendingToolTurn
	if lease.ResumeLeaseID == "" || lease.ResumeLeaseUntil <= time.Now().UnixMilli() || lease.ResumeAttempts != 1 {
		t.Fatal("model started without durable lease")
	}
	before := p.calls.Load()
	g.request("demo-user", "POST", "/api/v1/sessions/"+id+"/recover", map[string]any{}, 409)
	if p.calls.Load() != before || g.store.Read().Sessions[id].PendingToolTurn.ResumeAttempts != 1 {
		t.Fatal("second host started inference or consumed budget while lease live")
	}
	view := g.request("demo-user", "GET", "/api/v1/sessions/"+id, nil, 200)
	if bytes.Contains(view, []byte(lease.ResumeLeaseID)) || bytes.Contains(view, []byte("resume_lease")) {
		t.Fatal("lease identity leaked")
	}
	close(p.release)
	released = true
	if recoveryStatus(t, first) != 200 {
		t.Fatal("lease owner could not commit")
	}
	if len(g.store.Read().Sessions[id].Messages) != 2 || loss.serviceCalls.Load() != 1 || p.explanations.Load() != 1 {
		t.Fatal("lease allowed duplicate model/business work")
	}
}

func TestExpiredLeaseReclaimedAndLateWorkerFenced(t *testing.T) {
	f, g, loss, p, id := resumeLeaseFixture(t)
	p.fail.Store(false)
	p.block.Store(true)
	p.releaseSecond = make(chan struct{})
	secondReleased := false
	defer func() {
		if !secondReleased {
			close(p.releaseSecond)
		}
	}()
	released := false
	defer func() {
		if !released {
			close(p.release)
		}
	}()
	first := asynchronousRecovery(f, id)
	waitForExplanation(t, p)
	oldID := g.store.Read().Sessions[id].PendingToolTurn.ResumeLeaseID
	// Advance the persisted lease boundary only in the test, without waiting 90 seconds.
	if err := g.store.Update(func(st *app.State) error {
		v := st.Sessions[id]
		v.PendingToolTurn.ResumeLeaseUntil = time.Now().Add(-time.Second).UnixMilli()
		st.Sessions[id] = v
		return nil
	}); err != nil {
		t.Fatal(err)
	}
	second := asynchronousRecovery(g, id)
	waitForExplanation(t, p)
	newID := g.store.Read().Sessions[id].PendingToolTurn.ResumeLeaseID
	if newID == "" || newID == oldID {
		t.Fatal("expired lease was not replaced")
	}
	close(p.release)
	released = true
	if recoveryStatus(t, first) != 409 {
		t.Fatal("late worker committed after lease replacement")
	}
	if g.store.Read().Sessions[id].PendingToolTurn.ResumeLeaseID != newID {
		t.Fatal("late worker released the new owner's lease")
	}
	close(p.releaseSecond)
	secondReleased = true
	if recoveryStatus(t, second) != 200 {
		t.Fatal("new lease owner could not commit")
	}
	v := g.store.Read().Sessions[id]
	if v.PendingToolTurn != nil || v.ActiveTurnID != "" || len(v.Messages) != 2 || p.explanations.Load() != 2 || loss.serviceCalls.Load() != 1 || oldID == "" {
		t.Fatal("lease reclaim duplicated business or lost final message")
	}
	success := 0
	for _, event := range g.store.Read().Audit {
		if event.Action == "application.turn" && event.Outcome == "success" {
			success++
		}
	}
	if success != 1 {
		t.Fatal("lease reclaim duplicated completion event")
	}
}

func TestFailedInferenceReleasesOnlyItsLease(t *testing.T) {
	f, g, loss, p, id := resumeLeaseFixture(t)
	p.fail.Store(false)
	p.moreTools.Store(true)
	f.request("demo-user", "POST", "/api/v1/sessions/"+id+"/recover", map[string]any{}, 503)
	pending := g.store.Read().Sessions[id].PendingToolTurn
	if pending.ResumeLeaseID != "" || pending.ResumeLeaseUntil != 0 || pending.ResumeAttempts != 1 {
		t.Fatal("failed inference did not release lease while retaining budget")
	}
	p.moreTools.Store(false)
	g.request("demo-user", "POST", "/api/v1/sessions/"+id+"/recover", map[string]any{}, 200)
	if len(f.store.Read().Sessions[id].Messages) != 2 || loss.serviceCalls.Load() != 1 {
		t.Fatal("retry after release dispatched business")
	}
}

func TestCorruptLeaseFailsClosedWithoutModelRequest(t *testing.T) {
	for _, mode := range []string{"missing_id", "missing_expiry"} {
		t.Run(mode, func(t *testing.T) {
			f, g, _, p, id := resumeLeaseFixture(t)
			if err := f.store.Update(func(st *app.State) error {
				v := st.Sessions[id]
				if mode == "missing_id" {
					v.PendingToolTurn.ResumeLeaseUntil = 1
				} else {
					v.PendingToolTurn.ResumeLeaseID = "incomplete"
				}
				st.Sessions[id] = v
				return nil
			}); err != nil {
				t.Fatal(err)
			}
			before := p.calls.Load()
			p.fail.Store(false)
			g.request("demo-user", "POST", "/api/v1/sessions/"+id+"/recover", map[string]any{}, 409)
			if p.calls.Load() != before || g.store.Read().Sessions[id].PendingToolTurn.ResumeAttempts != 0 {
				t.Fatal("corrupt lease allowed request")
			}
		})
	}
}
