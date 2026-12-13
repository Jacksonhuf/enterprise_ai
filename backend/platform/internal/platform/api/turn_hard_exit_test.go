package api_test

import (
	"bytes"
	"context"
	"encoding/json"
	"io"
	"net"
	"net/http"
	"net/http/httptest"
	"net/http/httputil"
	"net/url"
	"os"
	"os/exec"
	"path/filepath"
	"strconv"
	"strings"
	"sync"
	"sync/atomic"
	"syscall"
	"testing"
	"time"

	agentruntime "github.com/Tencent/WeKnora/internal/platform/adapters/runtime"
	api "github.com/Tencent/WeKnora/internal/platform/api"
	app "github.com/Tencent/WeKnora/internal/platform/applications"
	"github.com/Tencent/WeKnora/internal/platform/connectors/cognitive"
	"github.com/Tencent/WeKnora/internal/platform/testsupport"
)

const hardExitToken = "hard-exit-test-token"

// This helper is re-executed as an independent Go process, then SIGKILLed by
// its parent. No fault-injection branch is added to production handlers.
func TestTurnHardExitProcessHelper(t *testing.T) {
	if os.Getenv("COGNARA_TEST_HARD_EXIT_CHILD") != "1" {
		t.Skip("subprocess helper")
	}
	store, err := openHardExitStore(os.Getenv("TEST_TURN_STORAGE"), os.Getenv("TEST_TURN_DATA"))
	if err != nil {
		t.Fatal(err)
	}
	defer store.Close()
	// When the parent did not install a prepared model fixture, keep chat on the
	// deterministic validation-only branch (JSON/SQLite Open already pin this;
	// MySQL schema3+ still needs the relational republish path).
	if os.Getenv("TEST_TURN_MODEL_URL") == "" {
		if err = app.ForceValidationOnlyPublishedApp(context.Background(), store); err != nil {
			t.Fatal(err)
		}
	}
	key := []byte("hard-exit-signing-test-only")
	client := &cognitive.Client{ServiceToken: hardExitToken, SigningKey: key, BaseURL: os.Getenv("TEST_TURN_COGNITIVE_URL"), HTTP: &http.Client{Timeout: 30 * time.Second}}
	host := &api.Server{AllowDemoIdentities: true, Store: store, Client: client, ServiceToken: hardExitToken, SigningKey: key}
	if modelURL := os.Getenv("TEST_TURN_MODEL_URL"); modelURL != "" {
		a4 := newA4Fixture(t, key, hardExitToken)
		defer a4.Close()
		host.ABCBaseURL = a4.URL
		host.Models, err = agentruntime.New([]agentruntime.ModelConfig{{ID: "prepared-model", Name: "prepared protocol fixture", Model: "fixture", BaseURL: modelURL + "/v1", APIKeyEnv: "TEST_TURN_MODEL_KEY"}})
		if err != nil {
			t.Fatal(err)
		}
	}
	listener, err := net.Listen("tcp", os.Getenv("TEST_TURN_ADDRESS"))
	if err != nil {
		t.Fatal(err)
	}
	defer listener.Close()
	if err = http.Serve(listener, host.Handler()); err != nil {
		t.Fatal(err)
	}
}

func openHardExitStore(storage, path string) (*app.Store, error) {
	switch storage {
	case "sqlite":
		return app.OpenSQLite(path)
	case "mysql":
		return app.OpenMySQL(path)
	default:
		return app.Open(path)
	}
}

type hardExitProcess struct {
	cmd  *exec.Cmd
	done chan struct{}
}

func (p *hardExitProcess) stop(t *testing.T) {
	t.Helper()
	select {
	case <-p.done:
		return
	default:
	}
	_ = p.cmd.Process.Kill()
	select {
	case <-p.done:
	case <-time.After(10 * time.Second):
		t.Fatal("Go child did not exit after SIGKILL")
	}
}
func startHardExitProcess(t *testing.T, storage, path, address, cognitiveURL string) *hardExitProcess {
	t.Helper()
	binary, err := os.Executable()
	if err != nil {
		t.Fatal(err)
	}
	cmd := exec.Command(binary, "-test.run=^TestTurnHardExitProcessHelper$", "-test.count=1")
	cmd.Env = append(os.Environ(), "COGNARA_TEST_HARD_EXIT_CHILD=1", "TEST_TURN_STORAGE="+storage, "TEST_TURN_DATA="+path, "TEST_TURN_ADDRESS="+address, "TEST_TURN_COGNITIVE_URL="+cognitiveURL)
	log, err := os.CreateTemp(t.TempDir(), "go-child-*.log")
	if err != nil {
		t.Fatal(err)
	}
	cmd.Stdout, cmd.Stderr = log, log
	if err = cmd.Start(); err != nil {
		log.Close()
		t.Fatal(err)
	}
	p := &hardExitProcess{cmd: cmd, done: make(chan struct{})}
	go func() { _ = cmd.Wait(); close(p.done) }()
	t.Cleanup(func() { p.stop(t); log.Close() })
	client := &http.Client{Timeout: time.Second}
	deadline := time.Now().Add(15 * time.Second)
	for time.Now().Before(deadline) {
		select {
		case <-p.done:
			raw, _ := os.ReadFile(log.Name())
			t.Fatalf("child exited before readiness: %s", raw)
		default:
		}
		response, err := client.Get("http://" + address + "/ready")
		if err == nil {
			response.Body.Close()
			if response.StatusCode == 200 {
				return p
			}
		}
		time.Sleep(25 * time.Millisecond)
	}
	raw, _ := os.ReadFile(log.Name())
	t.Fatalf("Go child readiness timeout: %s", raw)
	return nil
}

