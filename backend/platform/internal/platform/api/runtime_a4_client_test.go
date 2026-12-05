package api

import (
	"testing"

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
}
