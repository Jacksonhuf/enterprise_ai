package api_test

import (
	"bytes"
	"context"
	"crypto/sha256"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net"
	"net/http"
	"net/http/httptest"
	"os"
	"os/exec"
	"path/filepath"
	"reflect"
	"runtime"
	"strings"
	"testing"
	"time"

	agentruntime "github.com/Tencent/WeKnora/internal/platform/adapters/runtime"
	api "github.com/Tencent/WeKnora/internal/platform/api"
	app "github.com/Tencent/WeKnora/internal/platform/applications"
	"github.com/Tencent/WeKnora/internal/platform/connectors/cognitive"
	"github.com/Tencent/WeKnora/internal/platform/governance"
)

func repoRoot(t *testing.T) string {
	t.Helper()
	_, file, _, ok := runtime.Caller(0)
	if !ok {
		t.Fatal("runtime.Caller")
	}
	root := filepath.Clean(filepath.Join(filepath.Dir(file), "..", "..", "..", "..", ".."))
	if _, err := os.Stat(filepath.Join(root, "ontoexec", "app", "fg_api.py")); err != nil {
		t.Fatalf("ontoexec not found at %s: %v", root, err)
	}
	return root
}

func freeTCPPort(t *testing.T) int {
	t.Helper()
	l, err := net.Listen("tcp", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	port := l.Addr().(*net.TCPAddr).Port
	l.Close()
	return port
}

func startFgAPI(t *testing.T, token string, fgCallbackURL string, dataDir string, downstream string, a4URLs ...string) (deURL string, stop func()) {
	t.Helper()
	root := repoRoot(t)
	upstreamDir := filepath.Join(dataDir, "upstream_src")
	if err := os.MkdirAll(upstreamDir, 0o755); err != nil {
		t.Fatal(err)
	}
	upstreamSQL, err := os.ReadFile(filepath.Join(root, "ontoexec", "data", "upstream_src", "create-database.sql"))
	if err != nil {
		t.Fatalf("read upstream supply-chain SQL fixture: %v", err)
	}
	if err = os.WriteFile(filepath.Join(upstreamDir, "create-database.sql"), upstreamSQL, 0o644); err != nil {
		t.Fatal(err)
	}
	port := freeTCPPort(t)
	if downstream == "" {
		downstream = "rules"
	}
	env := append(os.Environ(),
		"COGNARA_SERVICE_TOKEN="+token,
		"DE_FG_URL="+strings.TrimRight(fgCallbackURL, "/"),
		"DE_DATA_DIR="+dataDir,
		"DE_UPSTREAM_DIR="+dataDir,
		"DE_FG_DOWNSTREAM="+downstream,
	)
	if len(a4URLs) > 0 && strings.TrimSpace(a4URLs[0]) != "" {
		env = append(env, "DE_A4_MODE=abc", "DE_A4_URL="+a4URLs[0])
	}
	initCommand := exec.Command("python3", "-m", "app.init_db")
	initCommand.Dir = filepath.Join(root, "ontoexec")
	initCommand.Env = env
	if output, err := initCommand.CombinedOutput(); err != nil {
		t.Fatalf("fg_api data initialization failed: %v: %s", err, output)
	}
	cmd := exec.Command("python3", "-m", "uvicorn", "app.fg_api:app", "--host", "127.0.0.1", fmt.Sprintf("--port=%d", port))
	cmd.Dir = filepath.Join(root, "ontoexec")
	cmd.Env = env
	log, err := os.CreateTemp(t.TempDir(), "fg-api-*.log")
	if err != nil {
		t.Fatal(err)
	}
	cmd.Stdout = log
	cmd.Stderr = log
	if err := cmd.Start(); err != nil {
		log.Close()
		t.Fatal(err)
	}
	deURL = fmt.Sprintf("http://127.0.0.1:%d", port)
	deadline := time.Now().Add(30 * time.Second)
	ready := false
	for time.Now().Before(deadline) {
		resp, err := http.Get(deURL + "/healthz")
		if err == nil {
			resp.Body.Close()
			if resp.StatusCode == 200 {
				ready = true
				break
			}
		}
		time.Sleep(200 * time.Millisecond)
	}
	if !ready {
		_ = cmd.Process.Kill()
		_, _ = cmd.Process.Wait()
		log.Close()
		raw, _ := os.ReadFile(log.Name())
		t.Fatalf("fg_api health timeout: %s", raw)
	}
	logName := log.Name()
	return deURL, func() {
		if cmd.Process != nil {
			_ = cmd.Process.Kill()
			_, _ = cmd.Process.Wait()
		}
		log.Close()
		if t.Failed() {
			raw, _ := os.ReadFile(logName)
			t.Logf("fg_api log:\n%s", raw)
		}
	}
}

func setupDE(t *testing.T) *fixture {
	t.Helper()
	return setupDEWithDownstream(t, "rules")
}

func setupDEWithDownstream(t *testing.T, downstream string) *fixture {
	t.Helper()
	if os.Getenv("COGNARA_REQUIRE_FG_DE_TESTS") != "1" {
		t.Skip("D/E integration gated; set COGNARA_REQUIRE_FG_DE_TESTS=1")
	}
	if _, err := exec.LookPath("python3"); err != nil {
		t.Skip("python3 required for D/E integration")
	}
	st, e := app.Open(filepath.Join(t.TempDir(), "state.json"))
	if e != nil {
		t.Fatal(e)
	}
	token := "fg-de-integration-token"
	key := []byte("test-key-not-production")
	c := &cognitive.Client{ServiceToken: token, SigningKey: key, ContractCaptureProvider: "de-fg-api"}
	s := &api.Server{AllowDemoIdentities: true, Store: st, Client: c, ServiceToken: token, SigningKey: key}
	h := httptest.NewServer(capture(s.Handler()))
	a4 := newA4Fixture(t, key, token)
	s.ABCBaseURL = a4.URL
	dataDir := t.TempDir()
	deURL, stopDE := startFgAPI(t, token, h.URL, dataDir, downstream, a4.URL)
	c.BaseURL = deURL
	t.Cleanup(func() {
		stopDE()
		h.Close()
		a4.Close()
	})
	f := &fixture{t, st, h, c, s}
	forceValidationOnlyModel(t, f)
	return f
}

func runSO1002Chain(t *testing.T, f *fixture) {
	t.Helper()
	a := f.store.Read().Apps["channel-replenishment"]
	check := decode(t, f.request("demo-engineer", "POST", "/api/v1/cognitive/apps/"+a.ID+"/release-checks", map[string]any{"expected_draft_revision": a.Revision}, 200))
	if check["status"] != "PASS" {
		t.Fatal(check)
	}
	id := f.session()
	out := f.request("demo-user", "POST", "/api/v1/agent-chat/"+id, map[string]string{"query": "SO1002需求增加到350后，有多少物料缺口？"}, 200)
	if !bytes.Contains(out, []byte("276.6")) || !bytes.Contains(out, []byte("336.6")) {
		t.Fatalf("unexpected D/E business result: %s", out)
	}
	msgs := decode(t, f.request("demo-user", "GET", "/api/v1/messages/"+id+"/load?limit=200", nil, 200))["data"].([]any)
	if len(msgs) != 2 {
		t.Fatal(msgs)
	}
	answer := msgs[1].(map[string]any)
	eid := answer["execution_id"].(string)
	if eid == "" {
		t.Fatal("missing execution_id from D/E chain")
	}
	mid := answer["id"].(string)
	path := "/api/v1/cognitive/evidence/" + eid
	query := "?session_id=" + id + "&message_id=" + mid
	evidence := decode(t, f.request("demo-user", "GET", path+query, nil, 200))
	graph := decode(t, f.request("demo-user", "GET", path+"/graph"+query, nil, 200))
	refs, _ := graph["evidence_refs"].([]any)
	if evidence["execution_id"] != eid || graph["execution_id"] != eid || graph["read_only"] != true || len(refs) == 0 {
		t.Fatal("missing or mismatched execution evidence")
	}
	f.request("demo-user", "GET", path+"/graph"+query+"-other", nil, 404)
	f.request("demo-outsider", "GET", path+"/graph"+query, nil, 404)
}

func runExtendedContractCapture(t *testing.T, f *fixture) {
	t.Helper()
	f.request("demo-admin", "GET", "/api/v1/cognitive/governance/status", nil, 200)

	p, _ := governance.DemoIdentity("demo-user")
	p.ApplicationID = "channel-replenishment"
	p.ReleaseID = "release-seed-1"
	p.TurnID = "capture-lookup-turn"
	p.Purpose = "application_turn"
	body := map[string]any{
		"capability_type": "BASIC_RULE",
		"target":          map[string]string{"asset_id": validationRuleAssetID},
		"payload": map[string]any{
			"rule_ref": "rule.fg.so1002_replenishment",
			"inputs":   map[string]any{"order_id": "SO1002", "target_quantity": 350},
		},
		"execution_options": map[string]int{"max_rows": 100},
		"principal_context": principalContextBody(p),
		"correlation_context": map[string]string{
			"turn_id": p.TurnID, "application_release_id": p.ReleaseID,
			"assistant_message_id": "capture-lookup-msg", "tool_call_id": "capture-lookup-tool",
		},
	}
	const key = "capture-recovery-key"
	if _, err := f.client.Do(context.Background(), p, "POST", "/internal/v1/executions", body, key); err != nil {
		t.Fatal(err)
	}
	canonical, err := json.Marshal(body)
	if err != nil {
		t.Fatal(err)
	}
	sum := sha256.Sum256(canonical)
	recovery := p
	recovery.Purpose = "execution_recovery"
	lookupBody := map[string]any{
		"operation": "DIRECT_EXECUTION", "idempotency_key": key,
		"request_digest": fmt.Sprintf("sha256:%x", sum),
	}
	if _, err = f.client.Do(context.Background(), recovery, "POST", "/internal/v1/execution-requests/lookup", lookupBody, ""); err != nil {
		t.Fatal(err)
	}

	cancel := p
	cancel.Purpose = "execution_cancel"
	for _, path := range []string{
		"/internal/v1/executions/capture-missing/cancel",
		"/internal/v1/service-executions/capture-missing/cancel",
	} {
		_, err = f.client.Do(context.Background(), cancel, "POST", path, map[string]string{"reason": "user_stop"}, "")
		var remote *cognitive.RemoteError
		if !errors.As(err, &remote) || remote.Status != http.StatusNotFound {
			t.Fatalf("cancel capture path %s: %v", path, err)
		}
	}
}

func TestFGDESO1002ReleaseChatEvidenceChain(t *testing.T) {
	runSO1002Chain(t, setupDE(t))
}

func TestFGDEUnsignedExecutionDenied(t *testing.T) {
	f := setupDE(t)
	body, _ := json.Marshal(map[string]any{})
	resp, err := http.Post(f.client.BaseURL+"/internal/v1/executions", "application/json", bytes.NewReader(body))
	if err != nil {
		t.Fatal(err)
	}
	defer resp.Body.Close()
	if resp.StatusCode < 400 {
		b, _ := io.ReadAll(resp.Body)
		t.Fatalf("unsigned discover should fail: %d %s", resp.StatusCode, b)
	}
}

func TestFGDERevocationAndIsolation(t *testing.T) {
	f := setupDE(t)
	id := f.session()
	path := "/api/v1/agent-chat/" + id
	out := f.request("demo-user", "POST", path, map[string]string{"query": "SO1002需求增加到350后，有多少物料缺口？"}, 200)
	if !bytes.Contains(out, []byte("276.6")) {
		t.Fatal(string(out))
	}
	msgs := decode(t, f.request("demo-user", "GET", "/api/v1/messages/"+id+"/load?limit=200", nil, 200))["data"].([]any)
	answer := msgs[1].(map[string]any)
	evidence := "/api/v1/cognitive/evidence/" + answer["execution_id"].(string) + "?session_id=" + id + "&message_id=" + answer["id"].(string)
	f.request("demo-outsider", "GET", evidence, nil, 404)
	beforeDenied := f.store.Read()
	var gid string
	for _, g := range f.store.Read().Grants {
		if g.Action == "service.invoke" && g.ResourceID == "replenishment-gap" {
			gid = g.ID
		}
	}
	f.request("demo-admin", "DELETE", "/api/v1/cognitive/governance/grants/"+gid, nil, 200)
	f.request("demo-user", "POST", path, map[string]string{"query": "SO1002需求增加到350"}, 403)
	f.request("demo-user", "GET", evidence, nil, 403)
	if len(f.store.Read().Sessions[id].Messages) != 2 {
		t.Fatal("denied turn must not append assistant output")
	}
	afterDenied := f.store.Read()
	if !reflect.DeepEqual(beforeDenied.Usage, afterDenied.Usage) {
		t.Fatal("denied turn must not create usage")
	}
	if !reflect.DeepEqual(beforeDenied.Outbox, afterDenied.Outbox) {
		t.Fatal("denied turn must not create outbox events")
	}
}

func TestFGDEInvalidOrderSkipsCalculation(t *testing.T) {
	f := setupDE(t)
	id := f.session()
	f.request("demo-user", "POST", "/api/v1/agent-chat/"+id, map[string]string{"query": "SO1002需求增加到350"}, 200)
	out := f.request("demo-user", "POST", "/api/v1/agent-chat/"+id, map[string]string{"query": "需求改为0"}, 200)
	if bytes.Contains(out, []byte("276.6")) || !bytes.Contains(out, []byte("未执行计算")) {
		t.Fatal(string(out))
	}
}

func TestFGDEServiceDiscoverListsReplenishmentGap(t *testing.T) {
	f := setupDE(t)
	before := f.store.Read()
	listing := decode(t, f.request("demo-engineer", "GET", "/api/v1/cognitive/selectors/services?query=补货&limit=1", nil, 200))
	items := listing["items"].([]any)
	if len(items) != 1 {
		t.Fatal(listing)
	}
	service := items[0].(map[string]any)
	if service["service_id"] != "replenishment-gap" || service["service_version"] != "v1.1" {
		t.Fatal(service)
	}
	input := service["input_schema"].(map[string]any)
	props := input["properties"].(map[string]any)
	qty := props["target_quantity"].(map[string]any)
	if qty["type"] != "integer" || qty["minimum"] != float64(1) {
		t.Fatal(qty)
	}
	f.request("demo-user", "GET", "/api/v1/cognitive/selectors/services", nil, 403)
	after := f.store.Read()
	if !reflect.DeepEqual(before.Usage, after.Usage) || !reflect.DeepEqual(before.Sessions, after.Sessions) {
		t.Fatal("service discover must not execute or bill")
	}
}

func TestFGDEModelAgentCallServiceUsesDE(t *testing.T) {
	f := setupDE(t)
	t.Setenv("SSRF_WHITELIST", "127.0.0.1")
	t.Setenv("COGNARA_DE_MODEL_KEY", "de-model-fixture")
	provider := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		var req struct {
			Messages []map[string]any `json:"messages"`
		}
		json.NewDecoder(r.Body).Decode(&req)
		hasTool := false
		for _, m := range req.Messages {
			if m["role"] == "tool" {
				hasTool = true
			}
		}
		w.Header().Set("Content-Type", "text/event-stream")
		if !hasTool {
			fmt.Fprint(w, `data: {"choices":[{"index":0,"delta":{"tool_calls":[{"index":0,"id":"de-tool","type":"function","function":{"name":"cognitive_call_service","arguments":"{\"service_id\":\"replenishment-gap\",\"arguments\":{\"order_id\":\"SO1002\",\"target_quantity\":350}}"}}]},"finish_reason":"tool_calls"}]}`+"\n\n")
		} else {
			fmt.Fprint(w, `data: {"choices":[{"index":0,"delta":{"content":"芯片原始缺口276.6。"},"finish_reason":"stop"}]}`+"\n\n")
		}
		fmt.Fprint(w, "data: [DONE]\n\n")
	}))
	defer provider.Close()
	models, err := agentruntime.New([]agentruntime.ModelConfig{{ID: "de-model", Name: "D/E 联调模型夹具", Model: "fixture", BaseURL: provider.URL + "/v1", APIKeyEnv: "COGNARA_DE_MODEL_KEY", HTTP: provider.Client()}})
	if err != nil {
		t.Fatal(err)
	}
	f.server.Models = models
	if err = f.store.Update(func(st *app.State) error {
		a := st.Apps["channel-replenishment"]
		rel, _ := app.Current(a)
		rel.ID = "de-model-release"
		rel.Config.ModelPrompt.ModelID = "de-model"
		a.Releases = append(a.Releases, rel)
		a.CurrentReleaseID = &rel.ID
		st.Apps[a.ID] = a
		return nil
	}); err != nil {
		t.Fatal(err)
	}
	id := f.session()
	out := f.request("demo-user", "POST", "/api/v1/agent-chat/"+id, map[string]string{"query": "核查SO1002增加到350的原始缺口"}, 200)
	if !bytes.Contains(out, []byte("276.6")) {
		t.Fatal(string(out))
	}
}

