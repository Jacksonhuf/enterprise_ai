package api_test

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	agentruntime "github.com/Tencent/WeKnora/internal/platform/adapters/runtime"
	api "github.com/Tencent/WeKnora/internal/platform/api"
	app "github.com/Tencent/WeKnora/internal/platform/applications"
	"github.com/Tencent/WeKnora/internal/platform/connectors/cognitive"
	"github.com/Tencent/WeKnora/internal/platform/governance"
	"github.com/Tencent/WeKnora/internal/platform/mockae"
	"io"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"sync"
	"testing"
)

const validationRuleAssetID = "b2b2b2b2b2b2b2b2b2b2b2b2b2b2b2b2"

type fixture struct {
	t      *testing.T
	store  *app.Store
	host   *httptest.Server
	client *cognitive.Client
	server *api.Server
}

func setValidationMetricRoute(t *testing.T, f *fixture, enabled bool) {
	t.Helper()
	if err := f.store.Update(func(st *app.State) error {
		application, ok := st.Apps["channel-replenishment"]
		if !ok {
			return errors.New("channel-replenishment fixture is missing")
		}
		filter := func(tools []string) []string {
			out := make([]string, 0, len(tools)+1)
			hasExecute := false
			for _, tool := range tools {
				if tool == "cognitive_execute" {
					hasExecute = true
					continue
				}
				out = append(out, tool)
			}
			if enabled && !hasExecute {
				out = append([]string{"cognitive_execute"}, out...)
			}
			return out
		}
		release, ok := app.Current(application)
		if !ok {
			return errors.New("channel-replenishment release is missing")
		}
		for index := range application.Releases {
			if application.Releases[index].ID == release.ID {
				application.Releases[index].Config.CapabilityRefs.ToolNames = filter(
					application.Releases[index].Config.CapabilityRefs.ToolNames,
				)
			}
		}
		application.Draft.CapabilityRefs.ToolNames = filter(application.Draft.CapabilityRefs.ToolNames)
		st.Apps[application.ID] = application
		return nil
	}); err != nil {
		t.Fatal(err)
	}
}

func disableValidationMetricRoute(t *testing.T, f *fixture) {
	t.Helper()
	setValidationMetricRoute(t, f, false)
}

func enableValidationMetricRoute(t *testing.T, f *fixture) {
	t.Helper()
	setValidationMetricRoute(t, f, true)
}

// forceValidationOnlyModel keeps unit/integration fixtures on the deterministic
// chat branch. Seeded acceptance apps default to a real published model id.
func forceValidationOnlyModel(t *testing.T, f *fixture) {
	t.Helper()
	if err := app.ForceValidationOnlyPublishedApp(context.Background(), f.store); err != nil {
		t.Fatal(err)
	}
}

func setup(t *testing.T) *fixture {
	t.Helper()
	st, e := app.Open(filepath.Join(t.TempDir(), "state.json"))
	if e != nil {
		t.Fatal(e)
	}
	key := []byte("test-key-not-production")
	c := &cognitive.Client{ServiceToken: "fixture-service", SigningKey: key}
	s := &api.Server{
		AllowDemoIdentities: true,
		Store:               st,
		Client:              c,
		ServiceToken:        "fixture-service",
		SigningKey:          key,
	}
	h := httptest.NewServer(capture(s.Handler()))
	m := httptest.NewServer(capture(mockae.New(h.URL, "fixture-service").Handler()))
	c.BaseURL = m.URL
	a4 := newA4Fixture(t, key, "fixture-service")
	s.ABCBaseURL = a4.URL
	t.Cleanup(h.Close)
	t.Cleanup(m.Close)
	t.Cleanup(a4.Close)
	f := &fixture{t, st, h, c, s}
	forceValidationOnlyModel(t, f)
	disableValidationMetricRoute(t, f)
	return f
}

