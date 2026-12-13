package api_test

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net/http"
	"net/http/httptest"
	"os"
	"os/exec"
	"path/filepath"
	"reflect"
	"strings"
	"sync"
	"sync/atomic"
	"testing"
	"time"

	api "github.com/Tencent/WeKnora/internal/platform/api"
	app "github.com/Tencent/WeKnora/internal/platform/applications"
	"github.com/Tencent/WeKnora/internal/platform/connectors/cognitive"
	"github.com/Tencent/WeKnora/internal/platform/governance"
)

type r19DualProcessEnv struct {
	*fixture
	dataDir string
	fgURL   string
	deURL   string
	token   string
}

func startOntoexecAppWithEnv(
	t *testing.T,
	asgiApp string,
	dataDir string,
	extraEnv []string,
	postInitPython string,
) (baseURL string, stop func()) {
	t.Helper()
	root := repoRoot(t)
	port := freeTCPPort(t)
	upstreamDir := filepath.Join(dataDir, "upstream_src")
	if err := os.MkdirAll(upstreamDir, 0o755); err != nil {
		t.Fatal(err)
	}
	sqlBytes, err := os.ReadFile(filepath.Join(root, "ontoexec", "data", "upstream_src", "create-database.sql"))
	if err != nil {
		t.Fatalf("read upstream supply-chain SQL fixture: %v", err)
	}
	if err := os.WriteFile(filepath.Join(upstreamDir, "create-database.sql"), sqlBytes, 0o644); err != nil {
		t.Fatal(err)
	}
	env := append([]string{}, os.Environ()...)
	env = append(env, "DE_DATA_DIR="+dataDir, "DE_UPSTREAM_DIR="+dataDir)
	env = append(env, extraEnv...)

	initCmd := exec.Command("python3", "-m", "app.init_db")
	initCmd.Dir = filepath.Join(root, "ontoexec")
	initCmd.Env = env
	if output, err := initCmd.CombinedOutput(); err != nil {
		t.Fatalf("%s init_db failed: %v: %s", asgiApp, err, output)
	}
	if strings.TrimSpace(postInitPython) != "" {
		prepCmd := exec.Command("python3", "-c", postInitPython)
		prepCmd.Dir = filepath.Join(root, "ontoexec")
		prepCmd.Env = env
		if output, err := prepCmd.CombinedOutput(); err != nil {
			t.Fatalf("%s post-init failed: %v: %s", asgiApp, err, output)
		}
	}

	cmd := exec.Command("python3", "-m", "uvicorn", asgiApp, "--host", "127.0.0.1", fmt.Sprintf("--port=%d", port))
	cmd.Dir = filepath.Join(root, "ontoexec")
	cmd.Env = env
	logFile, err := os.CreateTemp(t.TempDir(), "r19-uvicorn-*.log")
	if err != nil {
		t.Fatal(err)
	}
	cmd.Stdout = logFile
	cmd.Stderr = logFile
	if err := cmd.Start(); err != nil {
		logFile.Close()
		t.Fatal(err)
	}

	baseURL = fmt.Sprintf("http://127.0.0.1:%d", port)
	deadline := time.Now().Add(30 * time.Second)
	ready := false
	for time.Now().Before(deadline) {
		resp, err := http.Get(baseURL + "/healthz")
		if err == nil {
			resp.Body.Close()
			if resp.StatusCode == http.StatusOK {
				ready = true
				break
			}
		}
		time.Sleep(150 * time.Millisecond)
	}
	if !ready {
		_ = cmd.Process.Kill()
		_, _ = cmd.Process.Wait()
		logFile.Close()
		raw, _ := os.ReadFile(logFile.Name())
		t.Fatalf("%s health timeout: %s", asgiApp, raw)
	}
	return baseURL, func() {
		if cmd.Process != nil {
			_ = cmd.Process.Kill()
			_, _ = cmd.Process.Wait()
		}
		logFile.Close()
	}
}

func requireR19DualProcess(t *testing.T) {
	t.Helper()
	if os.Getenv("COGNARA_REQUIRE_FG_DE_TESTS") != "1" {
		t.Skip("R19 dual-process integration gated; set COGNARA_REQUIRE_FG_DE_TESTS=1")
	}
	if _, err := exec.LookPath("python3"); err != nil {
		t.Skip("python3 required for R19 dual-process integration")
	}
}

func setupR19IntegratedDE(t *testing.T, extraEnv []string, postInitPython string) *r19DualProcessEnv {
	t.Helper()
	requireR19DualProcess(t)
	st, err := app.Open(filepath.Join(t.TempDir(), "state.json"))
	if err != nil {
		t.Fatal(err)
	}
	token := "r19-dual-process-token"
	key := []byte("r19-dual-process-signing-key")
	client := &cognitive.Client{ServiceToken: token, SigningKey: key}
	a4 := newA4Fixture(t, key, token)
	srv := &api.Server{
		AllowDemoIdentities: true,
		Store:               st,
		Client:              client,
		ServiceToken:        token,
		SigningKey:          key,
		ABCBaseURL:          a4.URL,
	}
	fgServer := httptest.NewServer(srv.Handler())
	dataDir := t.TempDir()
	fgEnv := append([]string{
		"COGNARA_SERVICE_TOKEN=" + token,
		"DE_FG_URL=" + strings.TrimRight(fgServer.URL, "/"),
		"DE_FG_DOWNSTREAM=integrated",
		"DE_A4_MODE=abc",
		"DE_A4_URL=" + a4.URL,
	}, extraEnv...)
	deURL, stopDE := startOntoexecAppWithEnv(t, "app.fg_api:app", dataDir, fgEnv, postInitPython)
	client.BaseURL = deURL
	t.Cleanup(func() {
		stopDE()
		fgServer.Close()
		a4.Close()
	})
	f := &fixture{t, st, fgServer, client, srv}
	forceValidationOnlyModel(t, f)
	return &r19DualProcessEnv{
		fixture: f,
		dataDir: dataDir,
		fgURL:   fgServer.URL,
		deURL:   deURL,
		token:   token,
	}
}

