package api_test

import (
	"bytes"
	"encoding/json"
	"errors"
	"io"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"reflect"
	"strings"
	"sync"
	"testing"

	"github.com/Tencent/WeKnora/internal/platform/governance"
)

const workbenchContractDir = "../../../../../docs/07-optimization/asset-workbench"

type workbenchCase struct {
	ID       string            `json:"id"`
	Actor    string            `json:"actor"`
	Op       string            `json:"op"`
	Headers  map[string]string `json:"headers"`
	Request  json.RawMessage   `json:"request"`
	Status   int               `json:"status"`
	Response json.RawMessage   `json:"response"`
}

type workbenchRoute struct{ Gateway, ABC string }

func loadWorkbenchContract(t *testing.T) ([]workbenchCase, map[string]workbenchRoute) {
	t.Helper()
	var samples struct {
		Profile string          `json:"profile"`
		Cases   []workbenchCase `json:"cases"`
	}
	readJSON(t, filepath.Join(workbenchContractDir, "workbench-cases.json"), &samples)
	var spec struct {
		Info    struct{ Version string } `json:"info"`
		Servers []struct{ URL string }   `json:"servers"`
		Paths   map[string]map[string]struct {
			OperationID string `json:"operationId"`
			ABCPath     string `json:"x-abc-path"`
		} `json:"paths"`
	}
	readJSON(t, filepath.Join(workbenchContractDir, "workbench.openapi.json"), &spec)
	if samples.Profile != "0.14.0" || spec.Info.Version != "0.14.0" || len(spec.Servers) != 1 {
		t.Fatalf("contract profile = %q/%q; gateway implements 0.14.0", samples.Profile, spec.Info.Version)
	}
	routes := map[string]workbenchRoute{}
	for path, methods := range spec.Paths {
		for method, op := range methods {
			if method != "post" || op.ABCPath == "" {
				t.Fatalf("%s %s is not a POST with x-abc-path", method, path)
			}
			routes[op.OperationID] = workbenchRoute{spec.Servers[0].URL + path, op.ABCPath}
		}
	}
	if len(routes) != 5 || len(samples.Cases) != 38 {
		t.Fatalf("contract has %d operations and %d cases; want 5 and 38", len(routes), len(samples.Cases))
	}
	return samples.Cases, routes
}

func readJSON(t *testing.T, path string, v any) {
	t.Helper()
	raw, err := os.ReadFile(path)
	if err != nil {
		t.Fatal(err)
	}
	if err = json.Unmarshal(raw, v); err != nil {
		t.Fatalf("%s: %v", path, err)
	}
}

func sameJSON(t *testing.T, a, b []byte) bool {
	t.Helper()
	var x, y any
	if json.Unmarshal(a, &x) != nil || json.Unmarshal(b, &y) != nil {
		return false
	}
	return reflect.DeepEqual(x, y)
}

// Actors map to fixture identities that carry no extra role: Q1 shared drafts must
// reach the trusted host for plain users, colleagues and the original creator alike.
var workbenchActors = map[string]string{
	"editor":            "demo-engineer",
	"reader":            "demo-user",
	"no_resource_grant": "demo-user",
	"reference_revoked": "demo-user",
	"colleague":         "demo-user",
	"foreign_tenant":    "demo-outsider",
	"session_revoked":   "revoked-session",
	"no_session":        "",
}

type workbenchCall struct {
	Path, Authorization, Profile, Key, RequestID, Cookie string
	Body                                                 []byte
}

type workbenchUpstream struct {
	mu    sync.Mutex
	calls []workbenchCall
	reply func(workbenchCall) (int, []byte)
}

func (u *workbenchUpstream) ServeHTTP(w http.ResponseWriter, r *http.Request) {
	body, _ := io.ReadAll(r.Body)
	call := workbenchCall{r.URL.Path, r.Header.Get("Authorization"), r.Header.Get("X-Workbench-Profile"),
		r.Header.Get("Idempotency-Key"), r.Header.Get("X-Request-ID"), r.Header.Get("Cookie"), body}
	u.mu.Lock()
	u.calls = append(u.calls, call)
	u.mu.Unlock()
	status, payload := u.reply(call)
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(status)
	_, _ = w.Write(payload)
}

func (u *workbenchUpstream) take() []workbenchCall {
	u.mu.Lock()
	defer u.mu.Unlock()
	calls := u.calls
	u.calls = nil
	return calls
}