func newA4Fixture(t *testing.T, key []byte, serviceToken string) *httptest.Server {
	t.Helper()
	return httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.Header.Get("Authorization") != "Bearer "+serviceToken {
			http.Error(w, "service auth required", http.StatusUnauthorized)
			return
		}
		if _, err := governance.Verify(r.Header.Get("X-Delegation-Token"), key); err != nil {
			http.Error(w, "delegation required", http.StatusUnauthorized)
			return
		}
		switch {
		case r.URL.Path == "/api/a4/assets":
			all := []map[string]any{
				{"asset_id": "chip-gap-metric", "kind": "B2_METRIC", "name": "物料原始缺口", "status": "EFFECTIVE", "lifecycle_revision": 1},
				{"asset_id": "inventory-policy", "kind": "B3_METHOD", "name": "渠道库存管理制度", "status": "EFFECTIVE", "lifecycle_revision": 1},
			}
			if domain := strings.TrimSpace(r.URL.Query().Get("domain")); domain != "" && domain != "supply" {
				all = nil
			}
			if query := strings.ToLower(strings.TrimSpace(r.URL.Query().Get("query"))); query != "" {
				filtered := make([]map[string]any, 0, len(all))
				for _, item := range all {
					if strings.Contains(strings.ToLower(item["asset_id"].(string)), query) ||
						strings.Contains(strings.ToLower(item["name"].(string)), query) {
						filtered = append(filtered, item)
					}
				}
				all = filtered
			}
			start := 0
			if after := r.URL.Query().Get("after"); after != "" {
				for index, item := range all {
					if item["asset_id"] == after {
						start = index + 1
						break
					}
				}
			}
			limit, _ := strconv.Atoi(r.URL.Query().Get("limit"))
			if limit < 1 {
				limit = 20
			}
			end := min(len(all), start+limit)
			next := any(nil)
			if end < len(all) {
				next = all[end-1]["asset_id"]
			}
			w.Header().Set("Content-Type", "application/json")
			_ = json.NewEncoder(w).Encode(map[string]any{"items": all[start:end], "next_after": next})
		case r.URL.Path == "/api/a4/context-bundle":
			var request struct {
				References []struct {
					AssetID string `json:"asset_id"`
				} `json:"references"`
				Level string `json:"level"`
			}
			if json.NewDecoder(r.Body).Decode(&request) != nil || len(request.References) != 1 {
				http.Error(w, "invalid bundle request", http.StatusBadRequest)
				return
			}
			assetID := request.References[0].AssetID
			digest := strings.Repeat("b", 64)
			body := fmt.Sprintf(`{
				"contract_revision":"a4.context-bundle.consumer.v1","status":"OK","view":"CONSUMER",
				"level":%q,"observed_at":"2026-12-13T00:00:00Z","depth":1,
				"primary":[{"asset_id":%q,"exact":{"version":"v1","digest":%q,"activation_revision":1}}],
				"contents":[{"reference":{"asset_id":%q,"exact":{"version":"v1","digest":%q,"activation_revision":1}},
					"roles":["PRIMARY"],"label":"fixture asset","untrusted":true,"asset_kind":"B3_METHOD",
					"source":"B3","content":{"name":"fixture asset","definition":"fixture definition"}}],
				"relations":[],"followup":[],"completeness":"COMPLETE","limits":[],"truncated":false,"warnings":[]
			}`, request.Level, assetID, digest, assetID, digest)
			w.Header().Set("Content-Type", "application/json")
			_, _ = w.Write([]byte(body))
		case strings.HasPrefix(r.URL.Path, "/api/a4/assets/") && strings.HasSuffix(r.URL.Path, "/context"):
			assetID := strings.TrimSuffix(strings.TrimPrefix(r.URL.Path, "/api/a4/assets/"), "/context")
			kind := "B3_METHOD"
			objectID := "inventory-policy"
			versionField := "package_version"
			if assetID == validationRuleAssetID {
				kind = "B2_RULE"
				objectID = "rule.fg.so1002_replenishment"
				versionField = "professional_version"
			} else if assetID == "chip-gap-metric" || assetID == "6e06968946e1884650d4a753851ec88d" {
				kind = "B2_METRIC"
				objectID = "metric-shortage-qty"
				versionField = "professional_version"
			}
			body := fmt.Sprintf(`{
				"level":%q,
				"asset":{"asset_id":%q,"kind":%q,"name":"fixture asset","status":"EFFECTIVE",
					"version":{%q:"v1","activation_revision":1},
					"professional_ref":{"object_id":%q}},
				"professional":{"object_id":%q,"definition":"fixture definition","definition_digest":"%s"},
				"execution":{"status":"COMPATIBLE","references":{"config_ref":null}}
			}`, r.URL.Query().Get("level"), assetID, kind, versionField, objectID, objectID, strings.Repeat("a", 64))
			w.Header().Set("Content-Type", "application/json")
			_, _ = w.Write([]byte(body))
		default:
			http.NotFound(w, r)
		}
	}))
}