func r19GrantApplication(t *testing.T, f *fixture, resourceType, resourceID, action string) {
	t.Helper()
	if err := f.store.Update(func(st *app.State) error {
		st.Grants = append(st.Grants, app.Grant{
			ID:           app.ID("grant"),
			TenantID:     "42",
			SubjectType:  "APPLICATION",
			SubjectID:    "channel-replenishment",
			ResourceType: resourceType,
			ResourceID:   resourceID,
			Action:       action,
			Scope:        "east",
			Active:       true,
		})
		return nil
	}); err != nil {
		t.Fatalf("seed grant %s/%s/%s: %v", resourceType, resourceID, action, err)
	}
}

func r19GrantRushInsertChain(t *testing.T, f *fixture) {
	t.Helper()
	r19GrantApplication(t, f, "SERVICE", "svc.scenario.rush-insert", "service.invoke")
	r19GrantApplication(t, f, "SERVICE", "svc.scenario.rush-insert", "evidence.read")
	for _, assetID := range []string{
		"asset:supplychain.customer_order",
		"asset:supplychain.inventory",
		"asset:supplychain.production_order",
	} {
		r19GrantApplication(t, f, "ASSET", assetID, "execution.invoke")
	}
}

func r19Principal(demoUser, turnID, purpose string) governance.Principal {
	p, err := governance.DemoIdentity(demoUser)
	if err != nil {
		panic("unknown demo user: " + demoUser + ": " + err.Error())
	}
	p.ApplicationID = "channel-replenishment"
	p.ReleaseID = "release-seed-1"
	p.TurnID = turnID
	p.Purpose = purpose
	return p
}

func r19ParseRemoteError(t *testing.T, err error) (int, string, map[string]any) {
	t.Helper()
	if err == nil {
		t.Fatal("expected cognitive.RemoteError, got nil")
	}
	var re *cognitive.RemoteError
	if !errors.As(err, &re) {
		t.Fatalf("expected *cognitive.RemoteError, got %T: %v", err, err)
	}
	var body map[string]any
	if err := json.Unmarshal([]byte(re.Body), &body); err != nil {
		t.Fatalf("remote error status=%d body is not valid JSON: %q", re.Status, re.Body)
	}
	errObj, _ := body["error"].(map[string]any)
	code, _ := errObj["code"].(string)
	return re.Status, code, body
}

const r19ReleaseRushInsertScript = `
from app import bootstrap, store
bootstrap.ensure()
store.save_release(
    "svc.scenario.rush-insert",
    "1.0.0",
    "INTERNAL_APPLICATION",
    {"allow_roles": ["planner", "manager"]},
    "2026-12-01T00:00:00Z",
)
`

func TestR19DualProcessIntegratedMultiOrderSQLIsolation(t *testing.T) {
	env := setupR19IntegratedDE(t, nil, r19ReleaseRushInsertScript)
	r19GrantRushInsertChain(t, env.fixture)

	invokeOrder := func(orderID, key string) map[string]any {
		p := r19Principal("demo-user", "r19-turn-"+orderID, "application_turn")
		body := map[string]any{
			"service_ref": map[string]string{"service_id": "svc.scenario.rush-insert", "version": "1.0.0"},
			"channel":     "INTERNAL_APPLICATION",
			"arguments":   map[string]any{"order_id": orderID},
			"correlation_context": map[string]string{
				"turn_id":                p.TurnID,
				"application_release_id": p.ReleaseID,
				"assistant_message_id":   "msg-" + orderID,
				"tool_call_id":           "tool-" + orderID,
			},
		}
		raw, err := env.client.Do(context.Background(), p, http.MethodPost, "/internal/v1/service-executions", body, key)
		if err != nil {
			t.Fatalf("order %s invoke failed: %v", orderID, err)
		}
		var out map[string]any
		if err := json.Unmarshal(raw, &out); err != nil {
			t.Fatalf("order %s invalid json: %v", orderID, err)
		}
		return out
	}

	beforeUsage := len(env.store.Read().Usage)

	so1003 := invokeOrder("SO1003", "r19-sql-so1003")
	if so1003["status"] != "SUCCESS" {
		t.Fatalf("SO1003 status=%v body=%v", so1003["status"], so1003)
	}
	res3 := so1003["result"].(map[string]any)
	if res3["gap"] != float64(0) || res3["can_commit"] != true {
		t.Fatalf("SO1003 expected gap=0 can_commit=true, got %v", res3)
	}
	if earliest, _ := res3["earliest"].(string); !strings.HasPrefix(earliest, "2026-04-08") {
		t.Fatalf("SO1003 expected earliest 2026-04-08*, got %q", earliest)
	}
	execID3, _ := so1003["service_execution_id"].(string)
	if execID3 == "" {
		t.Fatalf("SO1003 missing service_execution_id: %v", so1003)
	}

	so1002 := invokeOrder("SO1002", "r19-sql-so1002")
	if so1002["status"] != "SUCCESS" {
		t.Fatalf("SO1002 status=%v body=%v", so1002["status"], so1002)
	}
	res2 := so1002["result"].(map[string]any)
	if res2["gap"] != float64(180) || res2["can_commit"] != false {
		t.Fatalf("SO1002 expected gap=180 can_commit=false (no SO1003 contamination), got %v", res2)
	}
	execID2, _ := so1002["service_execution_id"].(string)
	if execID2 == "" || execID2 == execID3 {
		t.Fatalf("expected distinct execution IDs: so1003=%q so1002=%q", execID3, execID2)
	}

	steps3, _ := so1003["step_executions"].([]any)
	steps2, _ := so1002["step_executions"].([]any)
	if len(steps3) != 5 || len(steps2) != 5 {
		t.Fatalf("expected 5 step_executions each, got so1003=%d so1002=%d", len(steps3), len(steps2))
	}
	stepExec3, _ := steps3[0].(map[string]any)["execution_id"].(string)
	stepExec2, _ := steps2[0].(map[string]any)["execution_id"].(string)

	for _, pair := range []struct {
		orderID string
		execID  string
	}{
		{"SO1003", stepExec3},
		{"SO1002", stepExec2},
	} {
		evP := r19Principal("demo-user", "r19-ev-"+pair.orderID, "evidence_read")
		evRaw, err := env.client.Do(context.Background(), evP, http.MethodGet, "/internal/v1/executions/"+pair.execID+"/evidence", nil, "")
		if err != nil {
			t.Fatalf("%s evidence read failed: %v", pair.orderID, err)
		}
		if !bytes.Contains(evRaw, []byte(pair.execID)) {
			t.Fatalf("%s evidence missing execution_id %q: %s", pair.orderID, pair.execID, evRaw)
		}
	}

	afterUsage := len(env.store.Read().Usage)
	if afterUsage < beforeUsage+2 {
		t.Fatalf("expected >=2 delivered usage events over real TCP callback, before=%d after=%d", beforeUsage, afterUsage)
	}
}