func TestFGDEIncompatibleServiceVersionBlocksRelease(t *testing.T) {
	f := setupDE(t)
	before := f.store.Read().Apps["channel-replenishment"]
	cfg := before.Draft
	cfg.CapabilityRefs.ServiceRefs = []app.ServiceRef{{ServiceID: "replenishment-gap", Version: "v9.9"}}
	raw, _ := json.Marshal(cfg)
	body := map[string]any{}
	json.Unmarshal(raw, &body)
	body["expected_draft_revision"] = before.Revision
	f.request("demo-engineer", "PUT", "/api/v1/cognitive/apps/"+before.ID, body, 200)
	rev := f.store.Read().Apps[before.ID].Revision
	check := decode(t, f.request("demo-engineer", "POST", "/api/v1/cognitive/apps/"+before.ID+"/release-checks", map[string]any{"expected_draft_revision": rev}, 200))
	if check["status"] != "BLOCKED" {
		t.Fatal(check)
	}
}

func TestFGDEExecutionRuleDirectInvoke(t *testing.T) {
	f := setupDE(t)
	// Exercises the formal B2_RULE A4 asset and its controlled rule handler.
	f.client.ContractCaptureProvider = ""
	p, _ := governance.DemoIdentity("demo-user")
	p.ApplicationID = "channel-replenishment"
	p.ReleaseID = "release-seed-1"
	p.TurnID = "de-exec-turn"
	p.Purpose = "application_turn"
	body := map[string]any{
		"capability_type": "BASIC_RULE",
		"target":          map[string]string{"asset_id": validationRuleAssetID},
		"payload": map[string]any{
			"rule_ref": "rule.fg.so1002_replenishment",
			"inputs":   map[string]any{"order_id": "SO1002", "target_quantity": 350},
		},
		"execution_options": map[string]int{"max_rows": 100},
		"principal_context": principalContextBody(p),
		"correlation_context": map[string]string{
			"turn_id": p.TurnID, "application_release_id": p.ReleaseID, "assistant_message_id": "msg-de-exec", "tool_call_id": "tool-de-exec",
		},
	}
	raw, err := f.client.Do(context.Background(), p, "POST", "/internal/v1/executions", body, "de-exec-key")
	if err != nil {
		t.Fatal(err)
	}
	if !bytes.Contains(raw, []byte("276.6")) {
		t.Fatalf("%s", raw)
	}
}

