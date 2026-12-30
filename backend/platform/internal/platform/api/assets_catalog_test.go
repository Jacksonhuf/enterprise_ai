package api_test

import (
	"fmt"
	"io"
	"net/http"
	"net/http/httptest"
	"strings"
	"sync/atomic"
	"testing"

	app "github.com/Tencent/WeKnora/internal/platform/applications"
	"github.com/Tencent/WeKnora/internal/platform/governance"
)

func TestAssetSelectorABCCatalogMode(t *testing.T) {
	a4 := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.Header.Get("Authorization") != "Bearer fixture-service" ||
			r.Header.Get("X-Delegation-Token") == "" {
			w.WriteHeader(http.StatusUnauthorized)
			return
		}
		fmt.Fprint(w, `{"items":[{"asset_id":"abc-only","kind":"B1_MODEL","name":"ABC目录资产","status":"EFFECTIVE","lifecycle_revision":1}],"next_after":null}`)
	}))
	defer a4.Close()
	f := setup(t)
	f.server.ABCBaseURL = a4.URL
	out := decode(t, f.request("demo-engineer", "GET", "/api/v1/cognitive/selectors/assets?limit=5", nil, 200))
	if out["catalog_source"] != "ABC_A4" {
		t.Fatal(out)
	}
	items := out["items"].([]any)
	if len(items) != 1 || items[0].(map[string]any)["asset_id"] != "abc-only" {
		t.Fatal(out)
	}
}

func TestAssetSelectorUsesA4ByDefault(t *testing.T) {
	a4 := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path != "/api/a4/assets" {
			t.Fatal(r.URL.Path)
		}
		fmt.Fprint(w, `{"items":[{"asset_id":"default-a4","kind":"B1_MODEL","name":"默认 A4 资产"}],"next_after":null}`)
	}))
	defer a4.Close()
	f := setup(t)
	f.server.ABCBaseURL = a4.URL
	out := decode(t, f.request("demo-engineer", "GET", "/api/v1/cognitive/selectors/assets?limit=5", nil, 200))
	if out["catalog_source"] != "ABC_A4" {
		t.Fatal(out)
	}
}

func TestAssetSelectorABCDoesNotFallBackToDE(t *testing.T) {
	for _, status := range []int{401, 403, 404, 409, 413, 503} {
		t.Run(fmt.Sprint(status), func(t *testing.T) {
			a4 := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
				w.WriteHeader(status)
			}))
			defer a4.Close()
			f := setup(t)
			f.server.ABCBaseURL = a4.URL
			f.request("demo-engineer", "GET", "/api/v1/cognitive/selectors/assets?limit=5", nil, status)
			f.request("demo-engineer", "GET", "/api/v1/cognitive/selectors/assets/chip-gap-metric/context", nil, status)
			f.request("demo-engineer", "GET", "/api/v1/cognitive/selectors/assets?cursor=de:1", nil, 400)
		})
	}
}

func TestAssetSelectorABCContext(t *testing.T) {
	a4 := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.Header.Get("Authorization") != "Bearer fixture-service" ||
			r.Header.Get("X-Delegation-Token") == "" {
			w.WriteHeader(http.StatusUnauthorized)
			return
		}
		if r.URL.Path != "/api/a4/assets/abc-only/context" {
			t.Fatal(r.URL.Path)
		}
		fmt.Fprint(w, `{"level":"EXECUTION_CONTEXT","asset":{"asset_id":"abc-only","version":{"package_version":"2.0.0"}},"execution":{"status":"NOT_READY","references":null}}`)
	}))
	defer a4.Close()
	f := setup(t)
	f.server.ABCBaseURL = a4.URL
	out := decode(t, f.request("demo-engineer", "GET", "/api/v1/cognitive/selectors/assets/abc-only/context?level=EXECUTION_CONTEXT", nil, 200))
	if out["execution_readiness"] != "NOT_READY" {
		t.Fatal(out)
	}
	items := out["items"].([]any)
	if items[0].(map[string]any)["execution_status"] != "NOT_READY" {
		t.Fatal(out)
	}
}

