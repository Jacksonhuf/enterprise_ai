// Package llm contains Cognara-owned OpenAI-compatible model protocol types.
//
// The implementation is derived from the pinned WeKnora OpenAI Chat
// Completions adapter, but deliberately excludes provider catalogs, host
// configuration, storage repositories and the broader WeKnora agent runtime.
package llm

import (
	"encoding/json"
	"fmt"
	"math"
	"net/http"
	"time"
)

type Metadata map[string]json.RawMessage

type FunctionCall struct {
	Name      string `json:"name"`
	Arguments string `json:"arguments"`
}

type ToolCall struct {
	ID               string       `json:"id"`
	Type             string       `json:"type"`
	Function         FunctionCall `json:"function"`
	ProviderMetadata Metadata     `json:"provider_metadata,omitempty"`
}

type Tool struct {
	Type     string      `json:"type"`
	Function FunctionDef `json:"function"`
}

type FunctionDef struct {
	Name        string          `json:"name"`
	Description string          `json:"description"`
	Parameters  json.RawMessage `json:"parameters"`
}

type Message struct {
	Role               string     `json:"role"`
	Content            string     `json:"content"`
	Name               string     `json:"name,omitempty"`
	ToolCallID         string     `json:"tool_call_id,omitempty"`
	ToolCalls          []ToolCall `json:"tool_calls,omitempty"`
	ReasoningContent   string     `json:"reasoning_content,omitempty"`
	ReasoningSignature string     `json:"reasoning_signature,omitempty"`
	ReasoningMetadata  Metadata   `json:"reasoning_metadata,omitempty"`
	Images             []string   `json:"images,omitempty"`
}

type Options struct {
	MaxCompletionTokens int
	Temperature         float64
	TopP                float64
	FrequencyPenalty    float64
	PresencePenalty    float64
	Seed                int
	Tools               []Tool
	ToolChoice          string
	ParallelToolCalls   *bool
	RuntimeNotice       string
	Isolated            bool
}

type TokenUsage struct {
	PromptTokens     int `json:"prompt_tokens"`
	CompletionTokens int `json:"completion_tokens"`
	TotalTokens      int `json:"total_tokens"`
	CachedTokens     int `json:"cached_tokens,omitempty"`
	CacheReadTokens  int `json:"cache_read_tokens,omitempty"`
	CacheWriteTokens int `json:"cache_write_tokens,omitempty"`
	CacheMissTokens  int `json:"cache_miss_tokens,omitempty"`
}

type ChatResponse struct {
	Content            string     `json:"content"`
	ReasoningContent   string     `json:"reasoning_content,omitempty"`
	ReasoningSignature string     `json:"reasoning_signature,omitempty"`
	ReasoningMetadata  Metadata   `json:"reasoning_metadata,omitempty"`
	ToolCalls          []ToolCall `json:"tool_calls,omitempty"`
	FinishReason       string     `json:"finish_reason,omitempty"`
	Usage              TokenUsage `json:"usage"`
}

type ResponseType string

const (
	ResponseTypeAnswer   ResponseType = "answer"
	ResponseTypeThinking ResponseType = "thinking"
	ResponseTypeError    ResponseType = "error"
)

const FinishReasonIncomplete = "incomplete"

type StreamEvent struct {
	ResponseType ResponseType
	Content      string
	Done         bool
	ToolCalls    []ToolCall
	Usage        *TokenUsage
	FinishReason string
}

type HTTPError struct {
	StatusCode int
	Body       string
	RetryAfter time.Duration
}

func (e *HTTPError) Error() string {
	if e == nil {
		return ""
	}
	return fmt.Sprintf("model endpoint returned HTTP %d", e.StatusCode)
}

func (e *HTTPError) RetryAfterSeconds() int {
	if e == nil || e.RetryAfter <= 0 {
		return 0
	}
	return int(math.Ceil(e.RetryAfter.Seconds()))
}

type TransportError struct {
	Err error
}

func (e *TransportError) Error() string {
	if e == nil || e.Err == nil {
		return "model transport failed"
	}
	return "model transport failed: " + e.Err.Error()
}

func (e *TransportError) Unwrap() error {
	if e == nil {
		return nil
	}
	return e.Err
}

func retryAfter(resp *http.Response) time.Duration {
	if resp == nil {
		return 0
	}
	raw := resp.Header.Get("Retry-After")
	if raw == "" {
		return 0
	}
	if seconds, err := time.ParseDuration(raw + "s"); err == nil && seconds > 0 {
		return seconds
	}
	if at, err := http.ParseTime(raw); err == nil {
		if delay := time.Until(at); delay > 0 {
			return delay
		}
	}
	return 0
}
