package runtime

import (
	"context"
	"encoding/json"
	"fmt"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"

	app "github.com/Tencent/WeKnora/internal/platform/applications"
	"github.com/Tencent/WeKnora/internal/platform/connectors/abc"
	"github.com/Tencent/WeKnora/internal/platform/connectors/cognitive"
	"github.com/Tencent/WeKnora/internal/platform/governance"
)

var v2Asset = strings.Repeat("c", 32)

const v2Metric = `{"input_status":"DESCRIBED","parameters":[{"name":"start","datatype":"date"},{"name":"end","datatype":"date"}],
"window":{"period":"DAY","start":"2026-01-01","end":"2027-01-01","fixed_parameters":[],
"dimensions":[{"key":"d0","label":"园区","datatype":"string"}],"groups":[[],["d0"]],"filters":["d0"],"operators":["eq","in"]}}`

type v2Host struct {
	t                          *testing.T
	run                        *serviceTool
	ready, revision, readiness string
	kind, content              string
	config                     int
	allowed                    bool
	bundles, dispatched        []map[string]any
	reply                      func(n int, body map[string]any) (int, string)
}

func newV2Host(t *testing.T) *v2Host {
	h := &v2Host{t: t, ready: "COMPATIBLE", revision: abc.ContextBundleContractRevisionV2, readiness: "UNKNOWN",
		kind: "B2_METRIC", content: v2Metric, config: 1, allowed: true}
	h.reply = func(n int, _ map[string]any) (int, string) {
		return 200, fmt.Sprintf(`{"execution_id":"e%d","status":"SUCCESS","result":{"value":"50","unit":"%%"}}`, n)
	}
	a4 := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		ref := fmt.Sprintf(`{"asset_id":%q,"exact":{"version":"3","digest":%q,"activation_revision":1}}`, v2Asset, strings.Repeat("b", 64))
		switch r.URL.Path {
		case "/api/a4/assets":
			fmt.Fprint(w, `{"items":[],"status":"NO_MATCH"}`)
		case "/api/a4/context-bundle":
			var body map[string]any
			_ = json.NewDecoder(r.Body).Decode(&body)
			h.bundles = append(h.bundles, body)
			fmt.Fprintf(w, `{"contract_revision":%q,"status":"OK","view":"CONSUMER","level":"STANDARD","primary":[%s],
"contents":[{"reference":%s,"roles":["PRIMARY"],"label":"x","untrusted":true,"asset_kind":%q,"content":%s}],
"relations":[],"followup":[],"completeness":"COMPLETE","limits":[],"warnings":[],
"scope":[{"asset_id":%q,"steps":[],"perspectives":[]}],"dependency_coverage":"COVERED","execution_readiness":%q}`,
				h.revision, ref, ref, h.kind, h.content, v2Asset, h.readiness)
		default:
			fmt.Fprintf(w, `{"level":"EXECUTION_CONTEXT","asset":{"asset_id":%q,"kind":%q,"name":"x","status":"EFFECTIVE",
"version":{"package_version":"1.1.0","activation_revision":1},"professional_ref":{"object_id":"o"}},
"professional":{"object_id":"o","definition_digest":%q},
"execution":{"status":%q,"references":{"config_ref":{"key":{"asset_id":%q,"mapping_id":"m"},"revision":%d,"digest":%q}}}}`,
				v2Asset, h.kind, strings.Repeat("a", 64), h.ready, v2Asset, h.config, strings.Repeat("b", 64))
		}
	}))
	de := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		var body map[string]any
		_ = json.NewDecoder(r.Body).Decode(&body)
		h.dispatched = append(h.dispatched, body)
		status, text := h.reply(len(h.dispatched), body)
		w.WriteHeader(status)
		fmt.Fprint(w, text)
	}))
	t.Cleanup(a4.Close)
	t.Cleanup(de.Close)
	request := runtimeRequest(t)
	request.Release.Config.CapabilityRefs.AssetRefs = []app.AssetRef{{AssetID: v2Asset}}
	h.run = &serviceTool{
		client: &cognitive.Client{BaseURL: de.URL, ServiceToken: "fixture-service", SigningKey: []byte("fixture-key")},
		a4:     &abc.Client{BaseURL: a4.URL, ContextV2: true}, queryV2: true,
		request: request, resources: map[string]ResourceCheck{},
		authorize: func(governance.Principal, string, string, string) bool { return h.allowed },
	}
	return h
}