func TestAssetSelectorUsesAuthKitCookiePrincipalAndServiceDelegation(t *testing.T) {
	key := []byte("test-key-not-production")
	var a4Calls atomic.Int32
	a4 := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		a4Calls.Add(1)
		if got := r.Header.Get("Authorization"); got != "Bearer fixture-service" {
			t.Errorf("A/B/C authorization = %q, want service token", got)
			w.WriteHeader(http.StatusUnauthorized)
			return
		}
		delegated, err := governance.Verify(r.Header.Get("X-Delegation-Token"), key)
		if err != nil {
			t.Errorf("verify delegation: %v", err)
			w.WriteHeader(http.StatusUnauthorized)
			return
		}
		if delegated.UserID != "authkit-engineer" || delegated.TenantID != "42" ||
			delegated.Role != "engineer" || delegated.Purpose != "application_configuration" {
			t.Errorf("unexpected delegated principal: %+v", delegated)
			w.WriteHeader(http.StatusForbidden)
			return
		}
		switch r.URL.Path {
		case "/api/a4/assets":
			fmt.Fprint(w, `{"items":[{"asset_id":"authkit-asset","kind":"B1_MODEL","name":"AuthKit 资产","status":"EFFECTIVE","lifecycle_revision":1}],"next_after":null}`)
		case "/api/a4/assets/authkit-asset/context":
			fmt.Fprint(w, `{"level":"EXECUTION_CONTEXT","asset":{"asset_id":"authkit-asset","version":{"package_version":"1.0.0"}},"execution":{"status":"COMPATIBLE","references":[]}}`)
		default:
			http.NotFound(w, r)
		}
	}))
	defer a4.Close()

	f := setup(t)
	f.server.ResolveBrowserIdentity = func(r *http.Request) (governance.Principal, error) {
		cookie, err := r.Cookie("cognara_session")
		if err != nil || cookie.Value != "valid-authkit-session" {
			return governance.Principal{}, fmt.Errorf("AuthKit session unavailable")
		}
		return governance.Principal{
			UserID: "authkit-engineer", TenantID: "42", Name: "AuthKit Engineer",
			Role: "engineer", Scope: "east", Groups: []string{"all-users"},
			Audience: "cognitive-business",
		}, nil
	}
	f.server.ABCBaseURL = a4.URL

	assets := decode(t, f.requestHeaders("GET", "/api/v1/cognitive/selectors/assets?limit=5", map[string]string{
		"Cookie": "cognara_session=valid-authkit-session",
	}, 200))
	items := assets["items"].([]any)
	if assets["catalog_source"] != "ABC_A4" || len(items) != 1 ||
		items[0].(map[string]any)["asset_id"] != "authkit-asset" {
		t.Fatalf("unexpected A4 assets response: %v", assets)
	}

	ctx := decode(t, f.requestHeaders("GET", "/api/v1/cognitive/selectors/assets/authkit-asset/context?level=EXECUTION_CONTEXT", map[string]string{
		"Cookie":        "cognara_session=valid-authkit-session",
		"Authorization": "Bearer browser-origin-only",
	}, 200))
	if ctx["execution_readiness"] != "READY" {
		t.Fatalf("unexpected A4 context response: %v", ctx)
	}

	before := a4Calls.Load()
	f.requestHeaders("GET", "/api/v1/cognitive/selectors/assets?limit=5", nil, 401)
	if got := a4Calls.Load(); got != before {
		t.Fatalf("unauthenticated selector reached A/B/C: calls %d -> %d", before, got)
	}
}