func TestR19DualProcessIdempotencyConflictAndCallerIsolation(t *testing.T) {
	env := setupR19IntegratedDE(t, nil, r19ReleaseRushInsertScript)
	r19GrantRushInsertChain(t, env.fixture)

	makeBody := func(p governance.Principal, orderID string) map[string]any {
		return map[string]any{
			"service_ref": map[string]string{"service_id": "svc.scenario.rush-insert", "version": "1.0.0"},
			"channel":     "INTERNAL_APPLICATION",
			"arguments":   map[string]any{"order_id": orderID},
			"correlation_context": map[string]string{
				"turn_id":                p.TurnID,
				"application_release_id": p.ReleaseID,
				"assistant_message_id":   "msg-idem",
				"tool_call_id":           "tool-idem",
			},
		}
	}

	userA := r19Principal("demo-user", "r19-idem-turn-a", "application_turn")
	sharedKey := "r19-shared-idem-key"
	rawA, err := env.client.Do(context.Background(), userA, http.MethodPost, "/internal/v1/service-executions", makeBody(userA, "SO1003"), sharedKey)
	if err != nil {
		t.Fatalf("userA SO1003 failed: %v", err)
	}
	var outA map[string]any
	_ = json.Unmarshal(rawA, &outA)
	execA, _ := outA["service_execution_id"].(string)
	if execA == "" {
		t.Fatalf("missing execution id: %s", rawA)
	}

	// Same caller + same Idempotency-Key + different order payload -> 409 IDEMPOTENCY_CONFLICT.
	_, err = env.client.Do(context.Background(), userA, http.MethodPost, "/internal/v1/service-executions", makeBody(userA, "SO1002"), sharedKey)
	status, code, _ := r19ParseRemoteError(t, err)
	if status != http.StatusConflict || code != "IDEMPOTENCY_CONFLICT" {
		t.Fatalf("expected 409 IDEMPOTENCY_CONFLICT, got status=%d code=%s", status, code)
	}

	// Distinct caller + same Idempotency-Key -> must isolate and execute fresh for caller B.
	userB := r19Principal("demo-engineer", "r19-idem-turn-b", "application_turn")
	rawB, err := env.client.Do(context.Background(), userB, http.MethodPost, "/internal/v1/service-executions", makeBody(userB, "SO1002"), sharedKey)
	if err != nil {
		t.Fatalf("caller B with same idempotency key should be isolated, got err: %v", err)
	}
	var outB map[string]any
	_ = json.Unmarshal(rawB, &outB)
	execB, _ := outB["service_execution_id"].(string)
	resB, ok := outB["result"].(map[string]any)
	if !ok || execB == "" || execB == execA || resB["gap"] != float64(180) {
		t.Fatalf("caller B leaked caller A cache or unexpected result: execA=%q execB=%q outB=%v", execA, execB, outB)
	}
}

func TestR19DualProcessRetiredAndUnregisteredServiceFailClosed(t *testing.T) {
	retireScript := `
from app import fg_support, store
fg_support.ensure_data_plane()
store.set_service_status("replenishment-gap", "v1.1", "RETIRED")
`
	env := setupR19IntegratedDE(t, nil, retireScript)
	before := env.store.Read()

	p := r19Principal("demo-user", "r19-retired-turn", "application_turn")
	retiredBody := map[string]any{
		"service_ref": map[string]string{"service_id": "replenishment-gap", "version": "v1.1"},
		"channel":     "INTERNAL_APPLICATION",
		"arguments":   map[string]any{"order_id": "SO1002", "target_quantity": 350},
		"correlation_context": map[string]string{
			"turn_id":                p.TurnID,
			"application_release_id": p.ReleaseID,
			"assistant_message_id":   "msg-retired",
			"tool_call_id":           "tool-retired",
		},
	}
	_, err := env.client.Do(context.Background(), p, http.MethodPost, "/internal/v1/service-executions", retiredBody, "r19-retired-key")
	status, code, _ := r19ParseRemoteError(t, err)
	if status != http.StatusServiceUnavailable || code != "CAPABILITY_UNAVAILABLE" {
		t.Fatalf("retired service expected 503 CAPABILITY_UNAVAILABLE, got status=%d code=%s", status, code)
	}

	unknownBody := map[string]any{
		"service_ref": map[string]string{"service_id": "replenishment-gap", "version": "v9.9"},
		"channel":     "INTERNAL_APPLICATION",
		"arguments":   map[string]any{"order_id": "SO1002", "target_quantity": 350},
		"correlation_context": map[string]string{
			"turn_id":                p.TurnID,
			"application_release_id": p.ReleaseID,
			"assistant_message_id":   "msg-unknown-ver",
			"tool_call_id":           "tool-unknown-ver",
		},
	}
	_, err = env.client.Do(context.Background(), p, http.MethodPost, "/internal/v1/service-executions", unknownBody, "r19-unknown-ver-key")
	status, code, _ = r19ParseRemoteError(t, err)
	if status != http.StatusNotFound && status != http.StatusConflict && status != http.StatusServiceUnavailable {
		t.Fatalf("unregistered version expected fail-closed 404/409/503, got status=%d code=%s", status, code)
	}

	after := env.store.Read()
	if !reflect.DeepEqual(before.Usage, after.Usage) {
		t.Fatalf("retired/unregistered service must not create usage events: before=%d after=%d", len(before.Usage), len(after.Usage))
	}
}

