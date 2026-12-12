package mcp

import (
	"context"
	"encoding/json"
	"errors"
	"net/http"
	"net/http/httptest"
	"strings"
	"sync/atomic"
	"testing"
	"time"

	sdk "github.com/mark3labs/mcp-go/mcp"
	sdkserver "github.com/mark3labs/mcp-go/server"
)

func TestStreamableHTTPListAndCallTool(t *testing.T) {
	var calls atomic.Int32
	peer := sdkserver.NewMCPServer("cognara-fixture", "1.0.0", sdkserver.WithToolCapabilities(false))
	schema := json.RawMessage(`{
		"type":"object",
		"properties":{"key":{"type":"string"}},
		"required":["key"],
		"x-fixture-root-keyword":true
	}`)
	readOnly, destructive := true, false
	peer.AddTool(
		sdk.Tool{
			Name: "lookup", RawInputSchema: schema,
			Annotations: sdk.ToolAnnotation{ReadOnlyHint: &readOnly, DestructiveHint: &destructive},
		},
		func(_ context.Context, request sdk.CallToolRequest) (*sdk.CallToolResult, error) {
			calls.Add(1)
			return sdk.NewToolResultText("inventory:" + request.GetString("key", "")), nil
		},
	)
	backend := sdkserver.NewStreamableHTTPServer(peer, sdkserver.WithStateLess(true))
	upstream := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.Header.Get("X-API-Key") != "fixture-key" || r.Header.Get("X-Cognara-Test") != "present" {
			t.Errorf("missing MCP authentication headers: %v", r.Header)
		}
		backend.ServeHTTP(w, r)
	}))
	defer upstream.Close()

	client, err := New(Config{
		ServiceID: "inventory", Name: "inventory", URL: upstream.URL,
		Transport: TransportStreamableHTTP, HTTPClient: upstream.Client(),
		Headers: map[string]string{"X-Cognara-Test": "present"},
		Auth:    Auth{Type: AuthAPIKey, APIKey: "fixture-key", APIKeyHeader: "X-API-Key"},
		Timeout: 3 * time.Second,
	})
	if err != nil {
		t.Fatal(err)
	}
	defer func() { _ = client.Close() }()
	if err := client.Connect(context.Background()); err != nil {
		t.Fatal(err)
	}
	initialized, err := client.Initialize(context.Background())
	if err != nil {
		t.Fatal(err)
	}
	if initialized.ProtocolVersion == "" || !initialized.Tools || initialized.ServerName != "cognara-fixture" {
		t.Fatalf("unexpected initialize result: %+v", initialized)
	}
	tools, err := client.ListTools(context.Background())
	if err != nil {
		t.Fatal(err)
	}
	if len(tools) != 1 || tools[0].Name != "lookup" || !tools[0].DeclaresReadOnly() || tools[0].DeclaresDestructive() {
		t.Fatalf("unexpected tools: %+v", tools)
	}
	var schemaObject map[string]any
	if err := json.Unmarshal(tools[0].InputSchema, &schemaObject); err != nil {
		t.Fatal(err)
	}
	if schemaObject["x-fixture-root-keyword"] != true {
		t.Fatalf("raw schema keyword was lost: %s", tools[0].InputSchema)
	}
	result, err := client.CallTool(context.Background(), "lookup", map[string]any{"key": "SO1002"})
	if err != nil {
		t.Fatal(err)
	}
	if result.IsError || len(result.Content) != 1 || result.Content[0].Type != "text" ||
		result.Content[0].Text != "inventory:SO1002" || calls.Load() != 1 {
		t.Fatalf("unexpected call result: %+v calls=%d", result, calls.Load())
	}
}

func TestSSETransportListsAndCallsTool(t *testing.T) {
	peer := sdkserver.NewMCPServer("sse-fixture", "1.0.0", sdkserver.WithToolCapabilities(false))
	peer.AddTool(
		sdk.NewTool("status", sdk.WithReadOnlyHintAnnotation(true)),
		func(context.Context, sdk.CallToolRequest) (*sdk.CallToolResult, error) {
			return sdk.NewToolResultText("ready"), nil
		},
	)
	upstream := httptest.NewServer(sdkserver.NewSSEServer(peer))
	defer upstream.Close()
	client, err := New(Config{
		ServiceID: "status", URL: upstream.URL + "/sse", Transport: TransportSSE,
		HTTPClient: upstream.Client(), Timeout: 3 * time.Second,
	})
	if err != nil {
		t.Fatal(err)
	}
	defer func() { _ = client.Close() }()
	if err := client.Connect(context.Background()); err != nil {
		t.Fatal(err)
	}
	if _, err := client.Initialize(context.Background()); err != nil {
		t.Fatal(err)
	}
	tools, err := client.ListTools(context.Background())
	if err != nil {
		t.Fatal(err)
	}
	if len(tools) != 1 || tools[0].Name != "status" {
		t.Fatalf("unexpected tools: %+v", tools)
	}
	result, err := client.CallTool(context.Background(), "status", nil)
	if err != nil {
		t.Fatal(err)
	}
	if result.IsError || len(result.Content) != 1 || result.Content[0].Text != "ready" {
		t.Fatalf("unexpected call result: %+v", result)
	}
}