func TestAssetSelectorForwardsP2CatalogFilters(t *testing.T) {
	var got string
	a4 := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		got = r.URL.RawQuery
		fmt.Fprint(w, `{"items":[{"asset_id":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","kind":"B2_TERM","name":"库存","status":"EFFECTIVE","domains":["supply-chain"],"tags":["supply-chain-p2"],"lifecycle_revision":2}],"next_after":null}`)
	}))
	defer a4.Close()
	f := setup(t)
	f.server.ABCBaseURL = a4.URL
	out := decode(t, f.request("demo-admin", "GET", "/api/v1/cognitive/selectors/assets?limit=10&domain_ref=supply-chain&tag=supply-chain-p2&view=GOVERNANCE", nil, 200))
	if !strings.Contains(got, "domain=supply-chain") || !strings.Contains(got, "tag=supply-chain-p2") || !strings.Contains(got, "view=GOVERNANCE") || !strings.Contains(got, "limit=10") {
		t.Fatalf("A4 query = %q", got)
	}
	items := out["items"].([]any)
	if len(items) != 1 || items[0].(map[string]any)["domains"].([]any)[0] != "supply-chain" {
		t.Fatalf("catalog item lost domains: %v", out)
	}
	f.request("demo-engineer", "GET", "/api/v1/cognitive/selectors/assets?limit=10&view=GOVERNANCE", nil, 403)
	f.request("demo-admin", "GET", "/api/v1/cognitive/selectors/assets?limit=10&tag=bad tag", nil, 400)
}

func TestAssetSelectorContextFailsClosedWithoutA4(t *testing.T) {
	f := setup(t)
	f.server.ABCBaseURL = ""
	t.Setenv("ABC_BASE_URL", "")
	f.request("demo-engineer", "GET", "/api/v1/cognitive/selectors/assets/chip-gap-metric/context?level=EXECUTION_CONTEXT", nil, 503)
}

func (f *fixture) requestHeaders(method, path string, headers map[string]string, want int) []byte {
	f.t.Helper()
	req, err := http.NewRequest(method, f.host.URL+path, nil)
	if err != nil {
		f.t.Fatal(err)
	}
	for name, value := range headers {
		req.Header.Set(name, value)
	}
	resp, err := http.DefaultClient.Do(req)
	if err != nil {
		f.t.Fatal(err)
	}
	defer resp.Body.Close()
	out, err := io.ReadAll(resp.Body)
	if err != nil {
		f.t.Fatal(err)
	}
	if resp.StatusCode != want {
		f.t.Fatalf("%s %s: status%d want%d: %s", method, path, resp.StatusCode, want, out)
	}
	return out
}

func TestToolOnlyReleaseSupportsRuntimeA4Discovery(t *testing.T) {
	f := setup(t)
	const application = "channel-replenishment"
	if err := f.store.UpdateOperational(func(st *app.State) error {
		a := st.Apps[application]
		a.Draft.CapabilityRefs = app.CapabilityRefs{
			ToolNames: []string{"cognitive_discover_assets", "cognitive_execute_relational"},
		}
		st.Apps[application] = a
		return nil
	}); err != nil {
		t.Fatal(err)
	}
	revision := f.store.ReadOperational().Apps[application].Revision
	out := decode(t, f.request("demo-engineer", "POST", "/api/v1/cognitive/apps/"+application+"/release-checks", map[string]any{
		"expected_draft_revision": revision,
	}, 200))
	if out["status"] != "PASS" || out["check_id"] == nil {
		t.Fatalf("tool-only release check failed: %v", out)
	}
}

func TestRuntimeStatusCatalogSource(t *testing.T) {
	f := setup(t)
	out := decode(t, f.request("demo-user", "GET", "/api/v1/cognitive/runtime-status", nil, 200))
	if out["catalog_source"] != "ABC_A4" {
		t.Fatal(out)
	}
	obs := out["observability"].(map[string]any)
	if obs["catalog_source"] != "ABC_A4" {
		t.Fatal(obs)
	}
	if _, ok := obs["cognitive_url"]; !ok {
		t.Fatal(obs)
	}
}