func hardExitRequest(t *testing.T, base, identity, method, path string, body any, want int) []byte {
	t.Helper()
	var input io.Reader
	if body != nil {
		raw, err := json.Marshal(body)
		if err != nil {
			t.Fatal(err)
		}
		input = bytes.NewReader(raw)
	}
	request, err := http.NewRequest(method, base+path, input)
	if err != nil {
		t.Fatal(err)
	}
	request.Header.Set("Authorization", "Bearer "+identity)
	request.Header.Set("Content-Type", "application/json")
	response, err := (&http.Client{Timeout: 10 * time.Second}).Do(request)
	if err != nil {
		t.Fatal(err)
	}
	defer response.Body.Close()
	raw, err := io.ReadAll(response.Body)
	if err != nil {
		t.Fatal(err)
	}
	if response.StatusCode != want {
		t.Fatalf("%s %s: status=%d want=%d: %s", method, path, response.StatusCode, want, raw)
	}
	return raw
}
func hardExitState(t *testing.T, storage, path string) app.State {
	t.Helper()
	store, err := openHardExitStore(storage, path)
	if err != nil {
		t.Fatal(err)
	}
	defer store.Close()
	return store.Read()
}

// Advance only test data; production recovery has no early-expiry/reset endpoint.
func expireChatLease(t *testing.T, storage, path, id string) {
	t.Helper()
	store, err := openHardExitStore(storage, path)
	if err != nil {
		t.Fatal(err)
	}
	defer store.Close()
	if err = store.Update(func(st *app.State) error {
		v := st.Sessions[id]
		if v.RunLeaseID != "" {
			v.RunLeaseUntil = time.Now().Add(-time.Second).UnixMilli()
			st.Sessions[id] = v
		}
		return nil
	}); err != nil {
		t.Fatal(err)
	}
}