func principalContextBody(p governance.Principal) map[string]any {
	return map[string]any{
		"tenant_id":              p.TenantID,
		"actor_user_id":          p.UserID,
		"application_id":         p.ApplicationID,
		"application_release_id": p.ReleaseID,
		"turn_id":                p.TurnID,
		"purpose":                p.Purpose,
	}
}
func (f *fixture) request(identity, method, path string, body any, want int) []byte {
	f.t.Helper()
	var b io.Reader
	if body != nil {
		x, _ := json.Marshal(body)
		b = bytes.NewReader(x)
	}
	r, _ := http.NewRequest(method, f.host.URL+path, b)
	r.Header.Set("Authorization", "Bearer "+identity)
	r.Header.Set("Content-Type", "application/json")
	resp, e := http.DefaultClient.Do(r)
	if e != nil {
		f.t.Fatal(e)
	}
	defer resp.Body.Close()
	out, _ := io.ReadAll(resp.Body)
	if resp.StatusCode != want {
		f.t.Fatalf("%s %s: status%d want%d: %s", method, path, resp.StatusCode, want, out)
	}
	return out
}
func decode(t *testing.T, b []byte) map[string]any {
	t.Helper()
	var out map[string]any
	if e := json.Unmarshal(b, &out); e != nil {
		t.Fatalf("json: %s %v", b, e)
	}
	return out
}
func (f *fixture) session() string {
	return decode(f.t, f.request("demo-user", "POST", "/api/v1/cognitive/apps/channel-replenishment/sessions", map[string]any{}, 200))["session_id"].(string)
}
func TestSupplyChainRoundTripIsolationAndRevocation(t *testing.T) {
	f := setup(t)
	id := f.session()
	path := "/api/v1/agent-chat/" + id
	out := f.request("demo-user", "POST", path, map[string]string{"query": "SO1002需求增加到350后，有多少物料缺口？"}, 200)
	if !bytes.Contains(out, []byte("276.6")) || !bytes.Contains(out, []byte("336.6")) {
		t.Fatalf("wrong business result: %s", out)
	}
	msgs := decode(t, f.request("demo-user", "GET", "/api/v1/messages/"+id+"/load?limit=200", nil, 200))["data"].([]any)
	if len(msgs) != 2 {
		t.Fatal(msgs)
	}
	answer := msgs[1].(map[string]any)
	eid := answer["execution_id"].(string)
	mid := answer["id"].(string)
	evidence := "/api/v1/cognitive/evidence/" + eid + "?session_id=" + id + "&message_id=" + mid
	f.request("demo-user", "GET", evidence, nil, 200)
	f.request("demo-outsider", "GET", evidence, nil, 404)
	f.request("demo-engineer", "GET", "/api/v1/sessions/"+id, nil, 404)
	f.request("demo-user", "GET", "/api/v1/sessions/continue-stream/"+id+"?message_id="+mid, nil, 200)
	if len(f.store.Read().Sessions[id].Messages) != 2 {
		t.Fatal("resume reran turn")
	}
	f.request("demo-user", "POST", path, map[string]string{"query": "SO1002需求增加到350", "actor_user_id": "demo-admin"}, 400)
	var revoke []string
	for _, g := range f.store.Read().Grants {
		if g.Action == "service.invoke" || g.Action == "execution.invoke" || g.Action == "asset.context.read" {
			if g.ResourceType == "SERVICE" || g.ResourceType == "ASSET" {
				revoke = append(revoke, g.ID)
			}
		}
	}
	for _, gid := range revoke {
		f.request("demo-admin", "DELETE", "/api/v1/cognitive/governance/grants/"+gid, nil, 200)
	}
	f.request("demo-user", "POST", path, map[string]string{"query": "SO1002需求增加到350"}, 403)
	f.request("demo-user", "GET", evidence, nil, 403)
	if len(f.store.Read().Sessions[id].Messages) != 2 {
		t.Fatal("denied turn persisted output")
	}
	f.request("demo-user", "GET", "/api/v1/cognitive/governance/grants", nil, 403)
	f.request("demo-outsider", "GET", "/api/v1/cognitive/apps", nil, 200)
}
func TestPublishIsImmutableAndNextTurnUsesCurrentRelease(t *testing.T) {
	f := setup(t)
	id := f.session()
	a := f.store.Read().Apps["channel-replenishment"]
	old := *a.CurrentReleaseID
	config := a.Draft
	config.Basic.Name = "新发布名称"
	payloadBytes, _ := json.Marshal(config)
	var payload map[string]any
	json.Unmarshal(payloadBytes, &payload)
	payload["expected_draft_revision"] = a.Revision
	saved := decode(t, f.request("demo-engineer", "PUT", "/api/v1/cognitive/apps/"+a.ID, payload, 200))
	rev := saved["draft_revision"]
	check := decode(t, f.request("demo-engineer", "POST", "/api/v1/cognitive/apps/"+a.ID+"/release-checks", map[string]any{"expected_draft_revision": rev}, 200))
	if check["status"] != "PASS" {
		t.Fatal(check)
	}
	req := map[string]any{"check_id": check["check_id"], "expected_draft_revision": rev, "expected_current_release_id": old, "release_note": "版本绑定测试"}
	published := decode(t, f.request("demo-engineer", "POST", "/api/v1/cognitive/apps/"+a.ID+"/releases", req, 200))
	newID := published["release_id"].(string)
	if newID == old {
		t.Fatal("release reused")
	}
	f.request("demo-engineer", "POST", "/api/v1/cognitive/apps/"+a.ID+"/releases", req, 409)
	st := f.store.Read()
	for _, rel := range st.Apps[a.ID].Releases {
		if rel.ID == old && rel.Config.Basic.Name == config.Basic.Name {
			t.Fatal("old release mutated")
		}
	}
	out := f.request("demo-user", "POST", "/api/v1/agent-chat/"+id, map[string]string{"query": "SO1002需求增加到350"}, 200)
	if !strings.Contains(string(out), newID) {
		t.Fatal("next turn did not bind current release")
	}
}
func TestInvalidQuantityNeverCalculates(t *testing.T) {
	f := setup(t)
	id := f.session()
	f.request("demo-user", "POST", "/api/v1/agent-chat/"+id, map[string]string{"query": "SO1002需求增加到350"}, 200)
	out := f.request("demo-user", "POST", "/api/v1/agent-chat/"+id, map[string]string{"query": "需求改为0"}, 200)
	if bytes.Contains(out, []byte("276.6")) ||
		(!bytes.Contains(out, []byte("请明确订单与目标数量")) && !bytes.Contains(out, []byte("本次未执行计算"))) {
		t.Fatal(string(out))
	}
}

