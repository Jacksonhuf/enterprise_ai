package api

import (
	"net/http/httptest"
	"strings"
	"testing"
)

func TestBrowserDemoIdentityDisabledByDefaultBeforeStorage(t *testing.T) {
	s := &Server{ServiceToken: "configured-service-token", SigningKey: []byte("configured-key")}
	h := s.Handler()
	routes := []string{
		"GET /api/v1/cognitive/me", "GET /api/v1/cognitive/apps",
		"POST /api/v1/cognitive/apps", "GET /api/v1/cognitive/governance/users",
		"GET /api/v1/sessions", "POST /api/v1/agent-chat/session-1",
		"POST /api/v1/sessions/session-1/recover", "GET /api/v1/cognitive/settings/public",
	}
	for _, identity := range []string{"demo-user", "demo-engineer", "demo-admin", "demo-outsider"} {
		t.Run(identity, func(t *testing.T) {
			for _, route := range routes {
				method, path, _ := strings.Cut(route, " ")
				r := httptest.NewRequest(method, path, strings.NewReader("invalid-body"))
				r.Header.Set("Authorization", "Bearer "+identity)
				w := httptest.NewRecorder()
				h.ServeHTTP(w, r)
				if w.Code != 401 || !strings.Contains(w.Body.String(), "AUTHENTICATION_REQUIRED") {
					t.Fatalf("%s: %d %s", route, w.Code, w.Body.String())
				}
			}
		})
	}
	// The nil Store proves every route rejects before persistence or body parsing.
}

func TestExplicitDemoIdentityRequiresSingleBearerCredential(t *testing.T) {
	s := &Server{AllowDemoIdentities: true}
	h := s.Handler()
	for _, tc := range []struct {
		name   string
		values []string
	}{
		{"absent", nil}, {"raw-demo", []string{"demo-admin"}},
		{"basic", []string{"Basic demo-admin"}}, {"wrong-case", []string{"bearer demo-admin"}},
		{"empty", []string{"Bearer "}}, {"unknown", []string{"Bearer unknown"}},
		{"duplicate-first", []string{"Bearer demo-admin", "Bearer unknown"}},
		{"duplicate-last", []string{"Bearer unknown", "Bearer demo-admin"}},
		{"duplicate-same", []string{"Bearer demo-admin", "Bearer demo-admin"}},
	} {
		t.Run(tc.name, func(t *testing.T) {
			r := httptest.NewRequest("GET", "/api/v1/cognitive/me", nil)
			for _, value := range tc.values {
				r.Header.Add("Authorization", value)
			}
			w := httptest.NewRecorder()
			h.ServeHTTP(w, r)
			if w.Code != 401 {
				t.Fatalf("credential accepted: %d", w.Code)
			}
		})
	}
}
