package api_test

import (
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
	"time"

	"github.com/Tencent/WeKnora/internal/platform/governance"
)

const wbBase = "/api/v1/cognitive/workbench/v1"

func workbenchFixture(t *testing.T) (*fixture, *workbenchUpstream) {
	f := setup(t)
	upstream := &workbenchUpstream{reply: func(workbenchCall) (int, []byte) { return 200, []byte(`{"ok":true}`) }}
	abc := httptest.NewServer(upstream)
	t.Cleanup(abc.Close)
	f.server.ABCBaseURL = abc.URL
	return f, upstream
}

func wbGrant(f *fixture, kind, subject, action, selector string, want int) string {
	f.t.Helper()
	out := decode(f.t, f.request("demo-admin", "POST", "/api/v1/cognitive/governance/grants", map[string]string{
		"subject_type": kind, "subject_id": subject, "resource_type": "WORKBENCH", "resource_id": selector, "action": action, "scope": "east"}, want))
	id, _ := out["grant_id"].(string)
	return id
}

func wbInternal(t *testing.T, f *fixture, path, token string, body any, want int) map[string]any {
	t.Helper()
	raw, _ := json.Marshal(body)
	r, out := workbenchPost(t, f.host.URL+"/internal/v1/workbench/"+path, "fixture-service", map[string]string{"X-Delegation-Token": token}, raw)
	if r.StatusCode != want {
		t.Fatalf("%s: %d %s", path, r.StatusCode, out)
	}
	return decode(t, out)
}

func wbDecide(t *testing.T, f *fixture, token, subject, action, resource string, scopes ...string) string {
	t.Helper()
	return wbInternal(t, f, "authorize", token, map[string]any{"subject": subject, "action": action, "resource": resource, "scopes": scopes}, 200)["decision"].(string)
}

func wbCall(t *testing.T, f *fixture, who, path, body string, want int) map[string]any {
	t.Helper()
	r, out := workbenchPost(t, f.host.URL+wbBase+path, who, map[string]string{"Idempotency-Key": "k1"}, []byte(body))
	if r.StatusCode != want {
		t.Fatalf("%s %s: %d %s; want %d", who, path, r.StatusCode, out, want)
	}
	return decode(t, out)
}

func TestWorkbenchRoutesMatchContract(t *testing.T) {
	var spec struct {
		Info  struct{ Version string } `json:"info"`
		Paths map[string]map[string]struct {
			ID     string                  `json:"operationId"`
			ABC    string                  `json:"x-abc-path"`
			Mode   string                  `json:"x-call-mode"`
			Params []struct{ Name string } `json:"parameters"`
		} `json:"paths"`
	}
	readJSON(t, "../../../../../contracts/api/fg-workbench-v0.14.1.openapi.json", &spec)
	if spec.Info.Version != "0.14.1" || len(spec.Paths) != 85 {
		t.Fatalf("contract %s with %d paths", spec.Info.Version, len(spec.Paths))
	}
	f, upstream := workbenchFixture(t)
	for path, methods := range spec.Paths {
		op, ok := methods["post"]
		if !ok {
			f.request("demo-user", "GET", wbBase+path, nil, 200)
			continue
		}
		if op.ID == "a5Execute" {
			continue
		}
		wbCall(t, f, "demo-engineer", path, `{}`, 200)
		calls := upstream.take()
		if len(calls) != 1 || calls[0].Path != op.ABC || calls[0].Profile != "0.14.1" {
			t.Fatalf("%s: %+v", path, calls)
		}
		keyed := false
		for _, p := range op.Params {
			keyed = keyed || p.Name == "Idempotency-Key"
		}
		if keyed != (calls[0].Key != "") {
			t.Errorf("%s: idempotency key %q", path, calls[0].Key)
		}
		who := wbInternal(t, f, "introspect", strings.TrimPrefix(calls[0].Authorization, "Bearer "), map[string]any{}, 200)
		if who["mode"] != op.Mode || who["operation"] != op.ID || who["actor_user_id"] != "demo-engineer" || who["tenant_id"] != "42" {
			t.Errorf("%s: %v", path, who)
		}
	}
	r, _ := workbenchPost(t, f.host.URL+wbBase+"/metrics/unknown", "demo-engineer", nil, []byte(`{}`))
	if r.StatusCode != 404 {
		t.Errorf("unlisted route: %d", r.StatusCode)
	}
}