func TestFGDECognitiveUnreachableBlocksReleaseAndChat(t *testing.T) {
	f := setupDE(t)
	dead := fmt.Sprintf("http://127.0.0.1:%d", freeTCPPort(t))
	f.client.BaseURL = dead
	a := f.store.Read().Apps["channel-replenishment"]
	before := f.store.Read()
	f.request("demo-engineer", "POST", "/api/v1/cognitive/apps/"+a.ID+"/release-checks", map[string]any{"expected_draft_revision": a.Revision}, 503)
	id := f.session()
	f.request("demo-user", "POST", "/api/v1/agent-chat/"+id, map[string]string{"query": "SO1002需求增加到350"}, 503)
	after := f.store.Read()
	if len(after.Sessions[id].Messages) != 0 {
		t.Fatal("failed turn must not persist messages")
	}
	if !reflect.DeepEqual(before.Usage, after.Usage) {
		t.Fatal("unreachable D/E must not create usage")
	}
	if !reflect.DeepEqual(before.Outbox, after.Outbox) {
		t.Fatal("unreachable D/E must not create outbox events")
	}
}

func TestFGDECognitiveClientTimeout(t *testing.T) {
	for _, name := range []string{"before_headers", "partial_body"} {
		t.Run(name, func(t *testing.T) {
			f := setupDE(t)
			stalled := make(chan struct{}, 1)
			release := make(chan struct{})
			slow := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
				if name == "partial_body" {
					w.Header().Set("Content-Type", "application/json")
					w.WriteHeader(http.StatusOK)
					if _, err := io.WriteString(w, `{"status":"SUCCESS","result":`); err != nil {
						return
					}
					if err := http.NewResponseController(w).Flush(); err != nil {
						return
					}
				}
				select {
				case stalled <- struct{}{}:
				default:
				}
				select {
				case <-r.Context().Done():
				case <-release:
				}
			}))
			defer slow.Close()
			defer close(release)

			f.client.BaseURL = slow.URL
			f.client.HTTP = &http.Client{Timeout: time.Second}
			before := f.store.Read()
			id := f.session()
			f.request("demo-user", "POST", "/api/v1/agent-chat/"+id, map[string]string{"query": "SO1002需求增加到350"}, 503)
			select {
			case <-stalled:
			default:
				t.Fatal("D/E handler did not enter the intended stall before the timeout")
			}
			after := f.store.Read()
			if messages := after.Sessions[id].Messages; len(messages) != 0 {
				t.Fatalf("timeout must not commit chat messages: got %d", len(messages))
			}
			if !reflect.DeepEqual(before.Usage, after.Usage) {
				t.Fatal("timeout must not create usage")
			}
			if !reflect.DeepEqual(before.Outbox, after.Outbox) {
				t.Fatal("timeout must not create outbox events")
			}
		})
	}
}