func (h *v2Host) exec(kind, fields string) (*ToolResult, error) {
	h.run.calls = 0
	args := json.RawMessage(fmt.Sprintf(`{"asset_id":%q,%s}`, v2Asset, fields))
	if kind == "task" {
		return (&taskTool{run: h.run}).Execute(context.Background(), args)
	}
	return (&assetTool{kind: "cognitive_" + kind, run: h.run}).Execute(context.Background(), args)
}

func (h *v2Host) call(kind, fields string, ok bool) string {
	h.t.Helper()
	out, err := h.exec(kind, fields)
	if err != nil || out == nil || out.Success != ok {
		h.t.Fatalf("%s %s: want success=%v, got %+v %v", kind, fields, ok, out, err)
	}
	return out.Output
}

func (h *v2Host) last() string {
	if len(h.run.outcomes) == 0 {
		return ""
	}
	return h.run.outcomes[len(h.run.outcomes)-1].Status
}

func TestV2ContextIsOptInAndNeverFallsBack(t *testing.T) {
	h := newV2Host(t)
	for _, kind := range []string{"cognitive_get_asset_context", "cognitive_execute_relational", "cognitive_execute"} {
		tool := &assetTool{kind: kind, run: h.run}
		if !json.Valid(tool.Parameters()) || string(tool.Parameters()) == string(tool.v1Parameters()) {
			t.Fatalf("%s has no valid v2 schema", kind)
		}
	}
	if out := h.call("get_asset_context", `"include_optional":true`, true); !strings.Contains(out, `"dependency_coverage":"COVERED"`) {
		t.Fatal(out)
	}
	if h.bundles[0]["contract_revision"] != abc.ContextBundleContractRevisionV2 || h.bundles[0]["include_optional"] != true {
		t.Fatalf("v2 request: %v", h.bundles[0])
	}
	h.call("get_asset_context", `"resource_revision":1,"activation_revision":5`, true)
	if ref := h.bundles[1]["references"].([]any)[0].(map[string]any); ref["activation_revision"] != float64(5) {
		t.Fatalf("resource reference: %v", ref)
	}
	h.call("get_asset_context", `"resource_revision":1`, false)
	h.readiness = "READY"
	h.call("get_asset_context", `"depth":0`, false)
	h.readiness, h.revision = "UNKNOWN", abc.ContextBundleContractRevision
	h.call("get_asset_context", `"depth":0`, false)
	if len(h.bundles) != 4 || h.last() != app.OutcomeFailure {
		t.Fatalf("unexpected fallback or outcome: %d %v", len(h.bundles), h.run.outcomes)
	}
	h.run.a4.ContextV2 = false
	h.call("get_asset_context", `"include_optional":true`, false)
	if out := h.call("get_asset_context", `"depth":0`, true); strings.Contains(out, "dependency_coverage") || h.bundles[4]["contract_revision"] != nil {
		t.Fatal("v1 request changed")
	}
}

