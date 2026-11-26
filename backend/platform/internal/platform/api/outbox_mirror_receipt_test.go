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

func TestOutboxMirrorRequiresOriginalEventReceipt(t *testing.T) {
	valid := `{"event_id":"original-event","receipt_status":"ACCEPTED"}`
	for _, tc := range []struct {
		name     string
		status   int
		body     string
		accepted bool
	}{
		{"accepted", 200, valid, true},
		{"duplicate", 200, `{"event_id":"original-event","receipt_status":"DUPLICATE"}`, true},
		{"reordered-whitespace", 200, " \n{\"receipt_status\":\"ACCEPTED\",\"event_id\":\"original-event\"}\n", true},
		{"foreign-id", 200, `{"event_id":"another-event","receipt_status":"ACCEPTED"}`, false},
		{"missing-id", 200, `{"receipt_status":"ACCEPTED"}`, false},
		{"empty-id", 200, `{"event_id":"","receipt_status":"ACCEPTED"}`, false},
		{"null-id", 200, `{"event_id":null,"receipt_status":"ACCEPTED"}`, false},
		{"number-id", 200, `{"event_id":1,"receipt_status":"ACCEPTED"}`, false},
		{"missing-status", 200, `{"event_id":"original-event"}`, false},
		{"null-status", 200, `{"event_id":"original-event","receipt_status":null}`, false},
		{"number-status", 200, `{"event_id":"original-event","receipt_status":1}`, false},
		{"unknown-status", 200, `{"event_id":"original-event","receipt_status":"PENDING"}`, false},
		{"wrong-case", 200, `{"event_id":"original-event","receipt_status":"accepted"}`, false},
		{"extra-field", 200, `{"event_id":"original-event","receipt_status":"ACCEPTED","extra":"private-body-secret"}`, false},
		{"duplicate-id", 200, `{"event_id":"foreign","event_id":"original-event","receipt_status":"ACCEPTED"}`, false},
		{"duplicate-identical-id", 200, `{"event_id":"original-event","event_id":"original-event","receipt_status":"ACCEPTED"}`, false},
		{"duplicate-status", 200, `{"event_id":"original-event","receipt_status":"PENDING","receipt_status":"ACCEPTED"}`, false},
		{"multiple-values", 200, valid + `{}`, false},
		{"trailing-garbage", 200, valid + `private-body-secret`, false},
		{"empty", 200, "", false},
		{"array", 200, "[" + valid + "]", false},
		{"null", 200, "null", false},
		{"malformed", 200, `{"event_id":`, false},
		{"created", 201, valid, false},
		{"queued", 202, valid, false},
		{"no-content", 204, "", false},
		{"server-error", 500, "private-body-secret", false},
		{"exact-size-limit", 200, valid + strings.Repeat(" ", (1<<20)-len(valid)), true},
		{"over-size-limit", 200, valid + strings.Repeat(" ", (1<<20)-len(valid)+1), false},
		{"truncated-valid-prefix", 200, valid + strings.Repeat(" ", (1<<20)-len(valid)) + "x", false},
	} {
		t.Run(tc.name, func(t *testing.T) {
			peer := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
				if r.Header.Get("Idempotency-Key") != "original-event" || r.Header.Get("Authorization") != "Bearer fixture-service" {
					t.Error("outbound identity changed")
				}
				w.WriteHeader(tc.status)
				io.WriteString(w, tc.body)
			}))
			defer peer.Close()
			s := &Server{PlatformURL: peer.URL, ServiceToken: "fixture-service"}
			ok, err := s.outboxDeliverer(context.Background())(app.OutboxEntry{}, app.Event{ID: "original-event", TenantID: "42"})
			if ok != tc.accepted || (err == nil) != tc.accepted {
				t.Fatalf("receipt acceptance=%v err=%v", ok, err)
			}
			if err != nil && strings.Contains(err.Error(), "private-body-secret") {
				t.Fatal("receipt error disclosed peer content")
			}
		})
	}
}

func TestOutboxMirrorDoesNotFollowReceiptRedirect(t *testing.T) {
	var redirected atomic.Int32
	target := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		redirected.Add(1)
		io.WriteString(w, `{"event_id":"original-event","receipt_status":"ACCEPTED"}`)
	}))
	defer target.Close()
	peer := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		http.Redirect(w, r, target.URL, http.StatusTemporaryRedirect)
	}))
	defer peer.Close()
	s := &Server{PlatformURL: peer.URL, ServiceToken: "fixture-service"}
	if ok, err := s.outboxDeliverer(context.Background())(app.OutboxEntry{}, app.Event{ID: "original-event", TenantID: "42"}); ok || err == nil {
		t.Fatal("redirect became delivery success")
	}
	if redirected.Load() != 0 {
		t.Fatal("service request followed the redirect")
	}
}