func TestR19DualProcessRevokedGrantZeroSideEffectsIntegrated(t *testing.T) {
	env := setupR19IntegratedDE(t, nil, "")
	id := env.session()

	var grantID string
	for _, g := range env.store.Read().Grants {
		if g.Action == "service.invoke" && g.ResourceID == "replenishment-gap" {
			grantID = g.ID
			break
		}
	}
	if grantID == "" {
		t.Fatal("missing seed grant for replenishment-gap")
	}
	env.request("demo-admin", http.MethodDelete, "/api/v1/cognitive/governance/grants/"+grantID, nil, http.StatusOK)

	before := env.store.Read()
	out := env.request("demo-user", http.MethodPost, "/api/v1/agent-chat/"+id, map[string]string{
		"query": "SO1002需求增加到350后，有多少物料缺口？",
	}, http.StatusForbidden)
	if bytes.Contains(out, []byte("276.6")) || bytes.Contains(out, []byte("336.6")) {
		t.Fatalf("revoked grant response must not fabricate gap values: %s", out)
	}
	after := env.store.Read()
	if len(after.Sessions[id].Messages) != 0 {
		t.Fatalf("revoked grant must not persist messages: got %d", len(after.Sessions[id].Messages))
	}
	if !reflect.DeepEqual(before.Usage, after.Usage) {
		t.Fatalf("revoked grant must not record usage events")
	}
	if !reflect.DeepEqual(before.Outbox, after.Outbox) {
		t.Fatalf("revoked grant must not enqueue outbox events")
	}
}

func TestR19DualProcessFgApiC2HttpFaultsAndPrincipalForwarding(t *testing.T) {
	var (
		mu            sync.Mutex
		c2Mode        string
		lastC2Request map[string]any
		lastC2ReqID   string
	)
	setMode := func(m string) {
		mu.Lock()
		defer mu.Unlock()
		c2Mode = m
	}

	c2Server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path != "/c2/v1/semantic-query" {
			http.NotFound(w, r)
			return
		}
		var reqBody map[string]any
		_ = json.NewDecoder(r.Body).Decode(&reqBody)
		mu.Lock()
		mode := c2Mode
		if principal, ok := reqBody["principal_context"].(map[string]any); ok && len(principal) > 0 {
			lastC2Request = reqBody
		}
		lastC2ReqID = r.Header.Get("X-Request-ID")
		mu.Unlock()

		switch mode {
		case "ok_so1003":
			w.Header().Set("Content-Type", "application/json")
			queryIR, _ := reqBody["query_ir"].(map[string]any)
			entity, _ := queryIR["entity_type"].(string)
			row := map[string]any{}
			switch entity {
			case "CustomerOrder":
				row = map[string]any{
					"orderId": "SO1003", "itemId": "FG_B200", "quantity": 120,
					"requestedDate": "2026-04-12", "orderPriority": "HIGH",
				}
			case "Inventory":
				row = map[string]any{
					"itemId": "FG_B200", "plantId": "PLANT1",
					"onHand": 200, "inTransit": 0, "reserved": 0,
				}
			case "ProductionOrder":
				row = map[string]any{"orderId": "SO1003", "forecastEnd": "2026-04-10"}
			default:
				http.Error(w, "unsupported entity", http.StatusBadRequest)
				return
			}
			_ = json.NewEncoder(w).Encode(map[string]any{
				"rows":      []map[string]any{row},
				"row_count": 1,
				"columns": []map[string]any{
					{"name": "orderId", "data_type": "STRING"},
					{"name": "itemId", "data_type": "STRING"},
					{"name": "quantity", "data_type": "INTEGER"},
				},
				"meta": map[string]any{
					"duration_ms": 2,
					"generated":   map[string]any{"sparql_digest": "sha256:r19-fg-c2-so1003"},
				},
			})
		case "http_504":
			w.WriteHeader(http.StatusGatewayTimeout)
			_, _ = io.WriteString(w, `{"error":"private c2 timeout"}`)
		case "http_502":
			w.WriteHeader(http.StatusBadGateway)
			_, _ = io.WriteString(w, `{"error":"private c2 bad gateway"}`)
		case "http_429":
			w.WriteHeader(http.StatusTooManyRequests)
			_, _ = io.WriteString(w, `{"error":"private c2 rate limit"}`)
		case "redirect_302":
			w.Header().Set("Location", "http://127.0.0.1/spoof")
			w.WriteHeader(http.StatusFound)
			_, _ = io.WriteString(w, `{"rows":[{"orderId":"SPOOF"}],"row_count":1,"columns":[],"meta":{"duration_ms":1}}`)
		case "malformed_json":
			w.WriteHeader(http.StatusOK)
			_, _ = io.WriteString(w, `{not-json`)
		case "empty_rows":
			w.Header().Set("Content-Type", "application/json")
			_, _ = io.WriteString(w, `{"rows":[],"row_count":0,"columns":[],"meta":{"duration_ms":1}}`)
		default:
			w.WriteHeader(http.StatusInternalServerError)
		}
	}))
	defer c2Server.Close()

	env := setupR19IntegratedDE(t, []string{
		"DE_C2_MODE=http",
		"DE_C2_URL=" + c2Server.URL,
	}, r19ReleaseRushInsertScript)
	r19GrantRushInsertChain(t, env.fixture)

	callRushInsert := func(key string) (json.RawMessage, error) {
		p := r19Principal("demo-user", "r19-fgc2-"+key, "application_turn")
		body := map[string]any{
			"service_ref": map[string]string{"service_id": "svc.scenario.rush-insert", "version": "1.0.0"},
			"channel":     "INTERNAL_APPLICATION",
			"arguments":   map[string]any{"order_id": "SO1003"},
			"correlation_context": map[string]string{
				"turn_id":                p.TurnID,
				"application_release_id": p.ReleaseID,
				"assistant_message_id":   "msg-" + key,
				"tool_call_id":           "tool-" + key,
			},
		}
		return env.client.Do(context.Background(), p, http.MethodPost, "/internal/v1/service-executions", body, key)
	}

	t.Run("success_forwards_principal_and_request_id_through_fg_api_to_c2", func(t *testing.T) {
		setMode("ok_so1003")
		raw, err := callRushInsert("ok-so1003")
		if err != nil {
			var re *cognitive.RemoteError
			if errors.As(err, &re) {
				t.Fatalf("expected full 5-step service via HTTP C2 to succeed, got %d: %s", re.Status, re.Body)
			}
			t.Fatalf("expected full 5-step service via HTTP C2 to succeed, got err: %v", err)
		}
		var out map[string]any
		_ = json.Unmarshal(raw, &out)
		if out["status"] != "SUCCESS" {
			t.Fatalf("unexpected service status: %v", out)
		}
		res := out["result"].(map[string]any)
		if res["gap"] != float64(0) || res["can_commit"] != true {
			t.Fatalf("unexpected service result: %v", res)
		}
		mu.Lock()
		c2Req := lastC2Request
		c2RID := lastC2ReqID
		mu.Unlock()
		if c2RID == "" {
			t.Fatal("expected non-empty X-Request-ID forwarded to HTTP C2")
		}
		pc, _ := c2Req["principal_context"].(map[string]any)
		if pc["user_id"] == nil || pc["application_id"] != "channel-replenishment" {
			t.Fatalf("expected principal_context forwarded by d2.dispatch to HTTP C2, got %v", pc)
		}
	})

	for _, tc := range []struct {
		mode       string
		wantStatus int
		wantCode   string
	}{
		{"http_504", http.StatusGatewayTimeout, "EXECUTION_TIMEOUT"},
		{"http_502", http.StatusBadGateway, "EXECUTION_ERROR"},
		{"http_429", http.StatusBadGateway, "EXECUTION_ERROR"},
		{"redirect_302", http.StatusBadGateway, "EXECUTION_ERROR"},
		{"malformed_json", http.StatusBadGateway, "EXECUTION_ERROR"},
	} {
		t.Run("c2_fault_"+tc.mode, func(t *testing.T) {
			setMode(tc.mode)
			raw, err := callRushInsert("fault-" + tc.mode)
			if err != nil {
				status, code, body := r19ParseRemoteError(t, err)
				if status != tc.wantStatus || code != tc.wantCode {
					t.Fatalf("mode %s expected %d %s, got %d %s (body=%v)", tc.mode, tc.wantStatus, tc.wantCode, status, code, body)
				}
				encoded, _ := json.Marshal(body)
				if bytes.Contains(encoded, []byte("private c2")) || bytes.Contains(encoded, []byte("SPOOF")) || bytes.Contains(encoded, []byte("Traceback")) {
					t.Fatalf("mode %s leaked upstream details: %s", tc.mode, encoded)
				}
				return
			}
			// E fail-fast returns status=FAILED envelope when a step fails; assert no fabricated numbers or leak.
			var out map[string]any
			_ = json.Unmarshal(raw, &out)
			if out["status"] != "FAILED" {
				t.Fatalf("mode %s expected error or status=FAILED, got %s", tc.mode, raw)
			}
			if bytes.Contains(raw, []byte("private c2")) || bytes.Contains(raw, []byte("SPOOF")) || bytes.Contains(raw, []byte("Traceback")) {
				t.Fatalf("mode %s leaked upstream details: %s", tc.mode, raw)
			}
		})
	}

	t.Run("c2_empty_rows_returns_EMPTY_without_fabrication", func(t *testing.T) {
		setMode("empty_rows")
		raw, err := callRushInsert("empty-rows")
		if err != nil {
			t.Fatalf("empty_rows expected status=EMPTY without fabrication, got err: %v", err)
		}
		var out map[string]any
		_ = json.Unmarshal(raw, &out)
		if out["status"] != "EMPTY" || out["result"] != nil {
			t.Fatalf("empty_rows expected status=EMPTY result=null, got %s", raw)
		}
	})
}

