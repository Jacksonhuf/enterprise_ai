package api_test

import (
	"bytes"
	"context"
	"errors"
	"io"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"sync/atomic"
	"testing"
	"time"

	api "github.com/Tencent/WeKnora/internal/platform/api"
	app "github.com/Tencent/WeKnora/internal/platform/applications"
	"github.com/Tencent/WeKnora/internal/platform/connectors/cognitive"
	"github.com/Tencent/WeKnora/internal/platform/mockae"
)

type lostServiceResponse struct {
	afterLookup  func()
	serviceCalls atomic.Int64
	lookupCalls  atomic.Int64
	lose         atomic.Bool
	unknown      atomic.Bool
}

func (x *lostServiceResponse) RoundTrip(r *http.Request) (*http.Response, error) {
	if r.URL.Path == "/internal/v1/service-executions" {
		x.serviceCalls.Add(1)
	}
	if r.URL.Path == "/internal/v1/execution-requests/lookup" {
		x.lookupCalls.Add(1)
		if x.unknown.Load() {
			return &http.Response{StatusCode: 200, Header: make(http.Header), Body: io.NopCloser(strings.NewReader(`{"operation":"SERVICE_EXECUTION","state":"UNKNOWN","safe_to_resubmit_same_key":false}`)), Request: r}, nil
		}
	}
	response, err := http.DefaultTransport.RoundTrip(r)
	if err == nil && r.URL.Path == "/internal/v1/service-executions" && x.lose.CompareAndSwap(true, false) {
		io.Copy(io.Discard, response.Body)
		response.Body.Close()
		return nil, errors.New("injected response loss after provider completion")
	}
	if err == nil && r.URL.Path == "/internal/v1/execution-requests/lookup" && x.afterLookup != nil {
		x.afterLookup()
	}
	return response, err
}

func recoveryFixture(t *testing.T, realDE, sqlite bool) (*fixture, *lostServiceResponse, func()) {
	return recoveryFixtureAt(t, realDE, sqlite, filepath.Join(t.TempDir(), "state"))
}

func recoveryFixtureAt(t *testing.T, realDE, sqlite bool, path string) (*fixture, *lostServiceResponse, func()) {
	t.Helper()
	if realDE && os.Getenv("COGNARA_REQUIRE_FG_DE_TESTS") != "1" {
		t.Skip("real D/E tests require COGNARA_REQUIRE_FG_DE_TESTS=1")
	}
	open := func() *app.Store {
		var store *app.Store
		var err error
		if sqlite {
			store, err = app.OpenSQLite(path)
		} else {
			store, err = app.Open(path)
		}
		if err != nil {
			t.Fatal(err)
		}
		return store
	}
	store := open()
	key := []byte("test-key-not-production")
	client := &cognitive.Client{ServiceToken: "fixture-service", SigningKey: key}
	server := &api.Server{AllowDemoIdentities: true, Store: store, Client: client, ServiceToken: client.ServiceToken, SigningKey: key}
	a4 := newA4Fixture(t, key, client.ServiceToken)
	server.ABCBaseURL = a4.URL
	t.Cleanup(a4.Close)
	var handler atomic.Value
	handler.Store(server.Handler())
	host := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) { handler.Load().(http.Handler).ServeHTTP(w, r) }))
	t.Cleanup(host.Close)
	if realDE {
		base, stop := startFgAPI(t, client.ServiceToken, host.URL, t.TempDir(), "rules", a4.URL)
		client.BaseURL = base
		t.Cleanup(stop)
	} else {
		remote := httptest.NewServer(mockae.New(host.URL, client.ServiceToken).Handler())
		client.BaseURL = remote.URL
		t.Cleanup(remote.Close)
	}
	loss := &lostServiceResponse{}
	loss.lose.Store(true)
	client.HTTP = &http.Client{Transport: loss}
	f := &fixture{t, store, host, client, server}
	forceValidationOnlyModel(t, f)
	disableValidationMetricRoute(t, f)
	t.Cleanup(func() { f.store.Close() })
	restart := func() {
		if err := f.store.Close(); err != nil {
			t.Fatal(err)
		}
		f.store = open()
		f.server = &api.Server{AllowDemoIdentities: true, Store: f.store, Client: client, ServiceToken: client.ServiceToken, SigningKey: key, ABCBaseURL: a4.URL}
		handler.Store(f.server.Handler())
		// Do not re-pin validation-only here: reopen must preserve any prepared
		// model/release the parent test configured before the crash boundary.
	}
	return f, loss, restart
}

