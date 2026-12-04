package api_test

import (
	"bytes"
	"crypto/hmac"
	"crypto/sha256"
	"encoding/base64"
	"encoding/json"
	"io"
	"net/http"
	"strings"
	"testing"
	"time"

	"github.com/Tencent/WeKnora/internal/platform/governance"
)

func TestInternalEventIngressRejectsInvalidServiceAuthWithoutWrites(t *testing.T) {
	for _, tc := range []struct {
		name, configured string
		headers          []string
	}{
		{"unset", "", []string{"Bearer "}},
		{"blank", "  ", []string{"Bearer   "}},
		{"absent", "configured-token", nil},
		{"wrong", "configured-token", []string{"Bearer another-token"}},
		{"duplicate", "configured-token", []string{"Bearer configured-token", "Bearer another-token"}},
	} {
		t.Run(tc.name, func(t *testing.T) {
			f := setup(t)
			f.server.ServiceToken = tc.configured
			body := `{"event_id":"denied-event","occurred_at":"2026-11-26T00:00:00Z","producer":"E","tenant_id":"42","capability":"svc-1","count":1,"unit":"CALL"}`
			r, _ := http.NewRequest("POST", f.host.URL+"/internal/v1/usage-events", strings.NewReader(body))
			for _, value := range tc.headers {
				r.Header.Add("Authorization", value)
			}
			r.Header.Set("Idempotency-Key", "denied-event")
			r.Header.Set("X-Request-ID", "untrusted-caller-id")
			resp, err := http.DefaultClient.Do(r)
			if err != nil {
				t.Fatal(err)
			}
			io.Copy(io.Discard, resp.Body)
			resp.Body.Close()
			if resp.StatusCode != 401 || resp.Header.Get("X-Request-ID") == "untrusted-caller-id" {
				t.Fatal("invalid service identity admitted/trusted")
			}
			st := f.store.Read()
			if len(st.Usage) != 0 || len(st.Receipts) != 0 {
				t.Fatal("denied event changed persistence")
			}
		})
	}
}

func TestInternalCallbacksRejectEmptyKeyDelegationButAllowServiceOnlyEvents(t *testing.T) {
	f := setup(t)
	f.server.SigningKey = nil
	p, _ := governance.DemoIdentity("demo-user")
	p.Purpose, p.Expires = "application_configuration", time.Now().Add(time.Minute).Unix()
	b, _ := json.Marshal(p)
	payload := base64.RawURLEncoding.EncodeToString(b)
	mac := hmac.New(sha256.New, nil)
	mac.Write([]byte(payload))
	forged := payload + "." + base64.RawURLEncoding.EncodeToString(mac.Sum(nil))
	request := func(path string, body any, want int) []byte {
		t.Helper()
		b, _ := json.Marshal(body)
		r, _ := http.NewRequest("POST", f.host.URL+path, bytes.NewReader(b))
		r.Header.Set("Authorization", "Bearer "+f.server.ServiceToken)
		r.Header.Set("X-Delegation-Token", forged)
		r.Header.Set("Idempotency-Key", "service-only-event")
		resp, err := http.DefaultClient.Do(r)
		if err != nil {
			t.Fatal(err)
		}
		defer resp.Body.Close()
		out, _ := io.ReadAll(resp.Body)
		if resp.StatusCode != want {
			t.Fatalf("%s: status=%d body=%s", path, resp.StatusCode, out)
		}
		return out
	}
	got := decode(t, request("/internal/v1/identity/introspect", map[string]any{"audience": p.Audience, "purpose": p.Purpose}, 200))
	if got["active"] != false || got["principal_context"] != nil {
		t.Fatal("empty-key delegation disclosed an active principal")
	}
	request("/internal/v1/authorization/check", map[string]any{"action": "asset.context.read", "resource": map[string]string{"type": "ASSET", "id": "inventory-policy"}, "context": map[string]any{"entrypoint": "APPLICATION_CONFIGURATION"}}, 401)
	// Audit/usage ingress intentionally uses service identity, not user delegation.
	event := map[string]any{"event_id": "service-only-event", "occurred_at": "2026-11-26T00:00:00Z", "producer": "E", "tenant_id": "42", "capability": "svc-1", "count": 1, "unit": "CALL"}
	for _, status := range []string{"ACCEPTED", "DUPLICATE"} {
		out := decode(t, request("/internal/v1/usage-events", event, 200))
		if out["event_id"] != "service-only-event" || out["receipt_status"] != status {
			t.Fatal("service-only event receipt changed")
		}
	}
	if len(f.store.Read().Usage) != 1 {
		t.Fatal("event deduplication changed")
	}
}

func TestConfigurationDelegationOmitsAbsentReleaseAndTurn(t *testing.T) {
	f := setup(t)
	p, _ := governance.DemoIdentity("demo-engineer")
	p.ApplicationID = "channel-replenishment"
	p.Audience = "cognitive-business"
	p.Purpose = "application_configuration"
	delegation := governance.Sign(p, f.server.SigningKey)
	raw, _ := json.Marshal(map[string]any{
		"audience": p.Audience,
		"purpose":  p.Purpose,
	})
	req, _ := http.NewRequest(http.MethodPost, f.host.URL+"/internal/v1/identity/introspect", bytes.NewReader(raw))
	req.Header.Set("Authorization", "Bearer "+f.server.ServiceToken)
	req.Header.Set("X-Delegation-Token", delegation)
	req.Header.Set("Content-Type", "application/json")
	resp, err := http.DefaultClient.Do(req)
	if err != nil {
		t.Fatal(err)
	}
	defer resp.Body.Close()
	body, _ := io.ReadAll(resp.Body)
	if resp.StatusCode != http.StatusOK {
		t.Fatalf("introspect status=%d body=%s", resp.StatusCode, body)
	}
	out := decode(t, body)
	principal, ok := out["principal_context"].(map[string]any)
	if out["active"] != true || !ok || principal["application_id"] != p.ApplicationID {
		t.Fatalf("configuration delegation rejected: %s", body)
	}
	if _, exists := principal["application_release_id"]; exists {
		t.Fatal("absent release ID was emitted as an empty string")
	}
	if _, exists := principal["turn_id"]; exists {
		t.Fatal("absent turn ID was emitted as an empty string")
	}
}
