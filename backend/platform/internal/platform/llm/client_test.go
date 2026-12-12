package llm

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
	"time"
)

func TestChatSendsToolProtocolAndReturnsUsage(t *testing.T) {
	var request wireRequest
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path != "/v1/chat/completions" || r.Header.Get("Authorization") != "Bearer test-key" {
			t.Errorf("unexpected request: %s %s", r.Method, r.URL.Path)
		}
		if err := json.NewDecoder(r.Body).Decode(&request); err != nil {
			t.Error(err)
		}
		_, _ = fmt.Fprint(w, `{
			"choices":[{
				"message":{
					"content":"",
					"tool_calls":[{"id":"call-1","type":"function","function":{"name":"lookup","arguments":"{\"id\":1}"}}]
				},
				"finish_reason":"tool_calls"
			}],
			"usage":{"prompt_tokens":11,"completion_tokens":3,"total_tokens":14}
		}`)
	}))
	defer server.Close()
	client, err := New(Config{ID: "fixture", Name: "fixture", Model: "model-a", BaseURL: server.URL + "/v1", APIKey: "test-key", HTTP: server.Client()})
	if err != nil {
		t.Fatal(err)
	}
	response, err := client.Chat(context.Background(), []Message{{Role: "user", Content: "lookup"}}, &Options{
		Tools: []Tool{{Type: "function", Function: FunctionDef{Name: "lookup", Parameters: json.RawMessage(`{"type":"object"}`)}}},
	})
	if err != nil {
		t.Fatal(err)
	}
	if len(request.Messages) != 1 || len(request.Tools) != 1 || request.Stream {
		t.Fatalf("unexpected request: %+v", request)
	}
	if response.FinishReason != "tool_calls" || len(response.ToolCalls) != 1 || response.ToolCalls[0].Function.Name != "lookup" || response.Usage.TotalTokens != 14 {
		t.Fatalf("unexpected response: %+v", response)
	}
}

func TestChatStreamAssemblesContentToolCallsAndUsage(t *testing.T) {
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
		w.Header().Set("Content-Type", "text/event-stream")
		chunks := []string{
			`{"choices":[{"delta":{"content":"checking "}}]}`,
			`{"choices":[{"delta":{"tool_calls":[{"index":0,"id":"call-1","type":"function","function":{"name":"lookup","arguments":"{\"id\":"}}]}}]}`,
			`{"choices":[{"delta":{"tool_calls":[{"index":0,"function":{"arguments":"1}"}}]}}]}`,
			`{"choices":[{"delta":{},"finish_reason":"tool_calls"}],"usage":{"prompt_tokens":8,"completion_tokens":2,"total_tokens":10}}`,
		}
		for _, chunk := range chunks {
			_, _ = fmt.Fprintf(w, "data: %s\n\n", chunk)
		}
		_, _ = fmt.Fprint(w, "data: [DONE]\n\n")
	}))
	defer server.Close()
	client, err := New(Config{ID: "fixture", Name: "fixture", Model: "model-a", BaseURL: server.URL, APIKey: "test-key", HTTP: server.Client(), IncludeStreamUsage: true})
	if err != nil {
		t.Fatal(err)
	}
	events, err := client.ChatStream(context.Background(), []Message{{Role: "user", Content: "lookup"}}, nil)
	if err != nil {
		t.Fatal(err)
	}
	var content strings.Builder
	var final StreamEvent
	for event := range events {
		content.WriteString(event.Content)
		final = event
	}
	if content.String() != "checking " || !final.Done || final.FinishReason != "tool_calls" ||
		len(final.ToolCalls) != 1 || final.ToolCalls[0].Function.Arguments != `{"id":1}` ||
		final.Usage == nil || final.Usage.TotalTokens != 10 {
		t.Fatalf("content=%q final=%+v", content.String(), final)
	}
}

func TestUnauthorizedReturnsTypedHTTPError(t *testing.T) {
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
		w.Header().Set("Retry-After", "2")
		w.WriteHeader(http.StatusUnauthorized)
		_, _ = fmt.Fprint(w, `{"error":{"message":"secret provider detail"}}`)
	}))
	defer server.Close()
	client, err := New(Config{ID: "fixture", Name: "fixture", Model: "model-a", BaseURL: server.URL, APIKey: "test-key", HTTP: server.Client()})
	if err != nil {
		t.Fatal(err)
	}
	_, err = client.Chat(context.Background(), []Message{{Role: "user", Content: "hello"}}, nil)
	var httpErr *HTTPError
	if !errors.As(err, &httpErr) || httpErr.StatusCode != http.StatusUnauthorized || httpErr.RetryAfterSeconds() != 2 {
		t.Fatalf("unexpected error: %#v", err)
	}
}