func TestTurnRecoveryReopensStoreAndQueriesOriginalServiceOnly(t *testing.T) {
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
				id := f.session()
				f.request("demo-user", "POST", "/api/v1/agent-chat/"+id, map[string]string{"query": "SO1002需求增加到350"}, 503)
				saved := f.store.Read().Sessions[id]
				if saved.ActiveTurnID == "" || saved.PendingServiceTurn == nil || len(saved.Messages) != 0 {
					t.Fatalf("missing recovery receipt: %+v", saved)
				}
				original := saved.PendingServiceTurn.IdempotencyKey
				usageBefore := len(f.store.Read().Usage)
				restart()
				if f.store.Read().Sessions[id].PendingServiceTurn.IdempotencyKey != original {
					t.Fatal("receipt lost on reopen")
				}
				f.request("demo-outsider", "POST", "/api/v1/sessions/"+id+"/recover", map[string]any{}, 404)
				f.request("demo-engineer", "POST", "/api/v1/sessions/"+id+"/recover", map[string]any{}, 404)
				view := f.request("demo-user", "GET", "/api/v1/sessions/"+id, nil, 200)
				if strings.Contains(string(view), "pending_service_turn") || strings.Contains(string(view), original) {
					t.Fatal("recovery receipt leaked to browser")
				}
				revision := decode(t, view)["session"].(map[string]any)["revision"].(string)
				renamed := f.request("demo-user", "PUT", "/api/v1/sessions/"+id, map[string]string{"title": "待核实轮次", "expected_revision": revision}, 200)
				if strings.Contains(string(renamed), "pending_service_turn") || f.store.Read().Sessions[id].PendingServiceTurn == nil {
					t.Fatal("rename leaked or erased recovery receipt")
				}
				f.request("demo-user", "POST", "/api/v1/sessions/"+id+"/recover", map[string]any{"idempotency_key": "forged"}, 400)
				if loss.lookupCalls.Load() != 0 {
					t.Fatal("unowned recovery reached provider")
				}
				f.request("demo-user", "POST", "/api/v1/sessions/"+id+"/recover", map[string]any{}, 200)
				current := f.store.Read().Sessions[id]
				if current.ActiveTurnID != "" || current.PendingServiceTurn != nil || len(current.Messages) != 2 {
					t.Fatalf("not completed: %+v", current)
				}
				if !strings.Contains(current.Messages[1].Content, "336.6") {
					t.Fatal("wrong recovered result")
				}
				f.request("demo-user", "POST", "/api/v1/sessions/"+id+"/recover", map[string]any{}, 200)
				f.request("demo-user", "GET", "/api/v1/sessions/continue-stream/"+id+"?message_id="+current.Messages[1].ID, nil, 200)
				if loss.serviceCalls.Load() != 1 || loss.lookupCalls.Load() != 1 || len(f.store.Read().Sessions[id].Messages) != 2 {
					t.Fatal("recovery duplicated work")
				}
				count := 0
				for _, event := range f.store.Read().Audit {
					if event.Action == "application.turn" && event.Outcome == "success" {
						count++
					}
				}
				if len(f.store.Read().Usage) != usageBefore {
					t.Fatal("recovery duplicated usage")
				}
				if count != 1 {
					t.Fatalf("success events=%d", count)
				}
			})
		}
	}
}

func TestTurnRecoveryUnknownDoesNotReleaseOrReplay(t *testing.T) {
	f, loss, restart := recoveryFixture(t, false, false)
	id := f.session()
	f.request("demo-user", "POST", "/api/v1/agent-chat/"+id, map[string]string{"query": "SO1002需求增加到350"}, 503)
	restart()
	loss.unknown.Store(true)
	f.request("demo-user", "POST", "/api/v1/sessions/"+id+"/recover", map[string]any{}, 409)
	f.request("demo-user", "POST", "/api/v1/agent-chat/"+id, map[string]string{"query": "SO1002需求增加到350"}, 409)
	if loss.serviceCalls.Load() != 1 || f.store.Read().Sessions[id].ActiveTurnID == "" {
		t.Fatal("unknown request replayed or unlocked")
	}
}

func TestTurnRecoveryRevocationBlocksProviderLookup(t *testing.T) {
	f, loss, restart := recoveryFixture(t, false, false)
	id := f.session()
	f.request("demo-user", "POST", "/api/v1/agent-chat/"+id, map[string]string{"query": "SO1002需求增加到350"}, 503)
	restart()
	var grant string
	for _, g := range f.store.Read().Grants {
		if g.Action == "service.invoke" {
			grant = g.ID
		}
	}
	f.request("demo-admin", "DELETE", "/api/v1/cognitive/governance/grants/"+grant, nil, 200)
	f.request("demo-user", "POST", "/api/v1/sessions/"+id+"/recover", map[string]any{}, 403)
	if loss.lookupCalls.Load() != 0 || len(f.store.Read().Sessions[id].Messages) != 0 {
		t.Fatal("revoked recovery disclosed output")
	}
}

