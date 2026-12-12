//go:build !weknora_host_bridge

package api

import (
	"context"
	"errors"
	"net/http"

	app "github.com/Tencent/WeKnora/internal/platform/applications"
	"github.com/Tencent/WeKnora/internal/platform/governance"
	mcpcore "github.com/Tencent/WeKnora/internal/platform/mcp"
)

type hostMCP struct{}

type mcpToolClient interface {
	ListTools(context.Context) ([]mcpcore.Tool, error)
	CallTool(context.Context, string, map[string]any) (*mcpcore.CallResult, error)
	Close() error
}

func (s *Server) openMCPTool(
	context.Context,
	governance.Principal,
	app.MCPToolRef,
) (mcpToolClient, *mcpcore.Tool, error) {
	return nil, nil, fail(503, "CAPABILITY_UNAVAILABLE", "当前独立 Cognara 进程未启用 WeKnora MCP 宿主桥接")
}

func (s *Server) publishedMCPTools(http.ResponseWriter, *http.Request) error {
	return fail(503, "CAPABILITY_UNAVAILABLE", "当前独立 Cognara 进程未启用 WeKnora MCP 宿主桥接")
}

func (s *Server) callPublishedMCPTool(http.ResponseWriter, *http.Request) error {
	return fail(503, "CAPABILITY_UNAVAILABLE", "当前独立 Cognara 进程未启用 WeKnora MCP 宿主桥接")
}

// HostBrowserIdentityResolver is unavailable in standalone production. AuthKit
// is the only accepted browser identity source in this build.
func HostBrowserIdentityResolver(string) func(*http.Request) (governance.Principal, error) {
	return func(*http.Request) (governance.Principal, error) {
		return governance.Principal{}, errors.New("AUTHKIT_REQUIRED")
	}
}

func mapHostRoleToCognitiveRole(context.Context) string {
	return "user"
}