func TestV2FormalInputsFollowDeclaration(t *testing.T) {
	h := newV2Host(t)
	june := `"parameters":{"start":"2026-06-01","end":"2026-07-01"}`
	h.call("execute", june+`,"dimensions":["d0"],"filters":[{"property":"d0","operator":"in","value":["甲","乙"]}]`, true)
	payload := h.dispatched[0]["payload"].(map[string]any)
	if len(payload["dimensions"].([]any)) != 1 || len(payload["filters"].([]any)) != 1 || h.last() != "SUCCESS" {
		t.Fatalf("payload %v outcomes %v", payload, h.run.outcomes)
	}
	for _, bad := range []string{
		`"parameters":{"start":"2026-06-01"}`,
		`"parameters":{"start":"2025-06-01","end":"2026-07-01"}`,
		june + `,"dimensions":["d9"]`,
		june + `,"filters":[{"property":"d9","operator":"eq","value":"甲"}]`,
		june + `,"filters":[{"property":"d0","operator":"eq","value":7}]`,
		june + `,"asset_version":"3"`,
	} {
		h.call("execute", bad, false)
	}
	h.kind, h.content = "B2_RULE", `{"input_status":"DESCRIBED","parameters":[{"name":"park","datatype":"string"}]}`
	h.call("task", `"capability_type":"BASIC_RULE","payload":{"inputs":{"park":"甲"}}`, true)
	h.call("task", `"capability_type":"BASIC_RULE","payload":{"inputs":{"other":"甲"}}`, false)
	h.call("task", `"capability_type":"BASIC_METRIC","payload":{"parameters":{"park":"甲"}}`, false)
	h.content = `{"input_status":"DEFINITION_ONLY","parameters":[]}`
	h.call("task", `"capability_type":"BASIC_RULE","payload":{"inputs":{}}`, false)
	if h.last() != app.OutcomeNotReady {
		t.Fatal(h.run.outcomes)
	}
	h.kind, h.content = "B2_METRIC", strings.Replace(v2Metric, `"DAY"`, `"FIXED"`, 1)
	h.call("execute", june, false)
	h.content, h.ready = v2Metric, "NOT_READY"
	h.call("execute", june, false)
	h.allowed = false
	h.call("execute", june, false)
	if len(h.dispatched) != 2 || h.last() != app.OutcomeDenied {
		t.Fatalf("dispatched %d outcomes %v", len(h.dispatched), h.run.outcomes)
	}
}

func v2Page(id, grain, coverage, cursor string) string {
	status, extra, next := "SUCCESS", "", "null"
	if cursor != "" {
		status, extra, next = "PARTIAL", `"partial_reason":"more",`, fmt.Sprintf("%q", cursor)
	}
	return fmt.Sprintf(`{"execution_id":%q,"status":%q,%s"result":{"rows":[{"subject":"urn:x:A"}],"row_count":1,"columns":["subject"],
"c2":{"config":{"k":"hidden-config"},"reads":[{"scope_ref":"hidden-scope"}],"has_more":%v,
"page":{"query_version":2,"grain":%q,"total":2,"coverage":%q,"query_digest":"hidden-digest","next_cursor":%s}}}}`,
		id, status, extra, cursor != "", grain, coverage, next)
}

func v2Query(body map[string]any) map[string]any {
	return body["payload"].(map[string]any)["query_ir"].(map[string]any)["query"].(map[string]any)
}

func TestV2CollectionKeepsCursorOnServer(t *testing.T) {
	h := newV2Host(t)
	cursor := "1." + strings.Repeat("a", 64)
	h.reply = func(n int, _ map[string]any) (int, string) {
		if n == 2 {
			return 200, v2Page("e2", "SUBJECT", "COMPLETE", "")
		}
		return 200, v2Page(fmt.Sprintf("e%d", n), "SUBJECT", "COMPLETE", cursor)
	}
	query := `"object_item":"urn:example:Factory","limit":1,"where":{"op":"AND","conditions":[
{"op":"TEST","property":"urn:example:area","operator":"eq","value":"华东"},
{"op":"EXISTS","name":"p1","path":["urn:example:produces"],"where":{"op":"TEST","property":"code","operator":"in","value":["P-1"]}}]}`
	out := h.call("execute_relational", query, true)
	for _, leak := range []string{cursor, "hidden-"} {
		if strings.Contains(out, leak) || strings.Contains(string(h.run.last), leak) {
			t.Fatalf("leaked %s", leak)
		}
	}
	if q := v2Query(h.dispatched[0]); q["query_version"] != float64(2) || q["operation"] != "LIST" || q["where"] == nil {
		t.Fatalf("query %v", q)
	}
	h.call("execute_relational", `"continue_from":"e1","limit":5`, false)
	h.call("execute_relational", `"continue_from":"e1"`, true)
	if q := v2Query(h.dispatched[1]); q["cursor"] != cursor || q["limit"] != float64(1) || q["where"] == nil {
		t.Fatalf("next page %v", q)
	}
	h.call("execute_relational", `"continue_from":"e2"`, false)
	h.call("execute_relational", query, true)
	h.config = 2
	h.call("execute_relational", `"continue_from":"e3"`, false)
	if len(h.dispatched) != 3 || h.last() != app.OutcomeConflict {
		t.Fatalf("stale page dispatched: %v", h.run.outcomes)
	}
	raw := json.RawMessage(v2Page("e1", "SUBJECT", "COMPLETE", cursor))
	if got := string(ProjectCollectionResponse(raw)); strings.Contains(got, cursor) || !strings.Contains(got, `"total":2`) {
		t.Fatal(got)
	}
}