func workbenchPost(t *testing.T, url, identity string, headers map[string]string, body []byte) (*http.Response, []byte) {
	t.Helper()
	request, err := http.NewRequest(http.MethodPost, url, bytes.NewReader(body))
	if err != nil {
		t.Fatal(err)
	}
	if identity != "" {
		request.Header.Set("Authorization", "Bearer "+identity)
	}
	request.Header.Set("Content-Type", "application/json")
	for name, value := range headers {
		request.Header.Set(name, value)
	}
	response, err := http.DefaultClient.Do(request)
	if err != nil {
		t.Fatal(err)
	}
	defer response.Body.Close()
	out, _ := io.ReadAll(response.Body)
	return response, out
}

func TestWorkbenchGatewayReplaysContractCases(t *testing.T) {
	cases, routes := loadWorkbenchContract(t)
	f := setup(t)
	byID := map[string]workbenchCase{}
	for _, c := range cases {
		byID[c.ID] = c
	}
	upstream := &workbenchUpstream{reply: func(call workbenchCall) (int, []byte) {
		c := byID[call.RequestID]
		return c.Status, c.Response
	}}
	abc := httptest.NewServer(upstream)
	defer abc.Close()
	f.server.ABCBaseURL = abc.URL

	for _, c := range cases {
		identity, known := workbenchActors[c.Actor]
		route, ok := routes[c.Op]
		if !known || !ok {
			t.Fatalf("%s: unmapped actor %q or operation %q", c.ID, c.Actor, c.Op)
		}
		headers := map[string]string{"Cookie": "browser-session=must-not-leave-gateway"}
		for name, value := range c.Headers {
			headers[name] = value
		}
		response, body := workbenchPost(t, f.host.URL+route.Gateway, identity, headers, c.Request)
		if response.StatusCode != c.Status || !sameJSON(t, body, c.Response) {
			t.Errorf("%s %s: status %d body %s; want %d %s", c.ID, c.Op, response.StatusCode, body, c.Status, c.Response)
		}
		if response.Header.Get("X-Request-ID") != c.ID || response.Header.Get("Cache-Control") != "no-store" {
			t.Errorf("%s: headers %v", c.ID, response.Header)
		}
		calls := upstream.take()
		if c.Actor == "no_session" || c.Actor == "session_revoked" {
			if len(calls) != 0 {
				t.Errorf("%s: invalid session reached the trusted host: %+v", c.ID, calls)
			}
			continue
		}
		if len(calls) != 1 {
			t.Fatalf("%s: forwarded %d times; want 1", c.ID, len(calls))
		}
		call := calls[0]
		d, err := governance.VerifyWorkbench(strings.TrimPrefix(call.Authorization, "Bearer "), f.server.SigningKey)
		if err != nil || d.Principal.UserID != identity || d.Principal.ApplicationID != "" {
			t.Errorf("%s: delegation %+v %v", c.ID, d, err)
		}
		if call.Path != route.ABC || call.Profile != "0.14.1" ||
			call.RequestID != c.ID || call.Key != c.Headers["Idempotency-Key"] || call.Cookie != "" {
			t.Errorf("%s: forwarded %+v", c.ID, call)
		}
		if !sameJSON(t, call.Body, c.Request) {
			t.Errorf("%s: forwarded body %s; want %s", c.ID, call.Body, c.Request)
		}
	}
}

