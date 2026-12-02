package api_test

import (
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
)

func TestABCAuthoringForwardsOntologyContracts(t *testing.T) {
	f := setup(t)
	var paths []string
	upstream := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.Method != http.MethodPost {
			t.Errorf("method = %s; want POST", r.Method)
		}
		if got := r.Header.Get("Authorization"); got != "Bearer demo-engineer" {
			t.Errorf("authorization = %q", got)
		}
		if got := r.Header.Get("Content-Type"); got != "application/json" {
			t.Errorf("content type = %q", got)
		}
		body, err := io.ReadAll(r.Body)
		if err != nil {
			t.Error(err)
		}
		var payload map[string]any
		if err := json.Unmarshal(body, &payload); err != nil || payload["marker"] != "browser-contract" {
			t.Errorf("body = %s, err = %v", body, err)
		}
		paths = append(paths, r.URL.Path)
		w.Header().Set("Cache-Control", "no-store")
		fmt.Fprintf(w, `{"path":%q}`, r.URL.Path)
	}))
	defer upstream.Close()
	f.server.ABCBaseURL = upstream.URL

	routes := map[string]string{
		"/api/v1/cognitive/authoring/assets":             "/api/a1/assets",
		"/api/v1/cognitive/authoring/model-imports":      "/api/b1/model-imports",
		"/api/v1/cognitive/authoring/version-browser":    "/api/b1/version-browser",
		"/api/v1/cognitive/authoring/model-versions":     "/api/b1/model-versions",
		"/api/v1/cognitive/authoring/version-references": "/api/b1/version-references",
		"/api/v1/cognitive/authoring/version-graph":      "/api/b1/version-graph",
		"/api/v1/cognitive/authoring/model-discovery":    "/api/b1/model-discovery",
		"/api/v1/cognitive/authoring/version-comparison": "/api/b1/version-comparison",
	}
	for route, target := range routes {
		response := decode(t, f.request("demo-engineer", http.MethodPost, route,
			map[string]string{"marker": "browser-contract"}, http.StatusOK))
		if response["path"] != target {
			t.Errorf("%s forwarded to %v; want %s", route, response["path"], target)
		}
	}
	if len(paths) != len(routes) {
		t.Errorf("forwarded %d routes; want %d", len(paths), len(routes))
	}
}

func TestABCAuthoringRejectsUserBeforeUpstream(t *testing.T) {
	f := setup(t)
	called := false
	upstream := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
		called = true
		fmt.Fprint(w, `{}`)
	}))
	defer upstream.Close()
	f.server.ABCBaseURL = upstream.URL

	f.request("demo-user", http.MethodPost, "/api/v1/cognitive/authoring/model-discovery",
		map[string]string{"query": ""}, http.StatusForbidden)
	if called {
		t.Fatal("A/B upstream was called for a user without build permission")
	}
}

func TestABCAuthoringUnavailableAndValidationErrors(t *testing.T) {
	f := setup(t)
	f.server.ABCBaseURL = ""
	f.request("demo-engineer", http.MethodPost, "/api/v1/cognitive/authoring/model-versions",
		map[string]string{"domain": "supply", "model": "ontology"}, http.StatusServiceUnavailable)

	upstream := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
		w.Header().Set("Content-Type", "application/json")
		w.WriteHeader(http.StatusUnprocessableEntity)
		fmt.Fprint(w, `{"error":{"code":"VALIDATION_FAILED"},"validation":[{"stage":2,"status":"FAILED"}]}`)
	}))
	defer upstream.Close()
	f.server.ABCBaseURL = upstream.URL
	response := decode(t, f.request("demo-engineer", http.MethodPost,
		"/api/v1/cognitive/authoring/version-browser",
		map[string]string{"domain": "supply", "model": "ontology", "version": "1.0"},
		http.StatusUnprocessableEntity))
	if response["error"].(map[string]any)["code"] != "VALIDATION_FAILED" {
		t.Fatal(response)
	}

	invalid := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
		fmt.Fprint(w, "not-json")
	}))
	defer invalid.Close()
	f.server.ABCBaseURL = invalid.URL
	body := f.request("demo-engineer", http.MethodPost, "/api/v1/cognitive/authoring/version-browser",
		map[string]string{"domain": "supply", "model": "ontology", "version": "1.0"},
		http.StatusServiceUnavailable)
	if !strings.Contains(string(body), "A1/B1") {
		t.Fatalf("unexpected unavailable body: %s", body)
	}
}
