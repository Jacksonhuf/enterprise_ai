//go:build weknora_host_bridge

package api

import (
	"context"
	"encoding/json"
	"errors"
	"net/http"
	"slices"
	"strconv"
	"strings"
	"time"

	app "github.com/Tencent/WeKnora/internal/platform/applications"
	"github.com/Tencent/WeKnora/internal/platform/governance"
	mcpcore "github.com/Tencent/WeKnora/internal/platform/mcp"
	"github.com/Tencent/WeKnora/internal/types"
	"github.com/santhosh-tekuri/jsonschema/v6"
)

type mcpToolClient interface {
	ListTools(context.Context) ([]mcpcore.Tool, error)
	CallTool(context.Context, string, map[string]any) (*mcpcore.CallResult, error)
	Close() error
}

type hostMCP struct {
	services legacyMCPServiceReader
	policies legacyMCPPolicyReader
	connect  func(context.Context, *types.MCPService) (mcpToolClient, error)
}

func (s *Server) openMCPTool(ctx context.Context, p governance.Principal, ref app.MCPToolRef) (mcpToolClient, *mcpcore.Tool, error) {
	tenant, err := strconv.ParseUint(p.TenantID, 10, 64)
	if err != nil || tenant == 0 || s.hostMCP == nil || !ref.Valid() {
		return nil, nil, fail(403, "AUTHORIZATION_DENIED", "当前工具不可用")
	}
	host := s.hostMCP
	policy, err := host.policies.Policy(ctx, tenant, ref.ServiceID, ref.ToolName)
	if err != nil {
		return nil, nil, fail(503, "CAPABILITY_UNAVAILABLE", "工具策略暂不可用")
	}
	if policy == nil || !policy.Enabled || policy.RequireApproval || policy.Risk != "read" ||
		(policy.ObservedRisk != "" && policy.ObservedRisk != "read") {
		return nil, nil, fail(403, "AUTHORIZATION_DENIED", "工具未获准在应用中以只读方式调用")
	}
	service, err := host.services.GetMCPServiceByID(ctx, tenant, ref.ServiceID)
	if err != nil || service == nil || service.TenantID != tenant || !service.Enabled ||
		(service.TransportType != types.MCPTransportHTTPStreamable && service.TransportType != types.MCPTransportSSE) {
		return nil, nil, fail(403, "AUTHORIZATION_DENIED", "工具服务不可访问")
	}
	client, err := host.connect(ctx, service)
	if err != nil {
		return nil, nil, fail(503, "CAPABILITY_UNAVAILABLE", "工具服务暂不可用")
	}
	tools, err := client.ListTools(ctx)
	if err != nil {
		_ = client.Close()
		return nil, nil, fail(503, "CAPABILITY_UNAVAILABLE", "工具目录暂不可用")
	}
	for _, tool := range tools {
		if tool.Name == ref.ToolName && tool.DeclaresReadOnly() && !tool.DeclaresDestructive() {
			return client, &tool, nil
		}
	}
	_ = client.Close()
	return nil, nil, fail(403, "AUTHORIZATION_DENIED", "服务当前未声明该工具为只读")
}

type denySchemaNetwork struct{}

func (denySchemaNetwork) Load(string) (any, error) {
	return nil, errors.New("external schema references are unavailable")
}

func validateMCPArguments(schema json.RawMessage, args map[string]any) error {
	var input map[string]any
	if len(schema) > 32<<10 || json.Unmarshal(schema, &input) != nil || input["type"] != "object" {
		return errors.New("invalid tool schema")
	}
	compiler := jsonschema.NewCompiler()
	compiler.UseLoader(denySchemaNetwork{})
	const resource = "urn:cognara:mcp:arguments"
	if err := compiler.AddResource(resource, input); err != nil {
		return err
	}
	compiled, err := compiler.Compile(resource)
	if err != nil {
		return err
	}
	return compiled.Validate(args)
}

func (s *Server) publishedMCPTools(w http.ResponseWriter, r *http.Request) error {
	a, err := s.getApp(Principal(r), r.PathValue("app_id"), false)
	if err != nil {
		return err
	}
	release, _ := app.Current(a)
	Write(w, map[string]any{"items": release.Config.CapabilityRefs.MCPTools, "release_id": release.ID})
	return nil
}

