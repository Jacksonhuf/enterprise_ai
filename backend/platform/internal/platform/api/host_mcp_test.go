package api

import (
	"bytes"
	"context"
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"path/filepath"
	"sync/atomic"
	"testing"

	"github.com/Tencent/WeKnora/internal/mcp"
	app "github.com/Tencent/WeKnora/internal/platform/applications"
	"github.com/Tencent/WeKnora/internal/types"
	"github.com/Tencent/WeKnora/internal/types/interfaces"
	"github.com/Tencent/WeKnora/internal/utils"
	sdk "github.com/mark3labs/mcp-go/mcp"
	sdkserver "github.com/mark3labs/mcp-go/server"
)

type testMCPServices struct {
	interfaces.MCPServiceService
	service types.MCPService
}

func (s testMCPServices) GetMCPServiceByID(_ context.Context, tenant uint64, id string) (*types.MCPService, error) {
	if s.service.TenantID == tenant && s.service.ID == id {
		return &s.service, nil
	}
	return nil, nil
}

type testMCPPolicies struct {
	interfaces.MCPToolApprovalService
	enabled atomic.Bool
}

func (p *testMCPPolicies) Policy(context.Context, uint64, string, string) (*types.MCPToolApproval, error) {
	return &types.MCPToolApproval{Enabled: p.enabled.Load(), Risk: "read"}, nil
}

func TestPublishedMCPToolCallsNativeTransportAndRevokes(t *testing.T) {
	t.Setenv("SSRF_WHITELIST", "127.0.0.1")
	utils.ResetSSRFWhitelistForTest()
	t.Cleanup(utils.ResetSSRFWhitelistForTest)
	var calls atomic.Int32
	upstream := sdkserver.NewMCPServer("readonly-fixture", "1", sdkserver.WithToolCapabilities(false))
	upstream.AddTool(
		sdk.NewTool("lookup", sdk.WithReadOnlyHintAnnotation(true), sdk.WithDestructiveHintAnnotation(false), sdk.WithString("key", sdk.Required())),
		func(context.Context, sdk.CallToolRequest) (*sdk.CallToolResult, error) {
			calls.Add(1)
			return sdk.NewToolResultText("fixture inventory"), nil
		},
	)
	peer := httptest.NewServer(sdkserver.NewStreamableHTTPServer(upstream, sdkserver.WithStateLess(true)))
	t.Cleanup(peer.Close)
	manager := mcp.NewMCPManager(nil)
	t.Cleanup(manager.Shutdown)
	store, err := app.Open(filepath.Join(t.TempDir(), "apps.json"))
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { _ = store.Close() })
	policies := &testMCPPolicies{}
	policies.enabled.Store(true)
	server := &Server{
		Store: store, AllowDemoIdentities: true,
		hostMCP: &hostMCP{
			policies: policies,
			services: testMCPServices{service: types.MCPService{
				ID: "inventory", TenantID: 42, Enabled: true, URL: &peer.URL, TransportType: types.MCPTransportHTTPStreamable,
			}},
			connect: manager.GetOrCreateClient,
		},
	}
	handler := server.Handler()
	const application = "channel-replenishment"
	const base = "/api/v1/cognitive/apps/" + application
	ref := app.MCPToolRef{ServiceID: "inventory", ToolName: "lookup"}
	if err := store.UpdateOperational(func(st *app.State) error {
		a := st.Apps[application]
		a.Draft.CapabilityRefs = app.CapabilityRefs{MCPTools: []app.MCPToolRef{ref}}
		st.Apps[application] = a
		return nil
	}); err != nil {
		t.Fatal(err)
	}
	request := func(method, path, identity string, payload any, status int) *httptest.ResponseRecorder {
		t.Helper()
		raw, err := json.Marshal(payload)
		if err != nil {
			t.Fatal(err)
		}
		req := httptest.NewRequest(method, path, bytes.NewReader(raw))
		req.Header.Set("Authorization", "Bearer "+identity)
		response := httptest.NewRecorder()
		handler.ServeHTTP(response, req)
		if response.Code != status {
			t.Fatalf("%s %s returned %d, want %d: %s", method, path, response.Code, status, response.Body)
		}
		return response
	}
	decode := func(response *httptest.ResponseRecorder, target any) {
		t.Helper()
		if err := json.Unmarshal(response.Body.Bytes(), target); err != nil {
			t.Fatal(err)
		}
	}
	a := store.ReadOperational().Apps[application]
	var checked struct {
		CheckID string `json:"check_id"`
	}
	decode(request(http.MethodPost, base+"/release-checks", "demo-engineer", map[string]any{
		"expected_draft_revision": a.Revision,
	}, 200), &checked)
	if checked.CheckID == "" {
		t.Fatal("missing release check")
	}
	var release app.Release
	decode(request(http.MethodPost, base+"/releases", "demo-engineer", map[string]any{
		"check_id": checked.CheckID, "expected_draft_revision": a.Revision, "expected_current_release_id": a.CurrentReleaseID,
	}, 200), &release)

	var listed struct {
		Items []app.MCPToolRef `json:"items"`
	}
	decode(request(http.MethodGet, base+"/mcp-tools", "demo-user", nil, 200), &listed)
	if len(listed.Items) != 1 || listed.Items[0] != ref || release.ID == "" {
		t.Fatalf("unexpected released tools: %#v", listed.Items)
	}
	payload := map[string]any{"release_id": release.ID, "service_id": ref.ServiceID, "tool_name": ref.ToolName}
	callPath := base + "/mcp-tools/call"
	request(http.MethodPost, callPath, "demo-user", payload, 400) // missing required key
	payload["arguments"] = map[string]any{"key": "fixture-private-input"}
	request(http.MethodPost, callPath, "demo-outsider", payload, 404)
	payload["tool_name"] = "unpublished"
	request(http.MethodPost, callPath, "demo-user", payload, 403)
	payload["tool_name"] = ref.ToolName
	var result struct{ Text string }
	decode(request(http.MethodPost, callPath, "demo-user", payload, 200), &result)
	if result.Text != "fixture inventory\n" || calls.Load() != 1 {
		t.Fatalf("unexpected result %q and call count %d", result.Text, calls.Load())
	}
	policies.enabled.Store(false)
	request(http.MethodPost, callPath, "demo-user", payload, 403)
	policies.enabled.Store(true)
	payload["release_id"] = "stale-release"
	request(http.MethodPost, callPath, "demo-user", payload, 403)
	payload["release_id"] = release.ID
	if err := store.UpdateOperational(func(st *app.State) error {
		for i := range st.Grants {
			if st.Grants[i].ResourceID == application && st.Grants[i].Action == "application.use" {
				st.Grants[i].Active = false
			}
		}
		return nil
	}); err != nil {
		t.Fatal(err)
	}
	request(http.MethodPost, callPath, "demo-user", payload, 403)
	if calls.Load() != 1 {
		t.Fatal("a denied call reached the upstream service")
	}
	var accepted, success bool
	for _, e := range store.ReadOperational().Audit {
		if e.Action == "mcp.tool.invoke" && e.ClientID == application && e.ResourceID == "inventory/lookup" {
			accepted = accepted || e.Outcome == "accepted"
			success = success || e.Outcome == "success"
		}
	}
	if !accepted || !success {
		t.Fatal("missing upstream call audit")
	}
}