func TestFGDEUnknownOrderRejectedByService(t *testing.T) {
	f := setupDE(t)
	p, _ := governance.DemoIdentity("demo-user")
	p.ApplicationID = "channel-replenishment"
	p.ReleaseID = "release-seed-1"
	p.TurnID = "de-unknown-order"
	p.Purpose = "application_turn"
	body := map[string]any{
		"service_ref": map[string]string{"service_id": "replenishment-gap", "version": "v1.1"},
		"channel":     "INTERNAL_APPLICATION",
		"arguments":   map[string]any{"order_id": "SO1999", "target_quantity": 350},
		"correlation_context": map[string]string{
			"turn_id": p.TurnID, "application_release_id": p.ReleaseID,
			"assistant_message_id": "msg-unknown", "tool_call_id": "tool-unknown",
		},
	}
	_, err := f.client.Do(context.Background(), p, "POST", "/internal/v1/service-executions", body, "unknown-order-key")
	remote, ok := err.(*cognitive.RemoteError)
	if !ok || remote.Status != 400 {
		t.Fatalf("unexpected error: %T %v", err, err)
	}
	if !strings.Contains(remote.Body, "INVALID_REQUEST") {
		t.Fatalf("%s", remote.Body)
	}
}

func TestFGDECallbackUnreachableDeniesSignedCall(t *testing.T) {
	if os.Getenv("COGNARA_REQUIRE_FG_DE_TESTS") != "1" {
		t.Skip("D/E integration gated; set COGNARA_REQUIRE_FG_DE_TESTS=1")
	}
	st, e := app.Open(filepath.Join(t.TempDir(), "state.json"))
	if e != nil {
		t.Fatal(e)
	}
	token := "fg-de-callback-dead-token"
	key := []byte("test-key-not-production")
	c := &cognitive.Client{ServiceToken: token, SigningKey: key, ContractCaptureProvider: "de-fg-api"}
	s := &api.Server{AllowDemoIdentities: true, Store: st, Client: c, ServiceToken: token, SigningKey: key}
	h := httptest.NewServer(capture(s.Handler()))
	defer h.Close()
	dead := fmt.Sprintf("http://127.0.0.1:%d", freeTCPPort(t))
	dataDir := t.TempDir()
	deURL, stopDE := startFgAPI(t, token, dead, dataDir, "rules")
	defer stopDE()
	c.BaseURL = deURL
	p, _ := governance.DemoIdentity("demo-user")
	p.ApplicationID = "channel-replenishment"
	p.ReleaseID = "release-seed-1"
	p.TurnID = "callback-dead-turn"
	p.Purpose = "application_turn"
	body := map[string]any{
		"service_ref": map[string]string{"service_id": "replenishment-gap", "version": "v1.1"},
		"channel":     "INTERNAL_APPLICATION",
		"arguments":   map[string]any{"order_id": "SO1002", "target_quantity": 350},
		"correlation_context": map[string]string{
			"turn_id": p.TurnID, "application_release_id": p.ReleaseID,
			"assistant_message_id": "msg-dead", "tool_call_id": "tool-dead",
		},
	}
	_, err := c.Do(context.Background(), p, "POST", "/internal/v1/service-executions", body, "callback-dead-key")
	remote, ok := err.(*cognitive.RemoteError)
	if !ok || remote.Status != 403 {
		t.Fatalf("unexpected: %T %v", err, err)
	}
}