func TestV2CollectionRejectsInvalidShapes(t *testing.T) {
	h := newV2Host(t)
	base := `"object_item":"urn:example:Factory",`
	for _, bad := range []string{
		`"object_item":"select * from t"`,
		base + `"cursor":"1.x"`,
		base + `"sql":"select 1"`,
		base + `"limit":101`,
		base + `"where":{"op":"TEST","property":"a","operator":"eq","value":1.5}`,
		base + `"where":{"op":"TEST","property":"a","operator":"gt","value":true}`,
		base + `"where":{"op":"EXISTS","path":["a","b","c"],"where":{"op":"EXISTS","path":["d","e"]}}`,
		base + `"where":{"op":"NOT_EXISTS","name":"n","path":["a"]}`,
		base + `"where":{"op":"OR","conditions":[{"op":"EXISTS","name":"n","path":["a"]}]}`,
		base + `"expand":{"path":["a"],"mode":"MATCHED","match":"n"}`,
		base + `"operation":"COUNT","descending":true`,
		base + `"select":[{"name":"subject","property":"a"}]`,
		base + `"select":[{"name":"x","property":"a","at":1}]`,
	} {
		h.call("execute_relational", bad, false)
	}
	if len(h.dispatched) != 0 {
		t.Fatal("invalid query dispatched")
	}
	h.reply = func(int, map[string]any) (int, string) {
		return 409, `{"error":{"code":"VERSION_INCOMPATIBLE","message":"x","retryable":false}}`
	}
	negated := base + `"where":{"op":"NOT_EXISTS","path":["a"]}`
	if out := h.call("execute_relational", negated, false); !strings.Contains(out, "coverage") || h.last() != app.OutcomeConflict {
		t.Fatal(out)
	}
	h.reply = func(int, map[string]any) (int, string) { return 200, v2Page("e9", "SUBJECT", "AUTHORIZED_ONLY", "") }
	if _, err := h.exec("execute_relational", negated); err == nil || h.run.failure == nil {
		t.Fatal("negation accepted without complete coverage")
	}
}

func TestToolOutcomesDistinguishCauses(t *testing.T) {
	h := newV2Host(t)
	if _, err := (&assetTool{kind: "cognitive_discover_assets", run: h.run}).Execute(context.Background(), json.RawMessage(`{"query":"x"}`)); err != nil || h.last() != app.OutcomeNoMatch {
		t.Fatal(h.run.outcomes, err)
	}
	for _, c := range []struct {
		status     int
		code, want string
	}{{403, "AUTHORIZATION_DENIED", "DENIED"}, {404, "ASSET_UNAVAILABLE", "UNAVAILABLE"}, {409, "VERSION_INCOMPATIBLE", "CONFLICT"},
		{400, "INVALID_REQUEST", "REJECTED"}, {422, "CAPABILITY_UNAVAILABLE", "NOT_READY"}} {
		h.reply = func(int, map[string]any) (int, string) {
			return c.status, fmt.Sprintf(`{"error":{"code":%q,"message":"x","retryable":false}}`, c.code)
		}
		h.call("execute_relational", `"object_item":"a"`, false)
		if h.last() != c.want {
			t.Fatalf("%s -> %s", c.code, h.last())
		}
	}
	for status, want := range map[int]string{403: "DENIED", 404: "UNAVAILABLE", 409: "CONFLICT", 503: "FAILURE"} {
		_, _ = h.run.refuseA4(outcomeContext, &abc.RemoteError{Status: status}, "x")
		if h.last() != want {
			t.Fatalf("%d -> %s", status, h.last())
		}
	}
}
