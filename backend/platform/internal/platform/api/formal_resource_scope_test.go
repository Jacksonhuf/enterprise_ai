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