func TestFGDEServiceExecutionDeliversUsageToFG(t *testing.T) {
	f := setupDE(t)
	before := len(f.store.Read().Usage)
	runSO1002Chain(t, f)
	after := len(f.store.Read().Usage)
	if after <= before {
		t.Fatalf("usage events not recorded: before=%d after=%d", before, after)
	}
}

func TestFGDEIntegratedDownstreamSO1002Chain(t *testing.T) {
	if os.Getenv("COGNARA_REQUIRE_FG_DE_TESTS") != "1" {
		t.Skip("D/E integration gated; set COGNARA_REQUIRE_FG_DE_TESTS=1")
	}
	st, e := app.Open(filepath.Join(t.TempDir(), "state.json"))
	if e != nil {
		t.Fatal(e)
	}
	token := "fg-de-integrated-token"
	key := []byte("test-key-not-production")
	c := &cognitive.Client{ServiceToken: token, SigningKey: key, ContractCaptureProvider: "de-fg-api"}
	s := &api.Server{AllowDemoIdentities: true, Store: st, Client: c, ServiceToken: token, SigningKey: key}
	h := httptest.NewServer(capture(s.Handler()))
	defer h.Close()
	a4 := newA4Fixture(t, key, token)
	defer a4.Close()
	s.ABCBaseURL = a4.URL
	dataDir := t.TempDir()
	deURL, stopDE := startFgAPI(t, token, h.URL, dataDir, "integrated")
	defer stopDE()
	c.BaseURL = deURL
	f := &fixture{t, st, h, c, s}
	forceValidationOnlyModel(t, f)
	runSO1002Chain(t, f)
}

