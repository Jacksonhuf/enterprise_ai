package mcp

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"net/http"
	"net/url"
	"strings"
	"sync"
	"sync/atomic"
	"time"

	"github.com/google/uuid"
	sdkclient "github.com/mark3labs/mcp-go/client"
	"github.com/mark3labs/mcp-go/client/transport"
	sdkmcp "github.com/mark3labs/mcp-go/mcp"
)

const (
	defaultTimeout        = 30 * time.Second
	defaultMaxToolPages   = 100
	defaultMaxTools       = 2000
	defaultMaxSchemaBytes = 256 << 10
	clientName            = "Cognara"
	clientVersion         = "1.0.0"
)

type Client struct {
	cfg         Config
	client      *sdkclient.Client
	connected   atomic.Bool
	initialized atomic.Bool

	schemasMu sync.RWMutex
	schemas   map[string]json.RawMessage

	lifecycleMu sync.Mutex
	lifeCancel  context.CancelFunc
}

func New(cfg Config) (*Client, error) {
	if strings.TrimSpace(cfg.URL) == "" {
		return nil, errors.New("MCP URL is required")
	}
	u, err := url.Parse(strings.TrimSpace(cfg.URL))
	if err != nil || u == nil || u.Host == "" || u.User != nil || u.Fragment != "" ||
		(u.Scheme != "http" && u.Scheme != "https") {
		return nil, errors.New("invalid MCP URL")
	}
	if cfg.Transport != TransportStreamableHTTP && cfg.Transport != TransportSSE {
		return nil, ErrUnsupportedTransport
	}
	if cfg.Auth.Type == AuthOAuth {
		return nil, ErrOAuthUnsupported
	}
	if cfg.Auth.Type != AuthNone && cfg.Auth.Type != AuthAPIKey && cfg.Auth.Type != AuthBearer {
		return nil, errors.New("unsupported MCP authentication type")
	}
	if cfg.Timeout <= 0 {
		cfg.Timeout = defaultTimeout
	}
	if cfg.MaxToolPages <= 0 {
		cfg.MaxToolPages = defaultMaxToolPages
	}
	if cfg.MaxTools <= 0 {
		cfg.MaxTools = defaultMaxTools
	}
	if cfg.MaxSchemaBytes <= 0 {
		cfg.MaxSchemaBytes = defaultMaxSchemaBytes
	}
	cfg.URL = strings.TrimSpace(cfg.URL)
	cfg.Headers = cloneHeaders(cfg.Headers)
	applyAuthHeaders(cfg.Headers, cfg.Auth)

	httpClient := cfg.HTTPClient
	if httpClient == nil {
		httpClient = &http.Client{}
	} else {
		copied := *httpClient
		httpClient = &copied
	}
	// Transport lifetime is governed by operation contexts. In particular an
	// SSE connection must not inherit the duration of one tools/call request.
	httpClient.Timeout = 0

	var inner *sdkclient.Client
	switch cfg.Transport {
	case TransportStreamableHTTP:
		inner, err = sdkclient.NewStreamableHttpClient(
			cfg.URL,
			transport.WithHTTPBasicClient(httpClient),
			transport.WithHTTPHeaders(cfg.Headers),
		)
	case TransportSSE:
		inner, err = sdkclient.NewSSEMCPClient(
			cfg.URL,
			transport.WithHTTPClient(httpClient),
			transport.WithHeaders(cfg.Headers),
			transport.WithEndpointTimeout(cfg.Timeout),
			transport.WithResponseTimeout(cfg.Timeout),
		)
	}
	if err != nil {
		return nil, fmt.Errorf("create MCP transport: %w", err)
	}
	client := &Client{cfg: cfg, client: inner, schemas: map[string]json.RawMessage{}}
	inner.OnConnectionLost(func(error) {
		client.connected.Store(false)
		client.initialized.Store(false)
		client.lifecycleMu.Lock()
		if client.lifeCancel != nil {
			client.lifeCancel()
			client.lifeCancel = nil
		}
		client.lifecycleMu.Unlock()
		client.schemasMu.Lock()
		client.schemas = map[string]json.RawMessage{}
		client.schemasMu.Unlock()
	})
	return client, nil
}