func TestToolDirectoryLimitsAndToolErrors(t *testing.T) {
	peer := sdkserver.NewMCPServer("limit-fixture", "1", sdkserver.WithToolCapabilities(false))
	for _, name := range []string{"one", "two", "three"} {
		peer.AddTool(sdk.NewTool(name), func(context.Context, sdk.CallToolRequest) (*sdk.CallToolResult, error) {
			return sdk.NewToolResultError("business failure"), nil
		})
	}
	backend := sdkserver.NewStreamableHTTPServer(peer, sdkserver.WithStateLess(true))
	upstream := httptest.NewServer(backend)
	defer upstream.Close()
	client, err := New(Config{
		URL: upstream.URL, Transport: TransportStreamableHTTP,
		HTTPClient: upstream.Client(), Timeout: 3 * time.Second, MaxTools: 2,
	})
	if err != nil {
		t.Fatal(err)
	}
	defer func() { _ = client.Close() }()
	if err := client.Connect(context.Background()); err != nil {
		t.Fatal(err)
	}
	if _, err := client.Initialize(context.Background()); err != nil {
		t.Fatal(err)
	}
	if _, err := client.ListTools(context.Background()); err == nil || !strings.Contains(err.Error(), "exceeded 2 tools") {
		t.Fatalf("expected bounded directory failure, got %v", err)
	}
}

func TestToolCallTransportFailureIsNotReplaySafe(t *testing.T) {
	peer := sdkserver.NewMCPServer("call-fixture", "1", sdkserver.WithToolCapabilities(false))
	peer.AddTool(
		sdk.NewTool("mutate", sdk.WithReadOnlyHintAnnotation(true)),
		func(context.Context, sdk.CallToolRequest) (*sdk.CallToolResult, error) {
			return sdk.NewToolResultText("ok"), nil
		},
	)
	backend := sdkserver.NewStreamableHTTPServer(peer, sdkserver.WithStateLess(true))
	upstream := httptest.NewServer(backend)
	client, err := New(Config{
		URL: upstream.URL, Transport: TransportStreamableHTTP,
		HTTPClient: upstream.Client(), Timeout: time.Second,
	})
	if err != nil {
		t.Fatal(err)
	}
	defer func() { _ = client.Close() }()
	if err := client.Connect(context.Background()); err != nil {
		t.Fatal(err)
	}
	if _, err := client.Initialize(context.Background()); err != nil {
		t.Fatal(err)
	}
	if _, err := client.ListTools(context.Background()); err != nil {
		t.Fatal(err)
	}
	upstream.Close()
	_, err = client.CallTool(context.Background(), "mutate", map[string]any{})
	if !errors.Is(err, ErrToolCallOutcomeUnknown) {
		t.Fatalf("expected non-replay-safe outcome, got %v", err)
	}
}

func TestRejectsUnsupportedConfiguration(t *testing.T) {
	tests := []struct {
		name string
		cfg  Config
		want error
	}{
		{name: "stdio", cfg: Config{URL: "https://example.com/mcp", Transport: "stdio"}, want: ErrUnsupportedTransport},
		{name: "oauth", cfg: Config{URL: "https://example.com/mcp", Transport: TransportStreamableHTTP, Auth: Auth{Type: AuthOAuth}}, want: ErrOAuthUnsupported},
		{name: "userinfo", cfg: Config{URL: "https://user:secret@example.com/mcp", Transport: TransportStreamableHTTP}},
	}
	for _, test := range tests {
		t.Run(test.name, func(t *testing.T) {
			_, err := New(test.cfg)
			if err == nil {
				t.Fatal("expected configuration rejection")
			}
			if test.want != nil && !errors.Is(err, test.want) {
				t.Fatalf("expected %v, got %v", test.want, err)
			}
		})
	}
}