func TestTurnRecoveryLegacyActiveTurnRemainsBlocked(t *testing.T) {
	f := setup(t)
	id := f.session()
	if err := f.store.UpdateOperationalContext(context.Background(), func(st *app.State) error {
		v := st.Sessions[id]
		v.ActiveTurnID = "legacy"
		st.Sessions[id] = v
		return nil
	}); err != nil {
		t.Fatal(err)
	}
	f.request("demo-user", "POST", "/api/v1/sessions/"+id+"/recover", map[string]any{}, 409)
	if f.store.Read().Sessions[id].ActiveTurnID != "legacy" {
		t.Fatal("untrusted legacy turn unlocked")
	}
}

func TestTurnRecoveryConcurrentCommitAppendsOnce(t *testing.T) {
	f, loss, restart := recoveryFixture(t, false, false)
	id := f.session()
	f.request("demo-user", "POST", "/api/v1/agent-chat/"+id, map[string]string{"query": "SO1002需求增加到350"}, 503)
	restart()
	reached, release := make(chan struct{}, 2), make(chan struct{})
	loss.afterLookup = func() { reached <- struct{}{}; <-release }
	results := make(chan int, 2)
	for i := 0; i < 2; i++ {
		go func() {
			req, _ := http.NewRequest("POST", f.host.URL+"/api/v1/sessions/"+id+"/recover", bytes.NewBufferString("{}"))
			req.Header.Set("Authorization", "Bearer demo-user")
			response, err := http.DefaultClient.Do(req)
			if err != nil {
				results <- 0
				return
			}
			io.Copy(io.Discard, response.Body)
			response.Body.Close()
			results <- response.StatusCode
		}()
	}
	for i := 0; i < 2; i++ {
		select {
		case <-reached:
		case <-time.After(5 * time.Second):
			close(release)
			t.Fatal("recovery did not reach lookup barrier")
		}
	}
	close(release)
	statuses := map[int]int{}
	for i := 0; i < 2; i++ {
		statuses[<-results]++
	}
	if statuses[200] != 1 || statuses[409] != 1 {
		t.Fatal(statuses)
	}
	if len(f.store.Read().Sessions[id].Messages) != 2 || loss.serviceCalls.Load() != 1 {
		t.Fatal("duplicate recovered turn")
	}
	success := 0
	for _, event := range f.store.Read().Audit {
		if event.Action == "application.turn" && event.Outcome == "success" {
			success++
		}
	}
	if success != 1 {
		t.Fatal("duplicate success audit")
	}
}

func TestTurnRecoveryStopDoesNotUnlockUncertainExecution(t *testing.T) {
	f, loss, _ := recoveryFixture(t, false, false)
	id := f.session()
	loss.lose.Store(false)
	f.request("demo-user", "POST", "/api/v1/agent-chat/"+id, map[string]string{"query": "SO1002需求增加到350"}, 200)
	previous := f.store.Read().Sessions[id].Messages[1].ID
	loss.lose.Store(true)
	f.request("demo-user", "POST", "/api/v1/agent-chat/"+id, map[string]string{"query": "SO1002需求增加到360"}, 503)
	f.request("demo-user", "POST", "/api/v1/sessions/"+id+"/stop", map[string]string{"message_id": previous}, 200)
	if f.store.Read().Sessions[id].ActiveTurnID == "" {
		t.Fatal("stop unlocked uncertain execution")
	}
	f.request("demo-user", "POST", "/api/v1/agent-chat/"+id, map[string]string{"query": "SO1002需求增加到360"}, 409)
	if loss.serviceCalls.Load() != 2 {
		t.Fatal("stop replayed business")
	}
}

func TestTurnRecoveryRejectsInvalidReceiptsBeforeLookup(t *testing.T) {
	for _, field := range []string{"digest", "turn", "release", "user_session"} {
		t.Run(field, func(t *testing.T) {
			f, loss, restart := recoveryFixture(t, false, false)
			id := f.session()
			f.request("demo-user", "POST", "/api/v1/agent-chat/"+id, map[string]string{"query": "SO1002需求增加到350"}, 503)
			restart()
			if err := f.store.UpdateOperationalContext(context.Background(), func(st *app.State) error {
				v := st.Sessions[id]
				receipt := *v.PendingServiceTurn
				switch field {
				case "digest":
					receipt.RequestDigest = "sha256:aa"
				case "turn":
					receipt.TurnID = "other"
				case "release":
					receipt.ReleaseID = "missing"
				case "user_session":
					receipt.UserMessage.SessionID = "other"
				}
				v.PendingServiceTurn = &receipt
				st.Sessions[id] = v
				return nil
			}); err != nil {
				t.Fatal(err)
			}
			f.request("demo-user", "POST", "/api/v1/sessions/"+id+"/recover", map[string]any{}, 409)
			if loss.lookupCalls.Load() != 0 || len(f.store.Read().Sessions[id].Messages) != 0 {
				t.Fatal("invalid receipt reached provider")
			}
		})
	}
}