var captureMu sync.Mutex

func capture(h http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		path := os.Getenv("COGNARA_CONTRACT_CAPTURE")
		if path == "" || !strings.HasPrefix(r.URL.Path, "/internal/") {
			h.ServeHTTP(w, r)
			return
		}
		body, _ := io.ReadAll(r.Body)
		r.Body = io.NopCloser(bytes.NewReader(body))
		rec := httptest.NewRecorder()
		h.ServeHTTP(rec, r)
		var request, response any
		json.Unmarshal(body, &request)
		json.Unmarshal(rec.Body.Bytes(), &response)
		record := map[string]any{"method": r.Method, "path": r.URL.Path, "request": request, "status": rec.Code, "response": response, "provider": "fg-callback"}
		b, _ := json.Marshal(record)
		captureMu.Lock()
		f, e := os.OpenFile(path, os.O_CREATE|os.O_WRONLY|os.O_APPEND, 0600)
		if e == nil {
			f.Write(append(b, '\n'))
			f.Close()
		}
		captureMu.Unlock()
		for k, v := range rec.Header() {
			w.Header()[k] = v
		}
		w.WriteHeader(rec.Code)
		w.Write(rec.Body.Bytes())
	})
}

func TestServiceIdempotencyAndUsageCallbacks(t *testing.T) {
	f := setup(t)
	p, _ := governance.DemoIdentity("demo-user")
	p.ApplicationID = "channel-replenishment"
	p.ReleaseID = "release-seed-1"
	p.TurnID = "turn-dedup"
	p.Purpose = "application_turn"
	body := map[string]any{
		"service_ref":       map[string]string{"service_id": "replenishment-gap", "version": "v1.1"},
		"channel":           "INTERNAL_APPLICATION",
		"arguments":         map[string]any{"order_id": "SO1002", "target_quantity": 350},
		"execution_options": map[string]int{"max_rows": 100},
		"principal_context": principalContextBody(p),
		"correlation_context": map[string]string{
			"turn_id": p.TurnID, "application_release_id": p.ReleaseID,
			"assistant_message_id": "message-dedup", "tool_call_id": "tool-dedup",
		},
	}
	first, e := f.client.Do(context.Background(), p, "POST", "/internal/v1/service-executions", body, "same-call-key")
	if e != nil {
		t.Fatal(e)
	}
	again, e := f.client.Do(context.Background(), p, "POST", "/internal/v1/service-executions", body, "same-call-key")
	if e != nil || !bytes.Equal(first, again) {
		t.Fatalf("replay changed result: %v", e)
	}
	if len(f.store.Read().Usage) != 1 {
		t.Fatal("duplicate usage or missing callback")
	}
	body["arguments"] = map[string]any{"order_id": "SO1002", "target_quantity": 351}
	_, e = f.client.Do(context.Background(), p, "POST", "/internal/v1/service-executions", body, "same-call-key")
	remote, ok := e.(*cognitive.RemoteError)
	if !ok || remote.Status != 409 {
		t.Fatalf("conflicting replay accepted %v", e)
	}
}