func TestFGDESO1002NoGapLowQuantity(t *testing.T) {
	f := setupDE(t)
	id := f.session()
	out := f.request("demo-user", "POST", "/api/v1/agent-chat/"+id, map[string]string{"query": "SO1002需求增加到5后，有多少物料缺口？"}, 200)
	if bytes.Contains(out, []byte("276.6")) {
		t.Fatal(string(out))
	}
	if !bytes.Contains(out, []byte("原始缺口0")) {
		t.Fatal(string(out))
	}
}

func TestFGDEExecutionLookupAfterService(t *testing.T) {
	f := setupDE(t)
	p, _ := governance.DemoIdentity("demo-user")
	p.ApplicationID = "channel-replenishment"
	p.ReleaseID = "release-seed-1"
	p.TurnID = "de-lookup-turn"
	p.Purpose = "application_turn"
	body := map[string]any{
		"service_ref": map[string]string{"service_id": "replenishment-gap", "version": "v1.1"},
		"channel":     "INTERNAL_APPLICATION",
		"arguments":   map[string]any{"order_id": "SO1002", "target_quantity": 350},
		"correlation_context": map[string]string{
			"turn_id": p.TurnID, "application_release_id": p.ReleaseID,
			"assistant_message_id": "lookup-msg", "tool_call_id": "lookup-tool",
		},
	}
	key := "de-lookup-service-key"
	first, err := f.client.Do(context.Background(), p, "POST", "/internal/v1/service-executions", body, key)
	if err != nil || !bytes.Contains(first, []byte("276.6")) {
		t.Fatalf("%v %s", err, first)
	}
	canonical, _ := json.Marshal(body)
	sum := sha256.Sum256(canonical)
	recovery := p
	recovery.Purpose = "execution_recovery"
	lookupBody := map[string]any{
		"operation": "SERVICE_EXECUTION", "idempotency_key": key,
		"request_digest": fmt.Sprintf("sha256:%x", sum),
	}
	raw, err := f.client.Do(context.Background(), recovery, "POST", "/internal/v1/execution-requests/lookup", lookupBody, "")
	if err != nil || !bytes.Contains(raw, []byte("COMPLETED")) || !bytes.Contains(raw, []byte("276.6")) {
		t.Fatalf("%v %s", err, raw)
	}
}