func TestR19DualProcessNativeG1HttpObligationsAndFailClosed(t *testing.T) {
	requireR19DualProcess(t)
	var (
		mu            sync.Mutex
		g1Decision    map[string]any
		c2Calls       int32
		lastC2Request map[string]any
		lastG1ReqID   string
		lastC2ReqID   string
	)
	setG1 := func(d map[string]any) {
		mu.Lock()
		defer mu.Unlock()
		g1Decision = d
	}

	g1Server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path != "/g/v1/decide" {
			http.NotFound(w, r)
			return
		}
		mu.Lock()
		lastG1ReqID = r.Header.Get("X-Request-ID")
		resp := g1Decision
		mu.Unlock()
		w.Header().Set("Content-Type", "application/json")
		_ = json.NewEncoder(w).Encode(resp)
	}))
	defer g1Server.Close()

	c2Server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path != "/c2/v1/semantic-query" {
			http.NotFound(w, r)
			return
		}
		atomic.AddInt32(&c2Calls, 1)
		var body map[string]any
		_ = json.NewDecoder(r.Body).Decode(&body)
		mu.Lock()
		lastC2Request = body
		lastC2ReqID = r.Header.Get("X-Request-ID")
		mu.Unlock()
		w.Header().Set("Content-Type", "application/json")
		_ = json.NewEncoder(w).Encode(map[string]any{
			"rows":      []map[string]any{{"orderId": "SO1002", "itemId": "FG_A100", "quantity": 200}},
			"row_count": 1,
			"columns": []map[string]any{
				{"name": "orderId", "data_type": "STRING"},
				{"name": "itemId", "data_type": "STRING"},
				{"name": "quantity", "data_type": "INTEGER"},
			},
			"meta": map[string]any{
				"duration_ms": 3,
				"generated":   map[string]any{"sparql_digest": "sha256:r19-native-c2-ok"},
			},
		})
	}))
	defer c2Server.Close()

	dataDir := t.TempDir()
	apiURL, stopAPI := startOntoexecAppWithEnv(t, "app.api:app", dataDir, []string{
		"DE_FG_DOWNSTREAM=integrated",
		"DE_G1_MODE=http",
		"DE_G1_URL=" + g1Server.URL,
		"DE_C2_MODE=http",
		"DE_C2_URL=" + c2Server.URL,
	}, "")
	defer stopAPI()

	postTask := func(tb *testing.T, taskID, orderFilter string) (int, map[string]any) {
		tb.Helper()
		filters := []map[string]any{}
		if orderFilter != "" {
			filters = append(filters, map[string]any{
				"property": "orderId",
				"operator": "eq",
				"value":    orderFilter,
			})
		}
		envBody := map[string]any{
			"task_id":         taskID,
			"capability_type": "RELATIONAL_SEMANTIC_QUERY",
			"target":          map[string]any{"asset_id": "asset:supplychain.customer_order"},
			"payload": map[string]any{
				"entity_type": "CustomerOrder",
				"filters":     filters,
			},
			"correlation_context": map[string]any{"request_id": "req-" + taskID},
			"principal_context": map[string]any{
				"user_id":        "u_planner",
				"roles":          []string{"planner"},
				"application_id": "channel-replenishment",
			},
		}
		raw, _ := json.Marshal(envBody)
		resp, err := http.Post(apiURL+"/d/v1/tasks", "application/json", bytes.NewReader(raw))
		if err != nil {
			tb.Fatal(err)
		}
		defer resp.Body.Close()
		var out map[string]any
		if err := json.NewDecoder(resp.Body).Decode(&out); err != nil {
			tb.Fatalf("status=%d non-json response: %v", resp.StatusCode, err)
		}
		return resp.StatusCode, out
	}

	t.Run("row_filter_allow_merges_and_forwards_principal_to_c2", func(t *testing.T) {
		atomic.StoreInt32(&c2Calls, 0)
		setG1(map[string]any{
			"decision":  "ALLOW",
			"reason":    "scoped to SO1002/SO1003",
			"policy_id": "pol-r19-row-filter",
			"obligations": []map[string]any{
				{"type": "ROW_FILTER", "scope": map[string]any{"orderId": []string{"SO1002", "SO1003"}}},
			},
		})
		status, out := postTask(t, "task-r19-allow", "")
		if status != http.StatusOK || out["status"] != "SUCCESS" {
			t.Fatalf("expected 200 SUCCESS, got %d %v", status, out)
		}
		if atomic.LoadInt32(&c2Calls) != 1 {
			t.Fatalf("expected 1 C2 call, got %d", c2Calls)
		}
		mu.Lock()
		reqBody := lastC2Request
		g1RID := lastG1ReqID
		c2RID := lastC2ReqID
		mu.Unlock()
		if g1RID != "req-task-r19-allow" || c2RID != "req-task-r19-allow" {
			t.Fatalf("expected X-Request-ID propagated to G1 (%q) and C2 (%q)", g1RID, c2RID)
		}
		queryIR, _ := reqBody["query_ir"].(map[string]any)
		filters, _ := queryIR["filters"].([]any)
		if len(filters) != 1 {
			t.Fatalf("expected ROW_FILTER merged into C2 query_ir.filters, got %v", queryIR)
		}
		pc, _ := reqBody["principal_context"].(map[string]any)
		if pc["user_id"] != "u_planner" {
			t.Fatalf("expected principal_context.user_id=u_planner forwarded to C2, got %v", pc)
		}
	})

	t.Run("row_filter_empty_intersection_fails_closed_without_c2", func(t *testing.T) {
		atomic.StoreInt32(&c2Calls, 0)
		setG1(map[string]any{
			"decision":  "ALLOW",
			"reason":    "only SO1003 permitted",
			"policy_id": "pol-r19-narrow",
			"obligations": []map[string]any{
				{"type": "ROW_FILTER", "scope": map[string]any{"orderId": []string{"SO1003"}}},
			},
		})
		status, out := postTask(t, "task-r19-empty-intersect", "SO1002")
		errObj, _ := out["error"].(map[string]any)
		if status != http.StatusForbidden || errObj["code"] != "AUTHORIZATION_DENIED" {
			t.Fatalf("expected 403 AUTHORIZATION_DENIED, got %d %v", status, out)
		}
		if atomic.LoadInt32(&c2Calls) != 0 {
			t.Fatalf("C2 must not be invoked when ROW_FILTER intersection is empty; calls=%d", c2Calls)
		}
	})

	for _, unsupported := range []string{"ROW_LIMIT", "TIME_WINDOW", "COLUMN_MASK"} {
		t.Run("unsupported_obligation_"+unsupported+"_fails_closed", func(t *testing.T) {
			atomic.StoreInt32(&c2Calls, 0)
			setG1(map[string]any{
				"decision":  "ALLOW",
				"reason":    "unsupported obligation must fail closed",
				"policy_id": "pol-r19-" + unsupported,
				"obligations": []map[string]any{
					{"type": unsupported, "scope": map[string]any{"limit": 10}},
				},
			})
			status, out := postTask(t, "task-r19-ob-"+unsupported, "SO1002")
			errObj, _ := out["error"].(map[string]any)
			if status != http.StatusForbidden || errObj["code"] != "AUTHORIZATION_DENIED" {
				t.Fatalf("%s expected 403 AUTHORIZATION_DENIED, got %d %v", unsupported, status, out)
			}
			if atomic.LoadInt32(&c2Calls) != 0 {
				t.Fatalf("C2 must not be invoked for unsupported obligation %s; calls=%d", unsupported, c2Calls)
			}
		})
	}

	t.Run("g1_explicit_deny_fails_closed", func(t *testing.T) {
		atomic.StoreInt32(&c2Calls, 0)
		setG1(map[string]any{
			"decision":  "DENY",
			"reason":    "explicit policy deny",
			"policy_id": "pol-r19-deny",
		})
		status, out := postTask(t, "task-r19-deny", "SO1002")
		errObj, _ := out["error"].(map[string]any)
		if status != http.StatusForbidden || errObj["code"] != "AUTHORIZATION_DENIED" {
			t.Fatalf("expected 403 AUTHORIZATION_DENIED, got %d %v", status, out)
		}
		if atomic.LoadInt32(&c2Calls) != 0 {
			t.Fatalf("C2 must not be invoked after G1 DENY; calls=%d", c2Calls)
		}
	})
}