func TestModelAgentToMockBusinessServiceEndToEnd(t *testing.T) {
	f := setup(t)
	t.Setenv("SSRF_WHITELIST", "127.0.0.1")
	t.Setenv("COGNARA_E2E_MODEL_KEY", "e2e-fixture-key")
	provider := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		var req struct {
			Stream   bool             `json:"stream"`
			Messages []map[string]any `json:"messages"`
		}
		json.NewDecoder(r.Body).Decode(&req)
		if !req.Stream {
			fmt.Fprint(w, `{"choices":[{"message":{"role":"assistant","content":"OK"},"finish_reason":"stop"}]}`)
			return
		}
		hasTool := false
		for _, m := range req.Messages {
			if m["role"] == "tool" {
				hasTool = true
			}
		}
		w.Header().Set("Content-Type", "text/event-stream")
		if !hasTool {
			fmt.Fprint(w, `data: {"choices":[{"index":0,"delta":{"tool_calls":[{"index":0,"id":"e2e-tool","type":"function","function":{"name":"cognitive_call_service","arguments":"{\"service_id\":\"replenishment-gap\",\"arguments\":{\"order_id\":\"SO1002\",\"target_quantity\":350}}"}}]},"finish_reason":"tool_calls"}]}`+"\n\n")
		} else {
			fmt.Fprint(w, `data: {"choices":[{"index":0,"delta":{"content":"芯片原始缺口276.6；未纳入后续到货，不承诺交期。"},"finish_reason":"stop"}]}`+"\n\n")
		}
		fmt.Fprint(w, "data: [DONE]\n\n")
	}))
	defer provider.Close()
	models, e := agentruntime.New([]agentruntime.ModelConfig{{ID: "e2e", Name: "模型协议验证", Model: "fixture", BaseURL: provider.URL + "/v1", APIKeyEnv: "COGNARA_E2E_MODEL_KEY", HTTP: provider.Client()}})
	if e != nil {
		t.Fatal(e)
	}
	f.server.Models = models
	if e = f.store.Update(func(st *app.State) error {
		a := st.Apps["channel-replenishment"]
		rel, _ := app.Current(a)
		rel.ID = "model-release"
		rel.Config.ModelPrompt.ModelID = "e2e"
		a.Releases = append(a.Releases, rel)
		a.CurrentReleaseID = &rel.ID
		st.Apps[a.ID] = a
		return nil
	}); e != nil {
		t.Fatal(e)
	}
	f.request("demo-user", "GET", "/api/v1/cognitive/models", nil, 403)
	catalog := f.request("demo-admin", "GET", "/api/v1/cognitive/models", nil, 200)
	if bytes.Contains(catalog, []byte("e2e-fixture-key")) {
		t.Fatal("credential leaked")
	}
	f.request("demo-user", "POST", "/api/v1/cognitive/models/e2e/test", map[string]any{}, 403)
	f.request("demo-admin", "POST", "/api/v1/cognitive/models/e2e/test", map[string]any{}, 200)
	id := f.session()
	out := f.request("demo-user", "POST", "/api/v1/agent-chat/"+id, map[string]string{"query": "核查SO1002增加到350的原始缺口"}, 200)
	if !bytes.Contains(out, []byte("276.6")) || !bytes.Contains(out, []byte("execution_id")) {
		t.Fatal(string(out))
	}
	if len(f.store.Read().Usage) != 1 {
		t.Fatal("model tool did not reach actual mock callback")
	}
}