func TestTurnSIGKILLRecoveryAgainstRealDE(t *testing.T) {
	if os.Getenv("COGNARA_REQUIRE_FG_DE_TESTS") != "1" {
		t.Skip("set COGNARA_REQUIRE_FG_DE_TESTS=1 for real D/E")
	}
	storages := []string{"json", "sqlite"}
	if os.Getenv("COGNARA_REQUIRE_MYSQL_TESTS") == "1" {
		storages = append(storages, "mysql")
	}
	for _, storage := range storages {
		for _, completed := range []bool{true, false} {
			phase := "before_provider"
			if completed {
				phase = "after_provider"
			}
			t.Run(storage+"/"+phase, func(t *testing.T) {
				address := net.JoinHostPort("127.0.0.1", strconv.Itoa(freeTCPPort(t)))
				base := "http://" + address
				de, stopDE := startFgAPI(t, hardExitToken, base, t.TempDir(), "rules")
				defer stopDE()
				target, err := url.Parse(de)
				if err != nil {
					t.Fatal(err)
				}
				reached, release := make(chan struct{}), make(chan struct{})
				var releaseOnce, reachedOnce sync.Once
				releaseResponse := func() { releaseOnce.Do(func() { close(release) }) }
				var attempts, executions, lookups atomic.Int64
				reverse := httputil.NewSingleHostReverseProxy(target)
				reverse.ModifyResponse = func(response *http.Response) error {
					if response.Request.URL.Path == "/internal/v1/service-executions" {
						raw, err := io.ReadAll(response.Body)
						response.Body.Close()
						if err != nil {
							return err
						}
						if response.StatusCode != 200 {
							return nil
						}
						response.Body = io.NopCloser(bytes.NewReader(raw))
						executions.Add(1)
						reachedOnce.Do(func() { close(reached) })
						<-release
					}
					return nil
				}
				proxy := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
					if r.URL.Path == "/internal/v1/service-executions" {
						attempts.Add(1)
						if !completed {
							reachedOnce.Do(func() { close(reached) })
							<-release
							http.Error(w, "injected interruption", 503)
							return
						}
					}
					if r.URL.Path == "/internal/v1/execution-requests/lookup" {
						lookups.Add(1)
					}
					reverse.ServeHTTP(w, r)
				}))
				defer proxy.Close()
				defer releaseResponse()
				data := filepath.Join(t.TempDir(), "state")
				if storage == "mysql" {
					data = testsupport.MySQLDSN(t)
					if err := app.PrepareSchema9IntegrationDB(context.Background(), data); err != nil {
						t.Fatal(err)
					}
				}
				original := startHardExitProcess(t, storage, data, address, proxy.URL)
				raw := hardExitRequest(t, base, "demo-user", "POST", "/api/v1/cognitive/apps/channel-replenishment/sessions", map[string]any{}, 200)
				id := decode(t, raw)["session_id"].(string)
				requestDone := make(chan struct{})
				go func() {
					defer close(requestDone)
					req, _ := http.NewRequest("POST", base+"/api/v1/agent-chat/"+id, strings.NewReader(`{"query":"SO1002需求增加到350"}`))
					req.Header.Set("Authorization", "Bearer demo-user")
					req.Header.Set("Content-Type", "application/json")
					if resp, err := (&http.Client{Timeout: 20 * time.Second}).Do(req); err == nil {
						io.Copy(io.Discard, resp.Body)
						resp.Body.Close()
					}
				}()
				select {
				case <-reached:
				case <-time.After(15 * time.Second):
					releaseResponse()
					original.stop(t)
					t.Fatal("provider boundary not reached")
				}
				original.stop(t)
				status, ok := original.cmd.ProcessState.Sys().(syscall.WaitStatus)
				if !ok || !status.Signaled() || status.Signal() != syscall.SIGKILL {
					releaseResponse()
					t.Fatal("original process was not killed by SIGKILL")
				}
				releaseResponse()
				select {
				case <-requestDone:
				case <-time.After(5 * time.Second):
					t.Fatal("original HTTP request did not end")
				}
				before := hardExitState(t, storage, data)
				receipt := before.Sessions[id].PendingServiceTurn
				if receipt == nil || before.Sessions[id].ActiveTurnID == "" || len(before.Sessions[id].Messages) != 0 {
					t.Fatal("receipt not durable before kill")
				}
				expireChatLease(t, storage, data, id)
				restarted := startHardExitProcess(t, storage, data, address, proxy.URL)
				defer restarted.stop(t)
				hardExitRequest(t, base, "demo-outsider", "POST", "/api/v1/sessions/"+id+"/recover", map[string]any{}, 404)
				want := 409
				if completed {
					want = 200
				}
				hardExitRequest(t, base, "demo-user", "POST", "/api/v1/sessions/"+id+"/recover", map[string]any{}, want)
				after := hardExitState(t, storage, data)
				if len(after.Usage) != len(before.Usage) {
					t.Fatal("recovery duplicated usage")
				}
				if completed {
					session := after.Sessions[id]
					if len(session.Messages) != 2 || session.ActiveTurnID != "" || session.PendingServiceTurn != nil || !strings.Contains(session.Messages[1].Content, "336.6") {
						t.Fatal("completed execution not recovered")
					}
					if session.Messages[1].ID != receipt.AssistantMessageID || session.Messages[1].TurnID != receipt.TurnID {
						t.Fatal("recovery changed original message/turn")
					}
					hardExitRequest(t, base, "demo-user", "POST", "/api/v1/sessions/"+id+"/recover", map[string]any{}, 200)
					hardExitRequest(t, base, "demo-user", "GET", "/api/v1/sessions/continue-stream/"+id+"?message_id="+receipt.AssistantMessageID, nil, 200)
					count := 0
					for _, event := range after.Audit {
						if event.Action == "application.turn" && event.Outcome == "success" {
							count++
						}
					}
					if count != 1 || executions.Load() != 1 {
						t.Fatal("completed execution or event duplicated")
					}
				} else {
					if after.Sessions[id].ActiveTurnID == "" || after.Sessions[id].PendingServiceTurn == nil || len(after.Sessions[id].Messages) != 0 || executions.Load() != 0 {
						t.Fatal("unknown execution released or fabricated result")
					}
					hardExitRequest(t, base, "demo-user", "POST", "/api/v1/agent-chat/"+id, map[string]string{"query": "SO1002需求增加到350"}, 409)
				}
				if attempts.Load() != 1 || lookups.Load() != 1 {
					t.Fatal("recovery resubmitted business or unauthorized lookup")
				}
			})
		}
	}
}