func (c *Client) Connect(ctx context.Context) error {
	if c == nil || c.client == nil {
		return ErrNotConnected
	}
	if c.connected.Load() {
		return nil
	}
	if c.cfg.Transport == TransportSSE {
		lifeCtx, lifeCancel := context.WithCancel(context.Background())
		c.lifecycleMu.Lock()
		c.lifeCancel = lifeCancel
		c.lifecycleMu.Unlock()
		started := make(chan error, 1)
		go func() { started <- c.client.Start(lifeCtx) }()
		waitCtx, cancel := withDefaultTimeout(ctx, c.cfg.Timeout)
		defer cancel()
		select {
		case err := <-started:
			if err != nil {
				lifeCancel()
				return fmt.Errorf("start MCP client: %w", err)
			}
		case <-waitCtx.Done():
			lifeCancel()
			return fmt.Errorf("start MCP client: %w", waitCtx.Err())
		}
	} else {
		waitCtx, cancel := withDefaultTimeout(ctx, c.cfg.Timeout)
		defer cancel()
		if err := c.client.Start(waitCtx); err != nil {
			return fmt.Errorf("start MCP client: %w", err)
		}
	}
	c.connected.Store(true)
	return nil
}

func (c *Client) Initialize(ctx context.Context) (*InitializeResult, error) {
	if c == nil || c.client == nil || !c.connected.Load() {
		return nil, ErrNotConnected
	}
	ctx, cancel := withDefaultTimeout(ctx, c.cfg.Timeout)
	defer cancel()
	result, err := c.client.Initialize(ctx, sdkmcp.InitializeRequest{
		Params: sdkmcp.InitializeParams{
			ProtocolVersion: sdkmcp.LATEST_PROTOCOL_VERSION,
			Capabilities:    sdkmcp.ClientCapabilities{},
			ClientInfo:      sdkmcp.Implementation{Name: clientName, Version: clientVersion},
		},
	})
	if err != nil {
		return nil, fmt.Errorf("initialize MCP client: %w", err)
	}
	if result == nil {
		return nil, ErrInvalidResponse
	}
	c.initialized.Store(true)
	return &InitializeResult{
		ProtocolVersion: result.ProtocolVersion,
		ServerName:      result.ServerInfo.Name,
		ServerVersion:   result.ServerInfo.Version,
		Instructions:    result.Instructions,
		Tools:           result.Capabilities.Tools != nil,
		Resources:       result.Capabilities.Resources != nil,
	}, nil
}

func (c *Client) ListTools(ctx context.Context) ([]Tool, error) {
	if c == nil || c.client == nil || !c.initialized.Load() {
		return nil, ErrNotInitialized
	}
	ctx, cancel := withDefaultTimeout(ctx, c.cfg.Timeout)
	defer cancel()
	tools, schemas, err := c.listTools(ctx)
	if err != nil {
		return nil, err
	}
	c.schemasMu.Lock()
	c.schemas = schemas
	c.schemasMu.Unlock()
	return tools, nil
}