func TestFGDEUnknownExecutionCancelFailsClosed(t *testing.T) {
	f := setupDE(t)
	p, _ := governance.DemoIdentity("demo-user")
	p.ApplicationID = "channel-replenishment"
	p.ReleaseID = "release-seed-1"
	p.TurnID = "turn-cancel-unknown"
	p.Purpose = "execution_cancel"
	raw, err := f.client.Do(context.Background(), p, "POST", "/internal/v1/executions/exe_fake/cancel", map[string]any{"reason": "user_stop"}, "")
	var remote *cognitive.RemoteError
	if !errors.As(err, &remote) || remote.Status != 404 || !strings.Contains(remote.Body, "ASSET_UNAVAILABLE") {
		t.Fatalf("unknown cancellation must fail closed: %v %s", err, raw)
	}
}

func TestFGGovernanceOutboxShowsCounts(t *testing.T) {
	f := setup(t)
	if f.store.Dialect() == "mysql" {
		t.Skip("governance outbox list seed uses JSON store path")
	}
	id := f.session()
	f.request("demo-user", "POST", "/api/v1/agent-chat/"+id, map[string]string{"query": "SO1002需求增加到350"}, 200)
	out := decode(t, f.request("demo-admin", "GET", "/api/v1/cognitive/governance/outbox", nil, 200))
	if out["pending_count"].(float64) < 1 {
		t.Fatal(out)
	}
}

