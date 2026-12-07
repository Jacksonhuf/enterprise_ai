package api

import (
	"context"
	"fmt"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"

	"github.com/Tencent/WeKnora/internal/platform/connectors/abc"
	"github.com/Tencent/WeKnora/internal/platform/governance"
)

func TestRuntimeA4ClientUsesServiceDelegationAndFailsClosed(t *testing.T) {
	p, err := governance.DemoIdentity("demo-engineer")
	if err != nil {
		t.Fatal(err)
	}
	p.ApplicationID = "channel-replenishment"
	p.ReleaseID = "release-fixture"
	p.TurnID = "turn-fixture"
	p.Purpose = "application_turn"
	key := []byte("test-key-not-production")
	server := &Server{
		CatalogMode: "abc", ABCBaseURL: "http://127.0.0.1:18082",
		ServiceToken: "fixture-service", SigningKey: key,
	}
	client, err := server.runtimeA4Client(p)
	if err != nil || client == nil {
		t.Fatalf("A4 runtime client: %v %+v", err, client)
	}
	if client.Authorization != "Bearer fixture-service" || client.Delegation == "" {
		t.Fatal("A4 runtime client did not use service credentials and delegation")
	}
	delegated, err := governance.Verify(client.Delegation, key)
	if err != nil || delegated.TenantID != p.TenantID || delegated.UserID != p.UserID ||
		delegated.ApplicationID != p.ApplicationID || delegated.ReleaseID != p.ReleaseID ||
		delegated.TurnID != p.TurnID || delegated.Purpose != "application_turn" {
		t.Fatalf("unexpected delegated principal: %+v err=%v", delegated, err)
	}

	server.CatalogMode = "bridge"
	if client, err = server.runtimeA4Client(p); err != nil || client != nil {
		t.Fatalf("bridge mode unexpectedly created A4 client: %v %+v", err, client)
	}

	server.CatalogMode = "abc"
	server.ABCBaseURL = ""
	if _, err = server.runtimeA4Client(p); err == nil {
		t.Fatal("abc mode without A4 URL did not fail closed")
	}

	server.CatalogMode = "unexpected"
	if _, err = server.runtimeA4Client(p); err == nil {
		t.Fatal("invalid catalog mode did not fail closed")
	}
}

func TestRuntimeA4BundleKeepsTenantDelegationSeparated(t *testing.T) {
	key := []byte("test-key-not-production")
	asset := strings.Repeat("a", 32)
	digest := strings.Repeat("b", 64)
	var delegated []governance.Principal
	a4 := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path != "/api/a4/context-bundle" {
			t.Errorf("unexpected path %s", r.URL.Path)
			w.WriteHeader(http.StatusNotFound)
			return
		}
		p, err := governance.Verify(r.Header.Get("X-Delegation-Token"), key)
		if err != nil {
			t.Errorf("delegation verification failed: %v", err)
			w.WriteHeader(http.StatusUnauthorized)
			return
		}
		delegated = append(delegated, p)
		fmt.Fprintf(w, `{"contract_revision":"a4.context-bundle.consumer.v1","status":"OK","view":"CONSUMER","level":"STANDARD","observed_at":"2026-12-06T06:00:00Z","depth":1,"primary":[{"asset_id":%q,"exact":{"version":"v1","digest":%q,"activation_revision":1}}],"contents":[],"relations":[],"followup":[],"completeness":"LIMITED","limits":["DEPENDENCY_DEPTH"],"truncated":false,"warnings":["DEPENDENCY_DEPTH"]}`, asset, digest)
	}))
	defer a4.Close()
	server := &Server{
		CatalogMode: "abc", ABCBaseURL: a4.URL,
		ServiceToken: "fixture-service", SigningKey: key,
	}
	for _, identity := range []string{"demo-engineer", "demo-outsider"} {
		p, err := governance.DemoIdentity(identity)
		if err != nil {
			t.Fatal(err)
		}
		p.ApplicationID = "channel-replenishment"
		p.ReleaseID = "release-fixture"
		p.TurnID = "turn-" + identity
		client, err := server.runtimeA4Client(p)
		if err != nil {
			t.Fatal(err)
		}
		bundle, err := client.GetContextBundle(context.Background(), abc.ContextBundleOptions{
			AssetID: asset, Level: "STANDARD",
		})
		if err != nil || bundle.Completeness != "LIMITED" {
			t.Fatalf("bundle for %s: %+v %v", identity, bundle, err)
		}
	}
	if len(delegated) != 2 || delegated[0].TenantID != "42" || delegated[1].TenantID != "43" ||
		delegated[0].UserID == delegated[1].UserID {
		t.Fatalf("delegations collapsed tenant/user boundaries: %+v", delegated)
	}
}