func TestR19DualProcessNativeG1AndC2HttpFaultsMatrix(t *testing.T) {
	requireR19DualProcess(t)
	var (
		mu      sync.Mutex
		g1Mode  = "allow"
		c2Mode  = "empty_rows"
		c2Calls int32
	)
	setModes := func(g1, c2 string) {
		mu.Lock()
		defer mu.Unlock()
		g1Mode = g1
		c2Mode = c2
	}

	g1Server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		mu.Lock()
		mode := g1Mode
		mu.Unlock()
		switch mode {
		case "allow":
			w.Header().Set("Content-Type", "application/json")
			_, _ = io.WriteString(w, `{"decision":"ALLOW","reason":"ok","policy_id":"pol-ok","obligations":[]}`)
		case "http_502":
			w.WriteHeader(http.StatusBadGateway)
			_, _ = io.WriteString(w, `{"error":"private g1 502"}`)
		case "http_503":
			w.WriteHeader(http.StatusServiceUnavailable)
			_, _ = io.WriteString(w, `{"error":"private g1 503"}`)
		case "redirect_302":
			w.Header().Set("Location", "http://127.0.0.1/redirected")
			w.WriteHeader(http.StatusFound)
			_, _ = io.WriteString(w, `{"decision":"ALLOW","reason":"spoofed","obligations":[]}`)
		case "malformed_json":
			w.WriteHeader(http.StatusOK)
			_, _ = io.WriteString(w, `{not-valid-json`)
		case "invalid_schema":
			w.Header().Set("Content-Type", "application/json")
			w.WriteHeader(http.StatusOK)
			_, _ = io.WriteString(w, `{"decision":"ALLOW","obligations":[]}`)
		default:
			w.WriteHeader(http.StatusInternalServerError)
		}
	}))
	defer g1Server.Close()

	c2Server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		atomic.AddInt32(&c2Calls, 1)
		mu.Lock()
		mode := c2Mode
		mu.Unlock()
		switch mode {
		case "http_504":
			w.WriteHeader(http.StatusGatewayTimeout)
			_, _ = io.WriteString(w, `{"error":"private c2 gateway timeout"}`)
		case "http_502":
			w.WriteHeader(http.StatusBadGateway)
			_, _ = io.WriteString(w, `{"error":"private c2 bad gateway"}`)
		case "http_429":
			w.WriteHeader(http.StatusTooManyRequests)
			_, _ = io.WriteString(w, `{"error":"private c2 rate limit"}`)
		case "redirect_302":
			w.Header().Set("Location", "http://127.0.0.1/spoof")
			w.WriteHeader(http.StatusFound)
			_, _ = io.WriteString(w, `{"rows":[{"orderId":"SPOOF"}],"row_count":1,"columns":[],"meta":{"duration_ms":1}}`)
		case "malformed_json":
			w.WriteHeader(http.StatusOK)
			_, _ = io.WriteString(w, `not-json-from-c2`)
		case "invalid_rows_schema":
			w.Header().Set("Content-Type", "application/json")
			w.WriteHeader(http.StatusOK)
			_, _ = io.WriteString(w, `{"rows":"not-a-list","row_count":1,"columns":[],"meta":{"duration_ms":1}}`)
		case "empty_rows":
			w.Header().Set("Content-Type", "application/json")
			w.WriteHeader(http.StatusOK)
			_, _ = io.WriteString(w, `{"rows":[],"row_count":0,"columns":[{"name":"orderId","data_type":"STRING"}],"meta":{"duration_ms":2}}`)
		default:
			w.WriteHeader(http.StatusInternalServerError)
		}
	}))
	defer c2Server.Close()

	dataDir := t.TempDir()
	apiURL, stopAPI := startOntoexecAppWithEnv(t, "app.api:app", dataDir, []string{
		"DE_FG_DOWNSTREAM=integrated",
		"DE_G1_MODE=http",
		"DE_G1_URL=" + g1Server.URL,
		"DE_C2_MODE=http",
		"DE_C2_URL=" + c2Server.URL,
	}, "")
	defer stopAPI()

	postTask := func(tb *testing.T, taskID string) (int, map[string]any, []byte) {
		tb.Helper()
		envBody := map[string]any{
			"task_id":         taskID,
			"capability_type": "RELATIONAL_SEMANTIC_QUERY",
			"target":          map[string]any{"asset_id": "asset:supplychain.customer_order"},
			"payload": map[string]any{
				"entity_type": "CustomerOrder",
				"filters":     []map[string]any{{"property": "orderId", "operator": "eq", "value": "SO1002"}},
			},
			"correlation_context": map[string]any{"request_id": "req-" + taskID},
			"principal_context":   map[string]any{"user_id": "u_planner", "roles": []string{"planner"}},
		}
		raw, _ := json.Marshal(envBody)
		resp, err := http.Post(apiURL+"/d/v1/tasks", "application/json", bytes.NewReader(raw))
		if err != nil {
			tb.Fatal(err)
		}
		defer resp.Body.Close()
		bodyBytes, _ := io.ReadAll(resp.Body)
		var out map[string]any
		if err := json.Unmarshal(bodyBytes, &out); err != nil {
			tb.Fatalf("status=%d non-json response: %q", resp.StatusCode, bodyBytes)
		}
		return resp.StatusCode, out, bodyBytes
	}

	for _, mode := range []string{"http_502", "http_503", "redirect_302", "malformed_json", "invalid_schema"} {
		t.Run("g1_fault_"+mode, func(t *testing.T) {
			atomic.StoreInt32(&c2Calls, 0)
			setModes(mode, "empty_rows")
			status, out, bodyBytes := postTask(t, "task-g1fault-"+mode)
			errObj, _ := out["error"].(map[string]any)
			if status != http.StatusForbidden || errObj["code"] != "AUTHORIZATION_DENIED" {
				t.Fatalf("g1 mode %s expected 403 AUTHORIZATION_DENIED, got %d %v", mode, status, out)
			}
			if bytes.Contains(bodyBytes, []byte("private g1")) || bytes.Contains(bodyBytes, []byte("Traceback")) {
				t.Fatalf("g1 mode %s leaked upstream details: %s", mode, bodyBytes)
			}
			if atomic.LoadInt32(&c2Calls) != 0 {
				t.Fatalf("g1 mode %s invoked C2 despite fault", mode)
			}
		})
	}

	for _, tc := range []struct {
		mode       string
		wantStatus int
		wantCode   string
	}{
		{"http_504", http.StatusGatewayTimeout, "EXECUTION_TIMEOUT"},
		{"http_502", http.StatusBadGateway, "EXECUTION_ERROR"},
		{"http_429", http.StatusBadGateway, "EXECUTION_ERROR"},
		{"redirect_302", http.StatusBadGateway, "EXECUTION_ERROR"},
		{"malformed_json", http.StatusBadGateway, "EXECUTION_ERROR"},
		{"invalid_rows_schema", http.StatusBadGateway, "EXECUTION_ERROR"},
	} {
		t.Run("c2_fault_"+tc.mode, func(t *testing.T) {
			setModes("allow", tc.mode)
			status, out, bodyBytes := postTask(t, "task-c2fault-"+tc.mode)
			errObj, _ := out["error"].(map[string]any)
			if status != tc.wantStatus || errObj["code"] != tc.wantCode {
				t.Fatalf("c2 mode %s expected %d %s, got %d %v", tc.mode, tc.wantStatus, tc.wantCode, status, out)
			}
			if bytes.Contains(bodyBytes, []byte("private c2")) || bytes.Contains(bodyBytes, []byte("SPOOF")) || bytes.Contains(bodyBytes, []byte("Traceback")) {
				t.Fatalf("c2 mode %s leaked upstream details: %s", tc.mode, bodyBytes)
			}
		})
	}

	t.Run("c2_empty_rows_returns_EMPTY_without_fabrication", func(t *testing.T) {
		setModes("allow", "empty_rows")
		status, out, bodyBytes := postTask(t, "task-c2-empty")
		if status != http.StatusOK || out["status"] != "EMPTY" {
			t.Fatalf("expected 200 EMPTY, got %d %s", status, bodyBytes)
		}
		data, _ := out["data"].(map[string]any)
		if data["row_count"] != float64(0) {
			t.Fatalf("expected row_count=0, got %v", data)
		}
	})
}

