// Package mcp contains Cognara's transport-neutral MCP client.
//
// The package owns protocol negotiation, tool discovery and tool invocation.
// Service registration, tenant/application scope, approval policy, credentials
// at rest and audit remain responsibilities of the caller.
package mcp

import (
	"encoding/json"
	"errors"
	"net/http"
	"time"
)

type Transport string

const (
	TransportStreamableHTTP Transport = "http-streamable"
	TransportSSE            Transport = "sse"
)

type AuthType string

const (
	AuthNone    AuthType = ""
	AuthAPIKey  AuthType = "api_key"
	AuthBearer  AuthType = "bearer"
	AuthOAuth   AuthType = "oauth"
)

var (
	ErrUnsupportedTransport  = errors.New("unsupported MCP transport")
	ErrOAuthUnsupported      = errors.New("MCP OAuth must be resolved by the caller")
	ErrNotConnected          = errors.New("MCP client not connected")
	ErrNotInitialized        = errors.New("MCP client not initialized")
	ErrInvalidResponse       = errors.New("invalid MCP response")
	ErrToolCallOutcomeUnknown = errors.New("MCP tool execution outcome is unknown")
)

type Auth struct {
	Type         AuthType
	APIKey       string
	APIKeyHeader string
	BearerToken  string
	CustomHeaders map[string]string
}

type Config struct {
	ServiceID string
	Name      string
	URL       string
	Transport Transport
	Headers   map[string]string
	Auth      Auth
	Timeout   time.Duration
	// HTTPClient is dependency injection for tests. When nil, the client uses
	// an unbounded transport client and enforces operation deadlines by context.
	HTTPClient *http.Client

	MaxToolPages   int
	MaxTools       int
	MaxSchemaBytes int
}

type InitializeResult struct {
	ProtocolVersion string
	ServerName      string
	ServerVersion   string
	Instructions    string
	Tools           bool
	Resources       bool
}

type Annotations struct {
	ReadOnlyHint    *bool `json:"readOnlyHint,omitempty"`
	DestructiveHint *bool `json:"destructiveHint,omitempty"`
}

type Tool struct {
	Name        string          `json:"name"`
	Description string          `json:"description,omitempty"`
	InputSchema json.RawMessage `json:"inputSchema"`
	Annotations *Annotations    `json:"annotations,omitempty"`
}

func (t Tool) DeclaresReadOnly() bool {
	return t.Annotations != nil && t.Annotations.ReadOnlyHint != nil && *t.Annotations.ReadOnlyHint
}

func (t Tool) DeclaresDestructive() bool {
	return t.Annotations != nil && t.Annotations.DestructiveHint != nil && *t.Annotations.DestructiveHint
}

type ContentItem struct {
	Type     string
	Text     string
	Data     string
	MimeType string
	URI      string
}

type CallResult struct {
	Content           []ContentItem
	StructuredContent any
	IsError           bool
}
