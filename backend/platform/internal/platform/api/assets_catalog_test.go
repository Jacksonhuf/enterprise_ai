package api_test

import (
	"fmt"
	"net/http"
	"net/http/httptest"
	"testing"

	app "github.com/Tencent/WeKnora/internal/platform/applications"
)

func TestAssetSelectorABCCatalogMode(t *testing.T) {
	a4 := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.Header.Get("Authorization") != "Bearer demo-engineer" {
			w.WriteHeader(http.StatusUnauthorized)
			return
		}
		fmt.Fprint(w, `{"items":[{"asset_id":"abc-only","kind":"B1_MODEL","name":"ABC目录资产","status":"EFFECTIVE","lifecycle_revision":1}],"next_after":null}`)
	}))
	defer a4.Close()
	f := setup(t)
	f.server.CatalogMode = "abc"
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

func TestAssetSelectorDefaultsToA4WithoutCatalogModeOverride(t *testing.T) {
	a4 := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path != "/api/a4/assets" {
			t.Fatal(r.URL.Path)
		}
		fmt.Fprint(w, `{"items":[{"asset_id":"default-a4","kind":"B1_MODEL","name":"默认 A4 资产"}],"next_after":null}`)
	}))
	defer a4.Close()
	f := setup(t)
	t.Setenv("FG_CATALOG_MODE", "")
	f.server.CatalogMode = ""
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
			f.server.CatalogMode = "abc"
			f.server.ABCBaseURL = a4.URL
			f.request("demo-engineer", "GET", "/api/v1/cognitive/selectors/assets?limit=5", nil, status)
			f.request("demo-engineer", "GET", "/api/v1/cognitive/selectors/assets/chip-gap-metric/context", nil, status)
			f.request("demo-engineer", "GET", "/api/v1/cognitive/selectors/assets?cursor=de:1", nil, 400)
		})
	}
}

func TestAssetSelectorABCContext(t *testing.T) {
	a4 := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.Header.Get("Authorization") != "Bearer demo-engineer" {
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
	f.server.CatalogMode = "abc"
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

func TestAssetSelectorContextFallsBackDE(t *testing.T) {
	f := setup(t)
	out := decode(t, f.request("demo-engineer", "GET", "/api/v1/cognitive/selectors/assets/chip-gap-metric/context?level=EXECUTION_CONTEXT", nil, 200))
	if len(out["items"].([]any)) != 1 {
		t.Fatal(out)
	}
}

func TestAssetSelectorInvalidCatalogModeFailsClosed(t *testing.T) {
	f := setup(t)
	f.server.CatalogMode = "unexpected"
	f.request("demo-engineer", "GET", "/api/v1/cognitive/selectors/assets?limit=5", nil, 503)
	f.request("demo-engineer", "GET", "/api/v1/cognitive/selectors/assets/chip-gap-metric/context", nil, 503)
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
	if out["catalog_source"] != "DE_BRIDGE" {
		t.Fatal(out)
	}
	obs := out["observability"].(map[string]any)
	if obs["catalog_source"] != "DE_BRIDGE" {
		t.Fatal(obs)
	}
	if _, ok := obs["cognitive_url"]; !ok {
		t.Fatal(obs)
	}
}