func TestChatReturnsTypedHTTPFailuresAndUnknownUsage(t *testing.T) {
	tests := []struct {
		name       string
		statusCode int
		retryAfter string
		wantRetry  int
	}{
		{name: "rate_limited", statusCode: http.StatusTooManyRequests, retryAfter: "3", wantRetry: 3},
		{name: "upstream_unavailable", statusCode: http.StatusServiceUnavailable},
	}
	for _, test := range tests {
		t.Run(test.name, func(t *testing.T) {
			server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
				if test.retryAfter != "" {
					w.Header().Set("Retry-After", test.retryAfter)
				}
				w.WriteHeader(test.statusCode)
				_, _ = fmt.Fprint(w, `{"error":{"message":"provider detail must not escape"}}`)
			}))
			defer server.Close()
			client, err := New(Config{Model: "model-a", BaseURL: server.URL, APIKey: "test-key", HTTP: server.Client()})
			if err != nil {
				t.Fatal(err)
			}
			_, err = client.Chat(context.Background(), []Message{{Role: "user", Content: "hello"}}, nil)
			var httpErr *HTTPError
			if !errors.As(err, &httpErr) || httpErr.StatusCode != test.statusCode || httpErr.RetryAfterSeconds() != test.wantRetry {
				t.Fatalf("unexpected error: %#v", err)
			}
			if strings.Contains(err.Error(), "provider detail") {
				t.Fatalf("upstream response body leaked in error: %v", err)
			}
		})
	}

	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
		_, _ = fmt.Fprint(w, `{"choices":[{"message":{"content":"ok"},"finish_reason":"stop"}]}`)
	}))
	defer server.Close()
	client, err := New(Config{Model: "model-a", BaseURL: server.URL, APIKey: "test-key", HTTP: server.Client()})
	if err != nil {
		t.Fatal(err)
	}
	response, err := client.Chat(context.Background(), []Message{{Role: "user", Content: "hello"}}, nil)
	if err != nil {
		t.Fatal(err)
	}
	if response.Usage != (TokenUsage{}) {
		t.Fatalf("missing usage must remain zero for runtime UNKNOWN classification: %+v", response.Usage)
	}
}

func TestChatPreservesTimeoutAndCancellation(t *testing.T) {
	release := make(chan struct{})
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		select {
		case <-r.Context().Done():
		case <-release:
		}
	}))
	defer func() {
		close(release)
		server.Close()
	}()
	client, err := New(Config{Model: "model-a", BaseURL: server.URL, APIKey: "test-key", HTTP: server.Client()})
	if err != nil {
		t.Fatal(err)
	}

	t.Run("deadline", func(t *testing.T) {
		ctx, cancel := context.WithTimeout(context.Background(), 20*time.Millisecond)
		defer cancel()
		_, err := client.Chat(ctx, []Message{{Role: "user", Content: "slow"}}, nil)
		if !errors.Is(err, context.DeadlineExceeded) {
			t.Fatalf("expected deadline exceeded, got %v", err)
		}
	})

	t.Run("cancel", func(t *testing.T) {
		ctx, cancel := context.WithCancel(context.Background())
		cancel()
		_, err := client.Chat(ctx, []Message{{Role: "user", Content: "cancel"}}, nil)
		if !errors.Is(err, context.Canceled) {
			t.Fatalf("expected canceled, got %v", err)
		}
	})
}

func TestChatStreamReportsMalformedChunkAsInterrupted(t *testing.T) {
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
		w.Header().Set("Content-Type", "text/event-stream")
		_, _ = fmt.Fprint(w, "data: {not-json}\n\n")
	}))
	defer server.Close()
	client, err := New(Config{Model: "model-a", BaseURL: server.URL, APIKey: "test-key", HTTP: server.Client()})
	if err != nil {
		t.Fatal(err)
	}
	events, err := client.ChatStream(context.Background(), []Message{{Role: "user", Content: "stream"}}, nil)
	if err != nil {
		t.Fatal(err)
	}
	var final StreamEvent
	for event := range events {
		final = event
	}
	if final.ResponseType != ResponseTypeError || !final.Done || final.Content != "invalid model stream response" {
		t.Fatalf("unexpected final stream event: %+v", final)
	}
}

func TestChatStreamStopsAtDoneSentinelWithoutWaitingForEOF(t *testing.T) {
	release := make(chan struct{})
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
		w.Header().Set("Content-Type", "text/event-stream")
		_, _ = fmt.Fprint(w, "data: [DONE]\n\n")
		if flusher, ok := w.(http.Flusher); ok {
			flusher.Flush()
		}
		<-release
	}))
	defer func() {
		close(release)
		server.Close()
	}()
	client, err := New(Config{Model: "model-a", BaseURL: server.URL, APIKey: "test-key", HTTP: server.Client()})
	if err != nil {
		t.Fatal(err)
	}
	ctx, cancel := context.WithTimeout(context.Background(), 500*time.Millisecond)
	defer cancel()
	events, err := client.ChatStream(ctx, []Message{{Role: "user", Content: "stream"}}, nil)
	if err != nil {
		t.Fatal(err)
	}
	final, ok := <-events
	if !ok || !final.Done || final.FinishReason != "" {
		t.Fatalf("unexpected done event: %+v", final)
	}
}