func TestWorkbenchGatewayRejectsBeforeUpstream(t *testing.T) {
	_, routes := loadWorkbenchContract(t)
	f := setup(t)
	upstream := &workbenchUpstream{reply: func(workbenchCall) (int, []byte) { return 200, []byte(`{}`) }}
	abc := httptest.NewServer(upstream)
	defer abc.Close()
	f.server.ABCBaseURL = abc.URL
	save := f.host.URL + routes["wbSave"].Gateway
	valid := []byte(`{"draft_id":"d"}`)

	cases := []struct {
		name    string
		headers map[string]string
		body    []byte
		status  int
		code    string
	}{
		{"missing idempotency key", nil, valid, 400, "INVALID_REQUEST"},
		{"blank idempotency key", map[string]string{"Idempotency-Key": " "}, valid, 400, "INVALID_REQUEST"},
		{"oversized idempotency key", map[string]string{"Idempotency-Key": strings.Repeat("k", 129)}, valid, 400, "INVALID_REQUEST"},
		{"oversized request id", map[string]string{"Idempotency-Key": "k", "X-Request-ID": strings.Repeat("r", 161)}, valid, 400, "INVALID_REQUEST"},
		{"non-JSON body", map[string]string{"Idempotency-Key": "k"}, []byte("draft"), 400, "INVALID_REQUEST"},
		{"body over 3 MiB", map[string]string{"Idempotency-Key": "k"}, append([]byte(`"`), append(bytes.Repeat([]byte("x"), 3*1024*1024), '"')...), 413, "PAYLOAD_TOO_LARGE"},
	}
	for _, c := range cases {
		response, body := workbenchPost(t, save, "demo-user", c.headers, c.body)
		got := decode(t, body)
		errBody, _ := got["error"].(map[string]any)
		if response.StatusCode != c.status || errBody["code"] != c.code || got["request_id"] == "" {
			t.Errorf("%s: %d %s", c.name, response.StatusCode, body)
		}
		if _, extra := errBody["retryable"]; extra || len(got) != 2 {
			t.Errorf("%s: error body is outside the 0.14.0 Error schema: %s", c.name, body)
		}
	}

	request, _ := http.NewRequest(http.MethodPost, save, bytes.NewReader(valid))
	request.Header.Set("Authorization", "Bearer demo-user")
	request.Header.Add("Idempotency-Key", "a")
	request.Header.Add("Idempotency-Key", "b")
	response, err := http.DefaultClient.Do(request)
	if err != nil {
		t.Fatal(err)
	}
	response.Body.Close()
	if response.StatusCode != 400 {
		t.Errorf("repeated idempotency key: status %d; want 400", response.StatusCode)
	}

	response, _ = workbenchPost(t, strings.Replace(save, "/drafts/save", "/drafts/publish", 1), "demo-engineer",
		map[string]string{"Idempotency-Key": "publish-1"}, []byte(`{"draft_id":"draft-1","expected_draft_revision":1}`))
	if response.StatusCode != 200 {
		t.Errorf("publish status %d; want 200", response.StatusCode)
	}
	if calls := upstream.take(); len(calls) != 1 || calls[0].Path != "/api/workbench/v1/drafts/publish" || calls[0].Profile != "0.14.1" {
		t.Fatalf("publish was not forwarded on profile 0.14.1: %+v", calls)
	}

	response, body := workbenchPost(t, f.host.URL+routes["wbSearch"].Gateway, "demo-user", nil, []byte(`{}`))
	if response.StatusCode != 200 || response.Header.Get("X-Request-ID") == "" {
		t.Fatalf("search without request id: %d %s", response.StatusCode, body)
	}
	calls := upstream.take()
	if len(calls) != 1 || calls[0].RequestID != response.Header.Get("X-Request-ID") || calls[0].Key != "" {
		t.Fatalf("gateway must generate and forward one request id for reads: %+v", calls)
	}
}

func TestWorkbenchGatewayRequiresVerifiableBearer(t *testing.T) {
	_, routes := loadWorkbenchContract(t)
	f := setup(t)
	upstream := &workbenchUpstream{reply: func(workbenchCall) (int, []byte) { return 200, []byte(`{}`) }}
	abc := httptest.NewServer(upstream)
	defer abc.Close()
	f.server.ABCBaseURL = abc.URL
	f.server.ResolveBrowserIdentity = func(r *http.Request) (governance.Principal, error) {
		if c, err := r.Cookie("session"); err == nil && c.Value == "sso" {
			return governance.Principal{TenantID: "42", UserID: "sso-user", Role: "user", Scope: "east"}, nil
		}
		return governance.Principal{}, errors.New("no session")
	}

	response, body := workbenchPost(t, f.host.URL+routes["wbSearch"].Gateway, "", map[string]string{"Cookie": "session=sso"}, []byte(`{}`))
	if response.StatusCode != 401 || decode(t, body)["error"].(map[string]any)["code"] != "AUTHENTICATION_REQUIRED" {
		t.Fatalf("cookie-only session: %d %s", response.StatusCode, body)
	}
	if calls := upstream.take(); len(calls) != 0 {
		t.Fatalf("cookie-only session was forwarded: %+v", calls)
	}
}