func TestSQLiteBackedHTTPRecoveryAndFailureClosed(t *testing.T) {
	f := setup(t)
	path := filepath.Join(t.TempDir(), "http-state.db")
	db, e := app.OpenSQLite(path)
	if e != nil {
		t.Fatal(e)
	}
	f.server.Store = db
	f.store = db
	forceValidationOnlyModel(t, f)
	id := f.session()
	f.request("demo-user", "POST", "/api/v1/agent-chat/"+id, map[string]string{"query": "SO1002需求增加到350"}, 200)
	if e = db.Close(); e != nil {
		t.Fatal(e)
	}
	f.request("demo-user", "GET", "/api/v1/cognitive/apps", nil, 503)
	restored, e := app.OpenSQLite(path)
	if e != nil {
		t.Fatal(e)
	}
	defer restored.Close()
	f.server.Store = restored
	f.store = restored
	messages := decode(t, f.request("demo-user", "GET", "/api/v1/messages/"+id+"/load", nil, 200))["data"].([]any)
	if len(messages) != 2 || len(restored.Read().Usage) != 1 {
		t.Fatal("DB reopen lost persisted conversation or events")
	}
	f.request("demo-engineer", "GET", "/api/v1/sessions/"+id, nil, 404)
}

func TestValidationRejectsNonIntegerQuantityWithoutExecution(t *testing.T) {
	f := setup(t)
	for _, quantity := range []string{"350.5", "350.", "350e2", "350,500", "-350", "100001"} {
		id := f.session()
		out := f.request("demo-user", "POST", "/api/v1/agent-chat/"+id, map[string]string{"query": "SO1002需求增加到" + quantity}, 200)
		if !bytes.Contains(out, []byte("本次未执行计算")) || bytes.Contains(out, []byte("276.6")) {
			t.Fatalf("quantity %s was not rejected: %s", quantity, out)
		}
		if len(f.store.Read().Usage) != 0 {
			t.Fatal("rejected quantity generated usage")
		}
	}
}

func TestValidationRejectsExplicitZeroQuantityInFollowUp(t *testing.T) {
	f := setup(t)
	id := f.session()
	out := f.request("demo-user", "POST", "/api/v1/agent-chat/"+id, map[string]string{
		"query": "需求改为0",
	}, 200)
	if !bytes.Contains(out, []byte("本次未执行计算")) || bytes.Contains(out, []byte("276.6")) {
		t.Fatalf("explicit zero quantity was not rejected: %s", out)
	}
	if len(f.store.Read().Usage) != 0 {
		t.Fatal("explicit zero quantity generated usage")
	}
}