func (s *Server) auditMCPCall(p governance.Principal, resource, outcome, trace string) error {
	ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()
	events := app.State{}
	appendAudit(&events, p, "mcp.tool.invoke", resource, outcome, "", trace)
	if handled, err := s.Store.AppendMySQLAuditContext(ctx, events.Audit); handled || err != nil {
		return err
	}
	return s.Store.UpdateOperationalContext(ctx, func(st *app.State) error {
		st.Audit = append(st.Audit, events.Audit...)
		return nil
	})
}

func (s *Server) callPublishedMCPTool(w http.ResponseWriter, r *http.Request) error {
	p := Principal(r)
	a, err := s.getApp(p, r.PathValue("app_id"), false)
	if err != nil {
		return err
	}
	r.Body = http.MaxBytesReader(w, r.Body, 16<<10)
	var req struct {
		app.MCPToolRef
		ReleaseID string         `json:"release_id"`
		Arguments map[string]any `json:"arguments"`
	}
	if err := Decode(r, &req); err != nil {
		return err
	}
	release, _ := app.Current(a)
	if req.ReleaseID == "" || release.ID != req.ReleaseID ||
		!slices.Contains(release.Config.CapabilityRefs.MCPTools, req.MCPToolRef) {
		return fail(403, "AUTHORIZATION_DENIED", "工具未在当前应用版本中发布")
	}
	ctx, cancel := context.WithTimeout(r.Context(), 15*time.Second)
	defer cancel()
	client, tool, err := s.openMCPTool(ctx, p, req.MCPToolRef)
	if err != nil {
		return err
	}
	defer func() { _ = client.Close() }()
	if req.Arguments == nil {
		req.Arguments = map[string]any{}
	}
	if validateMCPArguments(tool.InputSchema, req.Arguments) != nil {
		return fail(400, "INVALID_REQUEST", "参数不符合工具的输入规范")
	}
	current, err := s.getApp(p, a.ID, false)
	if err != nil || current.CurrentReleaseID == nil || *current.CurrentReleaseID != release.ID {
		return fail(403, "AUTHORIZATION_DENIED", "应用授权或发布版本已变化")
	}
	p.ApplicationID = a.ID
	resource := req.ServiceID + "/" + req.ToolName
	trace := requestID(r)
	if trace == "" {
		trace = app.ID("request")
	}
	if err := s.auditMCPCall(p, resource, "accepted", trace); err != nil {
		return fail(503, "CAPABILITY_UNAVAILABLE", "调用审计暂不可用")
	}
	result, err := client.CallTool(ctx, tool.Name, req.Arguments)
	if err != nil || result == nil || result.IsError {
		_ = s.auditMCPCall(p, resource, "failed", trace)
		return fail(503, "CAPABILITY_UNAVAILABLE", "工具调用未成功")
	}
	var content strings.Builder
	for _, item := range result.Content {
		if item.Type != "text" {
			continue
		}
		if len(item.Text) > (32<<10)-content.Len()-1 {
			_ = s.auditMCPCall(p, resource, "failed", trace)
			return fail(503, "CAPABILITY_UNAVAILABLE", "工具文本结果超出显示上限")
		}
		content.WriteString(item.Text)
		content.WriteByte('\n')
	}
	if content.Len() == 0 {
		_ = s.auditMCPCall(p, resource, "failed", trace)
		return fail(503, "CAPABILITY_UNAVAILABLE", "工具未返回可展示的文本结果")
	}
	current, err = s.getApp(p, a.ID, false)
	if err != nil || current.CurrentReleaseID == nil || *current.CurrentReleaseID != release.ID {
		_ = s.auditMCPCall(p, resource, "denied", trace)
		return fail(403, "AUTHORIZATION_DENIED", "应用授权或发布版本已变化")
	}
	if err := s.auditMCPCall(p, resource, "success", trace); err != nil {
		return fail(503, "CAPABILITY_UNAVAILABLE", "调用结果审计暂不可用")
	}
	Write(w, map[string]any{"text": content.String()})
	return nil
}