func TestWorkbenchGrantsAndRevocation(t *testing.T) {
	f, upstream := workbenchFixture(t)
	publish := `{"draft_id":"d1","expected_draft_revision":1}`
	for _, group := range []string{"terms", "metrics", "rules", "knowledge"} {
		wbCall(t, f, "demo-user", "/"+group+"/save", `{"draft_id":"d1"}`, 200)
		if out := wbCall(t, f, "demo-user", "/"+group+"/publish", publish, 403); out["error"].(map[string]any)["code"] != "ACTION_DENIED" {
			t.Fatalf("publish without grant: %v", out)
		}
	}
	calls := upstream.take()
	if len(calls) != 4 {
		t.Fatalf("denied publish reached host: %d", len(calls))
	}
	token := strings.TrimPrefix(calls[1].Authorization, "Bearer ")
	if wbDecide(t, f, token, "USER", "draft.publish", "b.workbench", "tenant/42", "draft/d1") != "DENY" ||
		wbDecide(t, f, token, "USER", "draft.save", "b.workbench", "tenant/43", "draft/d1") != "DENY" ||
		wbDecide(t, f, token, "USER", "draft.save", "b2.definition", "tenant/42") != "DENY" ||
		wbDecide(t, f, token, "APPLICATION", "draft.publish", "b.workbench", "tenant/42") != "ALLOW" {
		t.Fatal("unexpected decisions")
	}
	id := wbGrant(f, "USER", "demo-user", "draft.publish", "draft/d1", 200)
	wbGrant(f, "USER", "demo-user", "draft.save", "*", 400)
	wbGrant(f, "USER", "demo-user", "c2.fact.read", "*", 400)
	wbGrant(f, "APPLICATION", "channel-replenishment", "draft.publish", "*", 400)
	if wbDecide(t, f, token, "USER", "draft.publish", "b.workbench", "tenant/42", "draft/d1") != "ALLOW" ||
		wbDecide(t, f, token, "USER", "draft.publish", "b.workbench", "tenant/42", "draft/d2") != "DENY" {
		t.Fatal("exact grant not enforced")
	}
	wbCall(t, f, "demo-user", "/metrics/publish", publish, 200)
	token = strings.TrimPrefix(upstream.take()[0].Authorization, "Bearer ")
	wbDecide(t, f, token, "USER", "draft.publish", "b.workbench", "tenant/42", "draft/d1")
	audited := false
	for _, e := range f.store.ReadOperational().Audit {
		audited = audited || (e.Action == "workbench.allow.draft.publish" && e.ClientID == "cognara-workbench")
	}
	if !audited {
		t.Error("publish decision not audited")
	}
	f.request("demo-admin", "DELETE", "/api/v1/cognitive/governance/grants/"+id, nil, 200)
	if wbDecide(t, f, token, "USER", "draft.publish", "b.workbench", "tenant/42", "draft/d1") != "DENY" {
		t.Fatal("revocation ignored for live delegation")
	}
	wbCall(t, f, "demo-user", "/metrics/publish", publish, 403)

	appGrant := wbGrant(f, "APPLICATION", "cognara-workbench", "draft.create", "*", 200)
	f.request("demo-admin", "DELETE", "/api/v1/cognitive/governance/grants/"+appGrant, nil, 200)
	wbCall(t, f, "demo-engineer", "/metrics/save", `{"name":"m"}`, 403)
	wbCall(t, f, "demo-engineer", "/terms/save", `{"domain":"d"}`, 200)

	plain := governance.Sign(governance.Principal{TenantID: "42", UserID: "demo-admin", Role: "admin", Scope: "east", Audience: "cognitive-business"}, f.server.SigningKey)
	if wbInternal(t, f, "introspect", plain, map[string]any{}, 200)["active"] != false {
		t.Fatal("ordinary delegation accepted as workbench delegation")
	}
	if _, err := governance.Verify(token, f.server.SigningKey); err == nil {
		t.Fatal("workbench delegation accepted elsewhere")
	}
}

