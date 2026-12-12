//go:build weknora_host_bridge

package api

import (
	"context"

	"github.com/Tencent/WeKnora/internal/types"
)

// These narrow ports keep the retired WeKnora host bridge source-compatible
// without importing the broad host interfaces package. The standalone
// cognara-server uses AuthKit, the Cognara model registry and Cognara MCP.
type legacyMCPServiceReader interface {
	GetMCPServiceByID(context.Context, uint64, string) (*types.MCPService, error)
}

type legacyMCPPolicyReader interface {
	Policy(context.Context, uint64, string, string) (*types.MCPToolApproval, error)
}

type legacyUserService interface {
	Logout(context.Context, string) error
}

type legacyResourceCleaner interface {
	RegisterWithName(string, types.CleanupFunc)
}

type legacyTenantMemberReader interface {
	Get(context.Context, string, uint64) (*types.TenantMember, error)
	ListByTenant(context.Context, uint64) ([]*types.TenantMember, error)
}

type legacyUserReader interface {
	GetUsersByIDs(context.Context, []string) (map[string]*types.User, error)
}
