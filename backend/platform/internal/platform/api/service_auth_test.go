package api

import (
	"context"
	"io"
	"net/http"
	"net/http/httptest"
	"strings"
	"sync/atomic"
	"testing"

	app "github.com/Tencent/WeKnora/internal/platform/applications"
)

func TestInternalServiceAuthRejectsMissingOrAmbiguousCredentialsBeforeStorage(t *testing.T) {
	routes := []string{
		"POST /internal/v1/identity/introspect", "POST /internal/v1/authorization/check",
		"POST /internal/v1/audit-events", "POST /internal/v1/usage-events",
		"GET /internal/v1/outbox-metrics", "GET /internal/v1/delivery-receipts/event-1",
	}
	cases := []struct {
		name, token string
		headers     []string
	}{
		{"unset", "", []string{"Bearer "}},
		{"whitespace-config", "  ", []string{"Bearer   "}},
		{"no-header", "configured-token", nil},
		{"wrong", "configured-token", []string{"Bearer another-token"}},
		{"duplicate-valid-first", "configured-token", []string{"Bearer configured-token", "Bearer another-token"}},
		{"duplicate-valid-last", "configured-token", []string{"Bearer another-token", "Bearer configured-token"}},
	}
	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			// A nil Store deliberately proves rejection precedes any storage access.
			s := &Server{ServiceToken: tc.token}
			for _, route := range routes {
				method, path, _ := strings.Cut(route, " ")
				r := httptest.NewRequest(method, path, strings.NewReader("malformed-body"))
				for _, v := range tc.headers {
					r.Header.Add("Authorization", v)
				}
				w := httptest.NewRecorder()
				s.InternalHandler().ServeHTTP(w, r)
				if w.Code != http.StatusUnauthorized || !strings.Contains(w.Body.String(), "AUTHENTICATION_REQUIRED") {
					t.Fatalf("%s: status=%d body=%s", route, w.Code, w.Body.String())
				}
				if strings.Contains(w.Body.String(), "configured-token") || strings.Contains(w.Body.String(), "another-token") {
					t.Fatal("authentication response disclosed credentials")
				}
			}
		})
	}
}

func TestServiceTraceTrustRequiresConfiguredSingleCredential(t *testing.T) {
	for _, tc := range []struct {
		name, token string
		headers     []string
		trusted     bool
	}{
		{"unset", "", []string{"Bearer "}, false},
		{"blank", " ", []string{"Bearer  "}, false},
		{"wrong", "token", []string{"Bearer wrong"}, false},
		{"duplicate", "token", []string{"Bearer token", "Bearer wrong"}, false},
		{"valid", "token", []string{"Bearer token"}, true},
	} {
		t.Run(tc.name, func(t *testing.T) {
			s := &Server{ServiceToken: tc.token}
			r := httptest.NewRequest("GET", "/internal/v1/outbox-metrics", nil)
			for _, v := range tc.headers {
				r.Header.Add("Authorization", v)
			}
			r.Header.Set("X-Request-ID", "caller-controlled-id")
			w := httptest.NewRecorder()
			s.trace(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
				if requestID(r) != w.Header().Get("X-Request-ID") {
					t.Fatal("trace context mismatch")
				}
			})).ServeHTTP(w, r)
			if (w.Header().Get("X-Request-ID") == "caller-controlled-id") != tc.trusted {
				t.Fatal("invalid trace trust")
			}
		})
	}
}

func TestOutboxSendAndProbeRejectUnconfiguredServiceAuthBeforeHTTP(t *testing.T) {
	var calls atomic.Int32
	peer := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		calls.Add(1)
		io.WriteString(w, `{"receipt_status":"PRESENT"}`)
	}))
	defer peer.Close()
	for _, token := range []string{"", "  "} {
		s := &Server{ServiceToken: token, PlatformURL: peer.URL}
		deliver := s.outboxDeliverer(context.Background())
		if deliver == nil {
			t.Fatal("configured peer must retain a failing deliverer, not local success")
		}
		if ok, err := deliver(app.OutboxEntry{}, app.Event{ID: "original-event"}); ok || err == nil {
			t.Fatal("missing credential accepted")
		}
		if ok, err := s.probePeerReceipt(context.Background(), peer.URL, "original-event"); ok || err == nil {
			t.Fatal("missing probe credential accepted")
		}
	}
	if calls.Load() != 0 {
		t.Fatal("unconfigured credentials reached peer")
	}
}
