package api

import (
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"testing"
)

func TestWithOptionalWebDirServesSPAAndKeepsAPI(t *testing.T) {
	t.Parallel()
	dir := t.TempDir()
	if err := os.WriteFile(filepath.Join(dir, "index.html"), []byte("<html>cognara</html>"), 0o644); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(filepath.Join(dir, "brand.txt"), []byte("mark"), 0o644); err != nil {
		t.Fatal(err)
	}
	api := http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "application/json")
		_, _ = w.Write([]byte(`{"ok":true}`))
	})
	handler := (&Server{WebDir: dir}).withOptionalWebDir(api)

	apiResp := httptest.NewRecorder()
	handler.ServeHTTP(apiResp, httptest.NewRequest(http.MethodGet, "/health", nil))
	if apiResp.Code != 200 || apiResp.Body.String() != `{"ok":true}` {
		t.Fatalf("health should stay on API: code=%d body=%q", apiResp.Code, apiResp.Body.String())
	}

	fileResp := httptest.NewRecorder()
	handler.ServeHTTP(fileResp, httptest.NewRequest(http.MethodGet, "/brand.txt", nil))
	if fileResp.Code != 200 || fileResp.Body.String() != "mark" {
		t.Fatalf("static file: code=%d body=%q", fileResp.Code, fileResp.Body.String())
	}

	spaResp := httptest.NewRecorder()
	handler.ServeHTTP(spaResp, httptest.NewRequest(http.MethodGet, "/login", nil))
	if spaResp.Code != 200 || spaResp.Body.String() != "<html>cognara</html>" {
		t.Fatalf("SPA fallback: code=%d body=%q", spaResp.Code, spaResp.Body.String())
	}

	if err := os.Mkdir(filepath.Join(dir, "assets"), 0o755); err != nil {
		t.Fatal(err)
	}
	for _, route := range []string{"/assets", "/assets/", "/assets/terms"} {
		resp := httptest.NewRecorder()
		handler.ServeHTTP(resp, httptest.NewRequest(http.MethodGet, route, nil))
		if resp.Code != 200 || resp.Body.String() != "<html>cognara</html>" {
			t.Fatalf("%s should serve the SPA: code=%d body=%q", route, resp.Code, resp.Body.String())
		}
	}
}

func TestWithOptionalWebDirDisabled(t *testing.T) {
	t.Parallel()
	api := http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		_, _ = w.Write([]byte("api"))
	})
	handler := (&Server{}).withOptionalWebDir(api)
	resp := httptest.NewRecorder()
	handler.ServeHTTP(resp, httptest.NewRequest(http.MethodGet, "/login", nil))
	if resp.Body.String() != "api" {
		t.Fatalf("expected API passthrough, got %q", resp.Body.String())
	}
}
