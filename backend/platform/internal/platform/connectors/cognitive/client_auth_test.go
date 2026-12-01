package cognitive

import (
	"context"
	"encoding/json"
	"errors"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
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

func TestCognitiveClientTreatsRedirectAsProviderFailure(t *testing.T) {
	var redirected atomic.Int32
	target := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
		redirected.Add(1)
		_, _ = w.Write([]byte(`{"status":"SUCCESS"}`))
	}))
	defer target.Close()

	for _, status := range []int{http.StatusFound, http.StatusTemporaryRedirect, http.StatusPermanentRedirect} {
		t.Run(http.StatusText(status), func(t *testing.T) {
			provider := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
				w.Header().Set("Location", target.URL)
				w.WriteHeader(status)
				_, _ = w.Write([]byte(`{"error":{"code":"AUTHORIZATION_DENIED"}}`))
			}))
			defer provider.Close()
			for _, transport := range []*http.Client{nil, provider.Client()} {
				client := &Client{
					BaseURL: provider.URL, ServiceToken: "fixture-token", SigningKey: []byte("fixture-key"), HTTP: transport,
				}
				result, err := client.Do(context.Background(), governance.Principal{}, http.MethodPost,
					"/internal/v1/service-executions", map[string]string{"input": "fixture"}, "fixture-invocation")
				var remote *RemoteError
				if result != nil || !errors.As(err, &remote) || remote.Status != status || remote.Body != "" {
					t.Fatalf("redirect result = %s, error = %#v; want HTTP %d without provider body", result, err, status)
				}
			}
		})
	}
	if got := redirected.Load(); got != 0 {
		t.Fatalf("sent %d requests to the redirect destination; want 0", got)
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

func TestCognitiveClientContractCaptureOptIn(t *testing.T) {
	capturePath := filepath.Join(t.TempDir(), "capture.jsonl")
	t.Setenv("COGNARA_CONTRACT_CAPTURE", capturePath)

	host := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
		_ = json.NewEncoder(w).Encode(map[string]any{"items": []any{}, "next_cursor": nil})
	}))
	defer host.Close()

	key := []byte("configured-key")
	p, _ := governance.DemoIdentity("demo-user")

	stubClient := &Client{BaseURL: host.URL, ServiceToken: "configured-token", SigningKey: key}
	if _, err := stubClient.Do(context.Background(), p, http.MethodPost, "/internal/v1/assets/discover", map[string]any{}, ""); err != nil {
		t.Fatal(err)
	}
	if _, err := os.Stat(capturePath); !errors.Is(err, os.ErrNotExist) {
		t.Fatalf("client without ContractCaptureProvider wrote capture file: %v", err)
	}

	realClient := &Client{
		BaseURL:                 host.URL,
		ServiceToken:            "configured-token",
		SigningKey:              key,
		ContractCaptureProvider: "de-fg-api",
	}
	if _, err := realClient.Do(context.Background(), p, http.MethodPost, "/internal/v1/assets/discover", map[string]any{}, ""); err != nil {
		t.Fatal(err)
	}
	raw, err := os.ReadFile(capturePath)
	if err != nil {
		t.Fatal(err)
	}
	lines := strings.Split(strings.TrimSpace(string(raw)), "\n")
	if len(lines) != 1 {
		t.Fatalf("captured %d lines, want 1: %s", len(lines), raw)
	}
	var rec map[string]any
	if err := json.Unmarshal([]byte(lines[0]), &rec); err != nil {
		t.Fatal(err)
	}
	if rec["provider"] != "de-fg-api" || rec["path"] != "/internal/v1/assets/discover" {
		t.Fatalf("unexpected capture record: %#v", rec)
	}
}
