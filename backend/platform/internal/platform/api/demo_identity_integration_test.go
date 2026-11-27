package api_test

import (
	"bytes"
	"errors"
	"io"
	"net/http"
	"testing"

	"github.com/Tencent/WeKnora/internal/platform/governance"
)

func TestExplicitDemoIdentityPreservesRoleAndTenantIsolation(t *testing.T) {
	f := setup(t)
	for _, tc := range []struct{ token, tenant, role string }{
		{"demo-user", "42", "user"}, {"demo-engineer", "42", "engineer"},
		{"demo-admin", "42", "admin"}, {"demo-outsider", "43", "user"},
	} {
		t.Run(tc.token, func(t *testing.T) {
			p := decode(t, f.request(tc.token, "GET", "/api/v1/cognitive/me", nil, 200))
			if p["actor_user_id"] != tc.token || p["tenant_id"] != tc.tenant || p["role"] != tc.role {
				t.Fatal("demo identity binding changed")
			}
		})
	}
	f.request("demo-user", "GET", "/api/v1/cognitive/apps?purpose=MANAGE", nil, 403)
	f.request("demo-engineer", "GET", "/api/v1/cognitive/apps?purpose=MANAGE", nil, 200)
	out := decode(t, f.request("demo-outsider", "GET", "/api/v1/cognitive/apps", nil, 200))
	if len(out["items"].([]any)) != 0 {
		t.Fatal("other tenant saw demo applications")
	}
}

func TestDisabledDemoBrowserIdentityDoesNotDisableServiceIngress(t *testing.T) {
	f := setup(t)
	f.server.AllowDemoIdentities = false
	f.request("demo-admin", "GET", "/api/v1/cognitive/me", nil, 401)
	f.request("demo-admin", "POST", "/api/v1/cognitive/apps", map[string]string{"unexpected": "value"}, 401)
	body := []byte(`{"event_id":"service-with-demo-disabled","occurred_at":"2026-11-26T00:00:00Z","producer":"E","tenant_id":"42","capability":"svc-1","count":1,"unit":"CALL"}`)
	r, _ := http.NewRequest("POST", f.host.URL+"/internal/v1/usage-events", bytes.NewReader(body))
	r.Header.Set("Authorization", "Bearer "+f.server.ServiceToken)
	r.Header.Set("Idempotency-Key", "service-with-demo-disabled")
	resp, err := http.DefaultClient.Do(r)
	if err != nil {
		t.Fatal(err)
	}
	defer resp.Body.Close()
	out, _ := io.ReadAll(resp.Body)
	if resp.StatusCode != 200 || decode(t, out)["receipt_status"] != "ACCEPTED" {
		t.Fatal("service identity incorrectly depends on demo browser mode")
	}
	if len(f.store.Read().Usage) != 1 {
		t.Fatal("service event missing")
	}
}

func TestHostBrowserIdentityControlsFGAccess(t *testing.T) {
	f := setup(t)
	f.server.AllowDemoIdentities = false
	f.server.ResolveBrowserIdentity = func(r *http.Request) (governance.Principal, error) {
		switch r.Header.Get("Authorization") {
		case "Bearer host-engineer":
			return governance.Principal{TenantID: "42", UserID: "host-user", Role: "engineer", Scope: "east"}, nil
		case "Bearer host-outsider":
			return governance.Principal{TenantID: "43", UserID: "host-user", Role: "user", Scope: "west"}, nil
		case "Bearer incomplete":
			return governance.Principal{UserID: "host-user", Role: "admin"}, nil
		case "Bearer unmapped":
			return governance.Principal{TenantID: "42", UserID: "host-user", Role: "owner"}, nil
		default:
			return governance.Principal{}, errors.New("invalid host credential")
		}
	}
	const me = "/api/v1/cognitive/me"
	p := decode(t, f.request("host-engineer", "GET", me, nil, 200))
	if p["actor_user_id"] != "host-user" || p["tenant_id"] != "42" || p["role"] != "engineer" {
		t.Fatal(p)
	}
	f.request("host-engineer", "GET", "/api/v1/cognitive/apps?purpose=MANAGE", nil, 200)
	f.request("host-outsider", "GET", "/api/v1/cognitive/apps?purpose=MANAGE", nil, 403)
	for _, credential := range []string{"incomplete", "unmapped", "demo-admin"} {
		f.request(credential, "GET", me, nil, 401)
	}

	f.server.AllowDemoIdentities = true
	f.request("demo-admin", "GET", me, nil, 401)
}