func (c *Client) listTools(ctx context.Context) ([]Tool, map[string]json.RawMessage, error) {
	tools := make([]Tool, 0)
	schemas := make(map[string]json.RawMessage)
	seenCursors := make(map[string]bool)
	cursor := ""
	for page := 0; ; page++ {
		if err := ctx.Err(); err != nil {
			return nil, nil, err
		}
		if page >= c.cfg.MaxToolPages {
			return nil, nil, fmt.Errorf("tools/list exceeded %d pages", c.cfg.MaxToolPages)
		}
		params := struct {
			Cursor string    `json:"cursor,omitempty"`
			Meta   *sdkmcp.Meta `json:"_meta,omitempty"`
		}{Cursor: cursor}
		var headers http.Header
		version := c.client.ProtocolVersion()
		if sdkmcp.IsModernProtocol(version) {
			params.Meta = &sdkmcp.Meta{}
			params.Meta.SetProtocolVersion(version)
			params.Meta.SetClientInfo(sdkmcp.Implementation{Name: clientName, Version: clientVersion})
			params.Meta.SetClientCapabilities(sdkmcp.ClientCapabilities{})
			headers = make(http.Header)
			for name, value := range sdkmcp.StandardHeaders(version, sdkmcp.MethodToolsList, nil) {
				headers.Set(name, value)
			}
		}
		response, err := c.client.GetTransport().SendRequest(ctx, transport.JSONRPCRequest{
			JSONRPC: sdkmcp.JSONRPC_VERSION,
			ID:      sdkmcp.NewRequestId("cognara-tools-" + uuid.NewString()),
			Method:  string(sdkmcp.MethodToolsList),
			Params:  params,
			Header:  headers,
		})
		if err != nil {
			return nil, nil, transport.NewError(err)
		}
		if response == nil {
			return nil, nil, ErrInvalidResponse
		}
		if response.Error != nil {
			return nil, nil, response.Error.AsError()
		}
		var result struct {
			Tools []struct {
				Name        string          `json:"name"`
				Description string          `json:"description"`
				InputSchema json.RawMessage `json:"inputSchema"`
				Annotations *Annotations    `json:"annotations,omitempty"`
			} `json:"tools"`
			NextCursor string `json:"nextCursor"`
		}
		if err := json.Unmarshal(response.Result, &result); err != nil {
			return nil, nil, fmt.Errorf("%w: tools/list: %v", ErrInvalidResponse, err)
		}
		for _, raw := range result.Tools {
			if strings.TrimSpace(raw.Name) == "" {
				return nil, nil, fmt.Errorf("%w: tool name is empty", ErrInvalidResponse)
			}
			if _, duplicate := schemas[raw.Name]; duplicate {
				return nil, nil, fmt.Errorf("tools/list returned duplicate tool %q", raw.Name)
			}
			if len(raw.InputSchema) > c.cfg.MaxSchemaBytes {
				return nil, nil, fmt.Errorf("tool %q input schema exceeds %d bytes", raw.Name, c.cfg.MaxSchemaBytes)
			}
			if len(raw.InputSchema) == 0 || !json.Valid(raw.InputSchema) {
				return nil, nil, fmt.Errorf("tool %q has an invalid input schema", raw.Name)
			}
			tools = append(tools, Tool{
				Name: raw.Name, Description: raw.Description,
				InputSchema: append(json.RawMessage(nil), raw.InputSchema...), Annotations: raw.Annotations,
			})
			schemas[raw.Name] = append(json.RawMessage(nil), raw.InputSchema...)
			if len(tools) > c.cfg.MaxTools {
				return nil, nil, fmt.Errorf("tools/list exceeded %d tools", c.cfg.MaxTools)
			}
		}
		if result.NextCursor == "" {
			return tools, schemas, nil
		}
		if seenCursors[result.NextCursor] {
			return nil, nil, errors.New("tools/list returned a repeated cursor")
		}
		seenCursors[result.NextCursor] = true
		cursor = result.NextCursor
	}
}

