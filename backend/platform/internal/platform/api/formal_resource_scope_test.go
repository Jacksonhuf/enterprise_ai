package api

import (
	"testing"

	"github.com/Tencent/WeKnora/internal/platform/applications"
	"github.com/Tencent/WeKnora/internal/platform/governance"
)

func TestBuilderCatalogPolicyUsesAuthenticatedTenant(t *testing.T) {
	server := &Server{}
	for _, tenant := range []string{"3", "42", "18446744073709551615"} {
		t.Run("builder-tenant-"+tenant, func(t *testing.T) {
			builder := governance.Principal{
				TenantID: tenant,
				UserID:   "real-builder",
				Role:     "admin",
				Scope:    "east",
			}
			for _, tc := range []struct {
				kind, id, action string
			}{
				{"ASSET", "inventory-policy", "asset.discover"},
				{"ASSET", "chip-gap-metric", "asset.context.read"},
				{"SERVICE", "replenishment-gap", "service.discover"},
			} {
				if !server.canResource(applications.State{}, builder, tc.kind, tc.id, tc.action) {
					t.Fatalf("authenticated builder denied %s/%s/%s", tc.kind, tc.id, tc.action)
				}
			}
		})
	}
}

func TestBuilderCatalogPolicyAllowsA4StableAssets(t *testing.T) {
	server := &Server{}
	builder := governance.Principal{
		TenantID: "3",
		UserID:   "real-builder",
		Role:     "engineer",
		Scope:    "east",
	}
	for _, action := range []string{"asset.discover", "asset.context.read", "reference.validate"} {
		if !server.canResource(applications.State{}, builder, "ASSET", "62c8b0ca15f840aca61cc627fd7fc2f6", action) {
			t.Fatalf("authenticated builder denied A4 asset action %s", action)
		}
	}
	if server.canResource(applications.State{}, builder, "ASSET", "62C8B0CA15F840ACA61CC627FD7FC2F6", "asset.context.read") {
		t.Fatal("non-canonical A4 asset ID must be rejected")
	}
	if server.canResource(applications.State{}, governance.Principal{TenantID: "3", UserID: "user", Role: "user", Scope: "east"}, "ASSET", "62c8b0ca15f840aca61cc627fd7fc2f6", "asset.context.read") {
		t.Fatal("ordinary users must not receive builder A4 actions")
	}
}

func TestCatalogPolicyStillDeniesUsersAndIncompletePrincipals(t *testing.T) {
	server := &Server{}
	for _, tc := range []struct {
		name      string
		principal governance.Principal
	}{
		{"ordinary-user", governance.Principal{TenantID: "3", UserID: "user", Role: "user", Scope: "east"}},
		{"missing-tenant", governance.Principal{UserID: "builder", Role: "admin", Scope: "east"}},
		{"missing-scope", governance.Principal{TenantID: "3", UserID: "builder", Role: "admin"}},
	} {
		t.Run(tc.name, func(t *testing.T) {
			if server.canResource(applications.State{}, tc.principal, "ASSET", "inventory-policy", "asset.discover") {
				t.Fatal("catalog policy must fail closed")
			}
		})
	}
}

func TestApplicationServiceDiscoveryRequiresActiveReleaseAndInvokeGrant(t *testing.T) {
	s := &Server{}
	releaseID := "release-1"
	p := governance.Principal{TenantID: "42", UserID: "member", ApplicationID: "app-1", ReleaseID: releaseID, Purpose: "application_turn", Scope: "east"}
	release := applications.Release{ID: releaseID}
	release.Config.CapabilityRefs.ServiceRefs = []applications.ServiceRef{{ServiceID: "service-1", Version: "v1"}}
	st := applications.State{
		Apps: map[string]applications.App{"app-1": {ID: "app-1", TenantID: "42", CurrentReleaseID: &releaseID, Releases: []applications.Release{release}}},
		Grants: []applications.Grant{
			{TenantID: "42", SubjectType: "USER", SubjectID: "member", ResourceType: "APPLICATION", ResourceID: "app-1", Action: "application.use", Scope: "east", Active: true},
			{TenantID: "42", SubjectType: "APPLICATION", SubjectID: "app-1", ResourceType: "SERVICE", ResourceID: "service-1", Action: "service.invoke", Scope: "east", Active: true},
		},
	}
	if !s.canResource(st, p, "SERVICE", "service-1", "service.discover") || s.canResource(st, p, "SERVICE", "service-2", "service.discover") {
		t.Fatal("only the published, invokable service is discoverable")
	}
	stale := p
	stale.ReleaseID = "stale"
	if s.canResource(st, stale, "SERVICE", "service-1", "service.discover") {
		t.Fatal("stale release was accepted")
	}
	st.Grants[1].Active = false
	if s.canResource(st, p, "SERVICE", "service-1", "service.discover") {
		t.Fatal("revoked service was discoverable")
	}
}