func TestWorkbenchGatewayUpstreamFailuresFailClosed(t *testing.T) {
	_, routes := loadWorkbenchContract(t)
	replies := map[string]http.HandlerFunc{
		"redirect": func(w http.ResponseWriter, r *http.Request) {
			http.Redirect(w, r, "https://elsewhere.invalid/", http.StatusFound)
		},
		"non-JSON": func(w http.ResponseWriter, _ *http.Request) { _, _ = io.WriteString(w, "ok") },
		"undeclared status": func(w http.ResponseWriter, _ *http.Request) {
			w.WriteHeader(http.StatusInternalServerError)
			_, _ = io.WriteString(w, `{"error":{"code":"BOOM","message":"x"}}`)
		},
		"error without status": func(w http.ResponseWriter, _ *http.Request) {
			_, _ = io.WriteString(w, `{"error":{"code":"REVISION_CONFLICT","message":"x"}}`)
		},
		"status without error": func(w http.ResponseWriter, _ *http.Request) {
			w.WriteHeader(http.StatusConflict)
			_, _ = io.WriteString(w, `{"draft_id":"d"}`)
		},
	}
	for name, reply := range replies {
		f := setup(t)
		abc := httptest.NewServer(reply)
		f.server.ABCBaseURL = abc.URL
		for op, want := range map[string]string{"wbSelector": "UNAVAILABLE", "wbSave": "COMMIT_UNKNOWN"} {
			response, body := workbenchPost(t, f.host.URL+routes[op].Gateway, "demo-user", map[string]string{"Idempotency-Key": "k"}, []byte(`{}`))
			if response.StatusCode != 503 || decode(t, body)["error"].(map[string]any)["code"] != want {
				t.Errorf("%s %s: %d %s; want 503 %s", name, op, response.StatusCode, body, want)
			}
		}
		abc.Close()
	}

	f := setup(t)
	abc := httptest.NewServer(http.NotFoundHandler())
	f.server.ABCBaseURL = abc.URL
	abc.Close()
	response, body := workbenchPost(t, f.host.URL+routes["wbCreate"].Gateway, "demo-user", map[string]string{"Idempotency-Key": "k"}, []byte(`{}`))
	if response.StatusCode != 503 || decode(t, body)["error"].(map[string]any)["code"] != "COMMIT_UNKNOWN" {
		t.Errorf("unreachable host on write: %d %s", response.StatusCode, body)
	}
	f.server.ABCBaseURL = ""
	t.Setenv("ABC_BASE_URL", "")
	response, body = workbenchPost(t, f.host.URL+routes["wbCreate"].Gateway, "demo-user", map[string]string{"Idempotency-Key": "k"}, []byte(`{}`))
	if response.StatusCode != 503 || decode(t, body)["error"].(map[string]any)["code"] != "UNAVAILABLE" {
		t.Errorf("unconfigured host: %d %s", response.StatusCode, body)
	}
}

func TestWorkbenchGatewayAuditsWithoutContent(t *testing.T) {
	_, routes := loadWorkbenchContract(t)
	f := setup(t)
	abc := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.Header.Get("X-Request-ID") == "audit-conflict" {
			w.WriteHeader(http.StatusConflict)
			_, _ = io.WriteString(w, `{"request_id":"audit-conflict","error":{"code":"REVISION_CONFLICT","message":"x"}}`)
			return
		}
		_, _ = io.WriteString(w, `{"draft_id":"d","draft_revision":2}`)
	}))
	defer abc.Close()
	f.server.ABCBaseURL = abc.URL

	secret := "敏感定义正文"
	for rid, status := range map[string]int{"audit-ok": 200, "audit-conflict": 409} {
		response, body := workbenchPost(t, f.host.URL+routes["wbSave"].Gateway, "demo-user",
			map[string]string{"Idempotency-Key": "k-" + rid, "X-Request-ID": rid}, []byte(`{"content":{"definition":"`+secret+`"}}`))
		if response.StatusCode != status {
			t.Fatalf("%s: %d %s", rid, response.StatusCode, body)
		}
	}
	outcomes := map[string]string{}
	for _, event := range f.store.ReadOperational().Audit {
		if event.Action != "workbench.wbSave" {
			continue
		}
		if event.TenantID != "42" || event.ActorID != "demo-user" {
			t.Errorf("audit identity = %+v", event)
		}
		outcomes[event.RequestID] = event.Outcome
		if raw, _ := json.Marshal(event); bytes.Contains(raw, []byte(secret)) || bytes.Contains(raw, []byte("Bearer")) {
			t.Errorf("audit leaks content or credentials: %s", raw)
		}
	}
	if outcomes["audit-ok"] != "success" || outcomes["audit-conflict"] != "denied" {
		t.Fatalf("audit outcomes = %v", outcomes)
	}
}
