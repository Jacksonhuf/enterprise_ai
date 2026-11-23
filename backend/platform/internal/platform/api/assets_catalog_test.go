package api_test

import (
	"fmt"
	"net/http"
	"net/http/httptest"
	"testing"
)

func TestAssetSelectorABCCatalogMode(t *testing.T) {
	a4 := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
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

func TestAssetSelectorABCFallsBackToDE(t *testing.T) {
	a4 := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
		w.WriteHeader(http.StatusServiceUnavailable)
		_, _ = w.Write([]byte(`{"error":{"code":"UNAVAILABLE"}}`))
	}))
	defer a4.Close()
	f := setup(t)
	f.server.CatalogMode = "abc"
	f.server.ABCBaseURL = a4.URL
	out := decode(t, f.request("demo-engineer", "GET", "/api/v1/cognitive/selectors/assets?limit=5", nil, 200))
	if out["catalog_source"] != "DE_BRIDGE" {
		t.Fatal(out)
	}
	if len(out["items"].([]any)) < 1 {
		t.Fatal(out)
	}
}

func TestAssetSelectorABCContext(t *testing.T) {
	a4 := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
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