func (c *Client) CallTool(ctx context.Context, name string, arguments map[string]any) (*CallResult, error) {
	if c == nil || c.client == nil || !c.initialized.Load() {
		return nil, ErrNotInitialized
	}
	if strings.TrimSpace(name) == "" {
		return nil, errors.New("MCP tool name is required")
	}
	if arguments == nil {
		arguments = map[string]any{}
	}
	ctx, cancel := withDefaultTimeout(ctx, c.cfg.Timeout)
	defer cancel()

	request := sdkmcp.CallToolRequest{
		Params: sdkmcp.CallToolParams{Name: name, Arguments: arguments},
	}
	if sdkmcp.IsModernProtocol(c.client.ProtocolVersion()) {
		schema, ok := c.toolSchema(name)
		if !ok {
			if _, err := c.ListTools(ctx); err != nil {
				return nil, fmt.Errorf("load tool schema for %q: %w", name, err)
			}
			schema, ok = c.toolSchema(name)
			if !ok {
				return nil, fmt.Errorf("tool %q not found", name)
			}
		}
		rawArguments, err := json.Marshal(request.Params)
		if err != nil {
			return nil, fmt.Errorf("encode MCP arguments: %w", err)
		}
		request.Header = make(http.Header)
		for key, value := range sdkmcp.GenerateParamHeaders(
			&sdkmcp.Tool{Name: name, RawInputSchema: schema},
			rawArguments,
		) {
			request.Header.Set(key, value)
		}
	}
	result, err := c.client.CallTool(ctx, request)
	if err != nil {
		// A transport error can happen after the server accepted and executed
		// the call. Never authorize an automatic replay.
		return nil, fmt.Errorf("%w: %v", ErrToolCallOutcomeUnknown, err)
	}
	if result == nil {
		return nil, ErrInvalidResponse
	}
	return &CallResult{
		Content:           contentItems(result.Content),
		StructuredContent: result.StructuredContent,
		IsError:           result.IsError,
	}, nil
}

func (c *Client) toolSchema(name string) (json.RawMessage, bool) {
	c.schemasMu.RLock()
	defer c.schemasMu.RUnlock()
	schema, ok := c.schemas[name]
	return append(json.RawMessage(nil), schema...), ok
}

func (c *Client) Close() error {
	if c == nil || c.client == nil {
		return nil
	}
	c.initialized.Store(false)
	c.connected.Store(false)
	c.lifecycleMu.Lock()
	if c.lifeCancel != nil {
		c.lifeCancel()
		c.lifeCancel = nil
	}
	c.lifecycleMu.Unlock()
	c.schemasMu.Lock()
	c.schemas = map[string]json.RawMessage{}
	c.schemasMu.Unlock()
	return c.client.Close()
}

func (c *Client) IsConnected() bool {
	return c != nil && c.connected.Load()
}

func (c *Client) ServiceID() string {
	if c == nil {
		return ""
	}
	return c.cfg.ServiceID
}

func contentItems(items []sdkmcp.Content) []ContentItem {
	out := make([]ContentItem, 0, len(items))
	for _, item := range items {
		switch {
		case item == nil:
			continue
		default:
			if text, ok := sdkmcp.AsTextContent(item); ok {
				out = append(out, ContentItem{Type: "text", Text: text.Text})
				continue
			}
			if image, ok := sdkmcp.AsImageContent(item); ok {
				out = append(out, ContentItem{Type: "image", Data: image.Data, MimeType: image.MIMEType})
				continue
			}
			if audio, ok := sdkmcp.AsAudioContent(item); ok {
				out = append(out, ContentItem{Type: "audio", Data: audio.Data, MimeType: audio.MIMEType})
			}
		}
	}
	return out
}

func applyAuthHeaders(headers map[string]string, auth Auth) {
	switch auth.Type {
	case AuthAPIKey:
		if auth.APIKey != "" {
			name := strings.TrimSpace(auth.APIKeyHeader)
			if name == "" {
				name = "X-API-Key"
			}
			headers[name] = auth.APIKey
		}
	case AuthBearer:
		if auth.BearerToken != "" {
			headers["Authorization"] = "Bearer " + auth.BearerToken
		}
	}
	for key, value := range auth.CustomHeaders {
		headers[key] = value
	}
}

func cloneHeaders(source map[string]string) map[string]string {
	out := make(map[string]string, len(source))
	for key, value := range source {
		out[key] = value
	}
	return out
}

func withDefaultTimeout(ctx context.Context, timeout time.Duration) (context.Context, context.CancelFunc) {
	if _, ok := ctx.Deadline(); ok {
		return ctx, func() {}
	}
	return context.WithTimeout(ctx, timeout)
}
