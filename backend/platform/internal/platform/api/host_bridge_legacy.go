//go:build weknora_host_bridge

package api

import (
	"context"
	"errors"
	"net/http"
	"strconv"
	"strings"

	"go.uber.org/dig"

	"github.com/Tencent/WeKnora/internal/platform/adapters/host"
	"github.com/Tencent/WeKnora/internal/platform/governance"
	"github.com/Tencent/WeKnora/internal/types"
	"github.com/Tencent/WeKnora/internal/types/interfaces"
)

// HostBrowserIdentityResolver translates a verified legacy WeKnora host
// request context into an F/G principal.
func HostBrowserIdentityResolver(defaultScope string) func(*http.Request) (governance.Principal, error) {
	scope := strings.TrimSpace(defaultScope)
	if scope == "" {
		scope = defaultFormalScope
	}
	return func(r *http.Request) (governance.Principal, error) {
		ctx := r.Context()
		principal, ok := types.PrincipalFromContext(ctx)
		if !ok || principal.Type != types.PrincipalWebUser || strings.TrimSpace(principal.ID) == "" {
			return governance.Principal{}, errors.New("verified host web user principal required")
		}
		tenantID, ok := types.TenantIDFromContext(ctx)
		if !ok || tenantID == 0 {
			return governance.Principal{}, errors.New("verified host tenant id required")
		}
		return governance.Principal{
			TenantID: strconv.FormatUint(tenantID, 10),
			UserID:   principal.ID,
			Role:     mapHostRoleToCognitiveRole(ctx),
			Scope:    scope,
		}, nil
	}
}

func mapHostRoleToCognitiveRole(ctx context.Context) string {
	if types.IsSystemAdminFromContext(ctx) {
		return "admin"
	}
	switch types.TenantRoleFromContext(ctx) {
	case types.TenantRoleOwner, types.TenantRoleAdmin:
		return "admin"
	case types.TenantRoleContributor:
		return "engineer"
	default:
		return "user"
	}
}

func RegisterFormalPlatformFromEnv(container *dig.Container) error {
	cfg, err := FormalPlatformConfigFromEnv()
	if err != nil {
		return err
	}
	return RegisterFormalPlatform(container, cfg)
}

func RegisterFormalPlatform(container *dig.Container, cfg FormalPlatformConfig) error {
	if !cfg.Enabled {
		return nil
	}
	if err := cfg.Validate(); err != nil {
		return err
	}
	type provideParams struct {
		dig.In
		MCP           interfaces.MCPServiceService      `optional:"true"`
		MCPPolicies   interfaces.MCPToolApprovalService `optional:"true"`
		Auth          interfaces.UserService            `optional:"true"`
		Cleaner       interfaces.ResourceCleaner        `optional:"true"`
		TenantMembers interfaces.TenantMemberRepository `optional:"true"`
		Users         interfaces.UserRepository         `optional:"true"`
	}
	return container.Provide(func(params provideParams) (*host.ApplicationSessions, error) {
		var tools *hostMCP
		if params.MCP != nil && params.MCPPolicies != nil {
			tools = &hostMCP{services: params.MCP, policies: params.MCPPolicies, connect: mcpClientForService}
		}
		var directory governance.IdentityDirectory
		var err error
		if cfg.IdentityDirURL != "" {
			directory, err = resolveFormalIdentityDirectory(cfg)
		} else if params.TenantMembers != nil && params.Users != nil {
			directory, err = NewHostIdentityDirectory(params.TenantMembers, params.Users, cfg.DefaultScope)
		}
		if err != nil {
			return nil, err
		}
		sessions, cleanup, err := buildFormalPlatformRuntimeWithAuth(cfg, params.Auth, tools, directory)
		if err != nil {
			return nil, err
		}
		if params.Cleaner != nil {
			params.Cleaner.RegisterWithName("cognara-formal-platform", types.CleanupFunc(cleanup))
		}
		return sessions, nil
	})
}
