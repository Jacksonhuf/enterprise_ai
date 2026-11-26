package cognitive

import (
	"context"
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"strings"
	"sync/atomic"
	"testing"

	"github.com/Tencent/WeKnora/internal/platform/governance"
)

func TestCognitiveClientRejectsMissingCredentialsBeforeHTTP(t *testing.T) {
	var calls atomic.Int32
	host := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) { calls.Add(1); w.Write([]byte(`{}`)) }))
	defer host.Close()
	for _, tc := range []struct {
		name, token string
		key         []byte
	}{
		{"both-missing", "", nil},
		{"token-missing", "", []byte("configured-key")},
		{"token-blank", "  ", []byte("configured-key")},
		{"key-nil", "private-service-token", nil},
		{"key-empty", "private-service-token", []byte{}},
	} {
		t.Run(tc.name, func(t *testing.T) {
			c := &Client{BaseURL: host.URL, ServiceToken: tc.token, SigningKey: tc.key}
			out, err := c.Do(context.Background(), governance.Principal{}, "POST", "/internal/v1/service-executions", map[string]string{"secret-field": "secret-value"}, "original-key")
			if err == nil || out != nil {
				t.Fatal("unconfigured authentication did not reject request")
			}
			for _, secret := range []string{"private-service-token", "configured-key", "secret-value"} {
				if strings.Contains(err.Error(), secret) {
					t.Fatal("configuration error disclosed credentials or request data")
				}
			}
		})
	}
	if calls.Load() != 0 {
		t.Fatal("invalid authentication made network calls")
	}
}

func TestConfiguredCognitiveClientPreservesDelegationAndServiceAuth(t *testing.T) {
	key := []byte("configured-key")
	p, _ := governance.DemoIdentity("demo-user")
	p.ApplicationID, p.ReleaseID, p.TurnID, p.Purpose = "app-1", "release-1", "turn-1", "service_invoke"
	var calls atomic.Int32
	host := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		calls.Add(1)
		got, err := governance.Verify(r.Header.Get("X-Delegation-Token"), key)
		if err != nil || got.UserID != p.UserID || got.ApplicationID != p.ApplicationID || got.ReleaseID != p.ReleaseID || got.TurnID != p.TurnID || got.Purpose != p.Purpose {
			t.Error("delegated identity binding changed")
		}
		if r.Header.Get("Authorization") != "Bearer configured-token" || r.Header.Get("Idempotency-Key") != "original-key" {
			t.Error("service authentication/idempotency changed")
		}
		json.NewEncoder(w).Encode(map[string]string{"status": "SUCCESS"})
	}))
	defer host.Close()
	c := &Client{BaseURL: host.URL, ServiceToken: "configured-token", SigningKey: key}
	if _, err := c.Do(context.Background(), p, "POST", "/internal/v1/service-executions", map[string]any{}, "original-key"); err != nil {
		t.Fatal(err)
	}
	if calls.Load() != 1 {
		t.Fatal("unexpected network attempt count")
	}
}
