//go:build !weknora_host_bridge

package api

import (
	"context"
	"net/http"
	"net/http/httptest"
	"testing"

	app "github.com/Tencent/WeKnora/internal/platform/applications"
	"github.com/Tencent/WeKnora/internal/platform/governance"
)

func TestStandaloneHostBridgeFailsClosed(t *testing.T) {
	request := httptest.NewRequest(http.MethodGet, "/api/v1/cognitive/apps/example/mcp-tools", nil)
	if err := (&Server{}).publishedMCPTools(httptest.NewRecorder(), request); err == nil {
		t.Fatal("standalone host MCP bridge did not fail closed")
	}
	if _, _, err := (&Server{}).openMCPTool(
		context.Background(),
		governance.Principal{},
		app.MCPToolRef{ServiceID: "legacy", ToolName: "lookup"},
	); err == nil {
		t.Fatal("standalone host MCP tool resolver did not fail closed")
	}
	if _, err := HostBrowserIdentityResolver("east")(request); err == nil {
		t.Fatal("standalone host identity resolver did not require AuthKit")
	}
}