func TestFGDEContractCaptureCoverage(t *testing.T) {
	if os.Getenv("COGNARA_REQUIRE_FG_DE_TESTS") != "1" {
		t.Skip("D/E integration gated")
	}
	capture := filepath.Join(t.TempDir(), "de-contract.jsonl")
	t.Setenv("COGNARA_CONTRACT_CAPTURE", capture)
	f := setupDE(t)
	f.request("demo-engineer", "GET", "/api/v1/cognitive/selectors/assets?limit=5", nil, 200)
	f.request("demo-engineer", "GET", "/api/v1/cognitive/selectors/assets/chip-gap-metric/context?level=STANDARD", nil, 200)
	f.request("demo-engineer", "GET", "/api/v1/cognitive/selectors/services?query=补货&limit=1", nil, 200)
	p, _ := governance.DemoIdentity("demo-user")
	p.ApplicationID = "channel-replenishment"
	p.ReleaseID = "release-seed-1"
	p.TurnID = "capture-exec-turn"
	p.Purpose = "application_turn"
	execBody := map[string]any{
		"capability_type": "BASIC_RULE",
		"target":          map[string]string{"asset_id": validationRuleAssetID},
		"payload": map[string]any{
			"rule_ref": "rule.fg.so1002_replenishment",
			"inputs":   map[string]any{"order_id": "SO1002", "target_quantity": 350},
		},
		"execution_options": map[string]int{"max_rows": 100},
		"principal_context": principalContextBody(p),
		"correlation_context": map[string]string{
			"turn_id": p.TurnID, "application_release_id": p.ReleaseID, "assistant_message_id": "capture-msg", "tool_call_id": "capture-tool",
		},
	}
	if _, err := f.client.Do(context.Background(), p, "POST", "/internal/v1/executions", execBody, "capture-exec-key"); err != nil {
		t.Fatal(err)
	}
	runExtendedContractCapture(t, f)
	runSO1002Chain(t, f)
	f.server.PlatformURL = f.host.URL
	f.request("demo-admin", "POST", "/api/v1/cognitive/governance/outbox/flush", map[string]any{}, 200)
	root := repoRoot(t)
	cmd := exec.Command("python3", filepath.Join(root, "scripts", "validate-fg-de-contract-coverage.py"), capture)
	cmd.Dir = root
	cmd.Env = append(os.Environ(), "COGNARA_REQUIRE_FG_DE_EXTENDED=1")
	out, err := cmd.CombinedOutput()
	if err != nil {
		t.Fatalf("%s\n%s", err, out)
	}
	t.Log(string(out))
}
