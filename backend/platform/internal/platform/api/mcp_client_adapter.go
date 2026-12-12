//go:build weknora_host_bridge

package api

import (
	"context"
	"errors"
	"time"

	mcpcore "github.com/Tencent/WeKnora/internal/platform/mcp"
	"github.com/Tencent/WeKnora/internal/types"
)

func mcpClientForService(ctx context.Context, service *types.MCPService) (mcpToolClient, error) {
	if service == nil || service.URL == nil || service.AuthConfig.IsOAuth() {
		return nil, errors.New("MCP service configuration is unavailable")
	}
	transport := mcpcore.Transport(service.TransportType)
	auth := mcpcore.Auth{}
	if service.AuthConfig != nil {
		switch service.AuthConfig.AuthType {
		case types.MCPAuthAPIKey:
			auth = mcpcore.Auth{
				Type: mcpcore.AuthAPIKey, APIKey: service.AuthConfig.APIKey,
				APIKeyHeader:  service.AuthConfig.APIKeyHeader,
				CustomHeaders: service.AuthConfig.CustomHeaders,
			}
		case types.MCPAuthBearer:
			auth = mcpcore.Auth{
				Type: mcpcore.AuthBearer, BearerToken: service.AuthConfig.Token,
				CustomHeaders: service.AuthConfig.CustomHeaders,
			}
		case types.MCPAuthOAuth:
			return nil, mcpcore.ErrOAuthUnsupported
		default:
			// Preserve pre-AuthType service rows: infer static credentials from
			// whichever legacy fields are populated.
			auth = mcpcore.Auth{CustomHeaders: service.AuthConfig.CustomHeaders}
		}
	}
	timeout := 30 * time.Second
	if service.AdvancedConfig != nil && service.AdvancedConfig.Timeout > 0 {
		timeout = time.Duration(service.AdvancedConfig.Timeout) * time.Second
		if timeout > 60*time.Second {
			timeout = 60 * time.Second
		}
	}
	headers := make(map[string]string, len(service.Headers)+2)
	for key, value := range service.Headers {
		headers[key] = value
	}
	if service.AuthConfig != nil && service.AuthConfig.AuthType == types.MCPAuthNone {
		if service.AuthConfig.APIKey != "" {
			name := service.AuthConfig.APIKeyHeader
			if name == "" {
				name = "X-API-Key"
			}
			headers[name] = service.AuthConfig.APIKey
		}
		if service.AuthConfig.Token != "" {
			headers["Authorization"] = "Bearer " + service.AuthConfig.Token
		}
	}
	client, err := mcpcore.New(mcpcore.Config{
		ServiceID: service.ID, Name: service.Name, URL: *service.URL,
		Transport: transport, Headers: headers, Auth: auth, Timeout: timeout,
	})
	if err != nil {
		return nil, err
	}
	if err := client.Connect(ctx); err != nil {
		_ = client.Close()
		return nil, err
	}
	if _, err := client.Initialize(ctx); err != nil {
		_ = client.Close()
		return nil, err
	}
	return client, nil
}