func TestR19DualProcessChatUpstreamFaultProxyNoFabrication(t *testing.T) {
	env := setupR19IntegratedDE(t, nil, "")
	realDEURL := env.deURL

	var (
		mu        sync.Mutex
		proxyMode string
	)
	setProxyMode := func(m string) {
		mu.Lock()
		defer mu.Unlock()
		proxyMode = m
	}

	proxy := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		mu.Lock()
		mode := proxyMode
		mu.Unlock()
		if r.Method == http.MethodPost && r.URL.Path == "/internal/v1/service-executions" && mode != "pass" {
			w.Header().Set("Content-Type", "application/json")
			switch mode {
			case "http_429":
				w.WriteHeader(http.StatusTooManyRequests)
				_, _ = io.WriteString(w, `{"error":{"code":"RESOURCE_LIMIT_EXCEEDED","message":"upstream rate limited","retryable":true},"request_id":"req-429"}`)
			case "http_502":
				w.WriteHeader(http.StatusBadGateway)
				_, _ = io.WriteString(w, `{"error":{"code":"EXECUTION_ERROR","message":"upstream bad gateway","retryable":true},"request_id":"req-502"}`)
			case "http_503":
				w.WriteHeader(http.StatusServiceUnavailable)
				_, _ = io.WriteString(w, `{"error":{"code":"CAPABILITY_UNAVAILABLE","message":"service retired","retryable":false},"request_id":"req-503"}`)
			case "http_504":
				w.WriteHeader(http.StatusGatewayTimeout)
				_, _ = io.WriteString(w, `{"error":{"code":"EXECUTION_TIMEOUT","message":"upstream timeout","retryable":true},"request_id":"req-504"}`)
			default:
				w.WriteHeader(http.StatusInternalServerError)
			}
			return
		}
		req, err := http.NewRequestWithContext(r.Context(), r.Method, realDEURL+r.URL.RequestURI(), r.Body)
		if err != nil {
			http.Error(w, err.Error(), http.StatusBadGateway)
			return
		}
		req.Header = r.Header.Clone()
		resp, err := http.DefaultClient.Do(req)
		if err != nil {
			http.Error(w, err.Error(), http.StatusBadGateway)
			return
		}
		defer resp.Body.Close()
		for k, vv := range resp.Header {
			for _, v := range vv {
				w.Header().Add(k, v)
			}
		}
		w.WriteHeader(resp.StatusCode)
		_, _ = io.Copy(w, resp.Body)
	}))
	defer proxy.Close()

	env.client.BaseURL = proxy.URL

	setProxyMode("pass")
	passSession := env.session()
	passOut := env.request("demo-user", http.MethodPost, "/api/v1/agent-chat/"+passSession, map[string]string{
		"query": "SO1002需求增加到350后，有多少物料缺口？",
	}, http.StatusOK)
	if !bytes.Contains(passOut, []byte("276.6")) || !bytes.Contains(passOut, []byte("336.6")) {
		t.Fatalf("pass-through chat turn failed against real integrated D/E: %s", passOut)
	}

	for _, tc := range []struct {
		mode string
	}{
		{"http_429"},
		{"http_502"},
		{"http_503"},
		{"http_504"},
	} {
		t.Run(tc.mode, func(t *testing.T) {
			setProxyMode(tc.mode)
			sid := env.session()
			before := env.store.Read()
			req, _ := http.NewRequest(http.MethodPost, env.fgURL+"/api/v1/agent-chat/"+sid, bytes.NewReader([]byte(`{"query":"SO1002需求增加到350后，有多少物料缺口？"}`)))
			req.Header.Set("Content-Type", "application/json")
			req.Header.Set("X-Demo-User", "demo-user")
			resp, err := http.DefaultClient.Do(req)
			if err != nil {
				t.Fatal(err)
			}
			body, _ := io.ReadAll(resp.Body)
			resp.Body.Close()

			if resp.StatusCode < 400 || resp.StatusCode >= 600 {
				t.Fatalf("mode %s expected 4xx/5xx error response, got %d: %s", tc.mode, resp.StatusCode, body)
			}
			if bytes.Contains(body, []byte("276.6")) || bytes.Contains(body, []byte("336.6")) {
				t.Fatalf("mode %s fabricated gap numbers on fault: %s", tc.mode, body)
			}
			after := env.store.Read()
			if len(after.Sessions[sid].Messages) != 0 {
				t.Fatalf("mode %s must not persist assistant messages on failure: got %d", tc.mode, len(after.Sessions[sid].Messages))
			}
			if !reflect.DeepEqual(before.Usage, after.Usage) {
				t.Fatalf("mode %s must not bill usage on upstream failure", tc.mode)
			}
		})
	}
}