func TestWorkbenchFormalHostDeniesByDefault(t *testing.T) {
	f, _ := workbenchFixture(t)
	f.server.ResolveBrowserIdentity = func(r *http.Request) (governance.Principal, error) {
		return governance.Principal{TenantID: "42", UserID: "boss", Role: "admin", Scope: "east"}, nil
	}
	wbCall(t, f, "x", "/terms/save", `{"draft_id":"d1"}`, 200)
	wbCall(t, f, "x", "/terms/save", `{"domain":"d"}`, 403)
	wbCall(t, f, "x", "/metrics/drafts", `{}`, 503)
	f.server.WorkbenchApplicationID = "wb-app"
	wbCall(t, f, "x", "/metrics/drafts", `{}`, 200)
	wbCall(t, f, "x", "/resources/catalog", `{}`, 403)
}

func TestWorkbenchMappingConsentAndStatuses(t *testing.T) {
	f, upstream := workbenchFixture(t)
	digest := strings.Repeat("a", 64)
	intent := map[string]any{"action": "PUBLISH_ENABLE", "operation_id": strings.Repeat("1", 32),
		"key": map[string]string{"asset_id": strings.Repeat("2", 32), "mapping_id": "m1"}, "revision": 1,
		"mapping_digest": digest, "expected_generation": 0, "before": map[string]any{"current": nil, "last_revision": 0},
		"expires_at": time.Now().Add(5 * time.Minute).UTC().Format(time.RFC3339)}
	enc := func(v any) string { b, _ := json.Marshal(v); return string(b) }
	req := map[string]any{"intent": intent, "selections": map[string]string{"r1": digest}}
	wbCall(t, f, "demo-user", "/mappings/execute", enc(req), 403)
	wbCall(t, f, "demo-engineer", "/mappings/execute", enc(map[string]any{"intent": intent, "selections": req["selections"], "consent": "forged"}), 400)
	wbCall(t, f, "demo-engineer", "/mappings/execute", enc(req), 200)
	call := upstream.take()[0]
	sent := decode(t, call.Body)
	token := strings.TrimPrefix(call.Authorization, "Bearer ")
	got := wbInternal(t, f, "consent", token, map[string]any{"consent": sent["consent"]}, 200)
	if got["valid"] != true || enc(got["intent"]) != enc(intent) {
		t.Fatalf("consent: %v", got)
	}
	if wbInternal(t, f, "consent", token, map[string]any{"consent": "g1.other"}, 200)["valid"] != false {
		t.Fatal("foreign consent accepted")
	}
	intent["expires_at"] = time.Now().Add(time.Hour).UTC().Format(time.RFC3339)
	wbCall(t, f, "demo-engineer", "/mappings/execute", enc(req), 400)

	upstream.reply = func(workbenchCall) (int, []byte) {
		return 429, []byte(`{"request_id":"r","error":{"code":"RESULT_LIMIT","message":"x"}}`)
	}
	wbCall(t, f, "demo-engineer", "/mappings/query", `{}`, 429)
	upstream.reply = func(workbenchCall) (int, []byte) { return 404, []byte(`{"detail":"Not Found"}`) }
	if out := wbCall(t, f, "demo-engineer", "/metrics/publish", `{}`, 503); out["error"].(map[string]any)["code"] != "UNAVAILABLE" {
		t.Fatalf("unmounted route: %v", out)
	}
}

func TestWorkbenchFormalReadActions(t *testing.T) {
	f, upstream := workbenchFixture(t)
	upstream.reply = func(workbenchCall) (int, []byte) {
		return 200, []byte(`{"display_status":"EFFECTIVE","base":{"asset_id":"a1"},"form":{"domain":"d","kind":"B2_METRIC"},"binding":{}}`)
	}
	actions := func() string {
		b, _ := json.Marshal(wbCall(t, f, "demo-user", "/metrics/read", `{"asset_id":"a1"}`, 200)["allowed_actions"])
		return string(b)
	}
	if got := actions(); got != `["read","revise"]` {
		t.Fatalf("actions %s", got)
	}
	wbGrant(f, "USER", "demo-user", "draft.revise", "asset/other", 200)
	if got := actions(); got != `["read"]` {
		t.Fatalf("actions %s", got)
	}
}
