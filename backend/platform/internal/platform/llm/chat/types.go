// Package chat defines Cognara's model-facing request and response contract.
// It intentionally contains no provider catalog, database or host service.
package chat

import (
	"context"
	"encoding/json"
)

type ProviderMetadata map[string]json.RawMessage
type ToolCallMetadata map[string]json.RawMessage

type ImageURL struct {
	URL    string `json:"url"`
	Detail string `json:"detail,omitempty"`
}

type ContentPart struct {
	Type     string    `json:"type"`
	Text     string    `json:"text,omitempty"`
	ImageURL *ImageURL `json:"image_url,omitempty"`
}

type FunctionCall struct {
	Name      string `json:"name"`
	Arguments string `json:"arguments"`
}

type ToolCall struct {
	ID               string           `json:"id"`
	Type             string           `json:"type"`
	Function         FunctionCall     `json:"function"`
	ProviderMetadata ToolCallMetadata `json:"provider_metadata,omitempty"`
}

type LLMToolCall = ToolCall

type FunctionDef struct {
	Name        string          `json:"name"`
	Description string          `json:"description,omitempty"`
	Parameters  json.RawMessage `json:"parameters"`
}

type Tool struct {
	Type     string      `json:"type"`
	Function FunctionDef `json:"function"`
}

type Message struct {
	Role               string           `json:"role"`
	Content            string           `json:"content"`
	Name               string           `json:"name,omitempty"`
	ToolCallID         string           `json:"tool_call_id,omitempty"`
	ToolCalls          []ToolCall       `json:"tool_calls,omitempty"`
	MultiContent       []ContentPart    `json:"multi_content,omitempty"`
	Images             []string         `json:"images,omitempty"`
	ReasoningContent   string           `json:"reasoning_content,omitempty"`
	ReasoningSignature string           `json:"reasoning_signature,omitempty"`
	ReasoningMetadata  ProviderMetadata `json:"reasoning_metadata,omitempty"`
	Kind               string           `json:"-"`
	TurnID             string           `json:"-"`
}

type CacheRetention string

const (
	CacheRetentionNone  CacheRetention = "none"
	CacheRetentionShort CacheRetention = "short"
	CacheRetentionLong  CacheRetention = "long"
)

const MessageKindCompactionSummary = "compaction_summary"

type ChatOptions struct {
	RuntimeNotice      string
	Temperature        float64
	TopP               float64
	Seed               int
	MaxTokens          int
	MaxCompletionTokens int
	FrequencyPenalty   float64
	PresencePenalty    float64
	Tools              []Tool
	ToolChoice         string
	ParallelToolCalls  *bool
	Format             json.RawMessage
	CacheRetention     CacheRetention
	Isolated           bool
}

func (o *ChatOptions) CompletionBudget() int {
	if o == nil {
		return 0
	}
	if o.MaxCompletionTokens > 0 {
		return o.MaxCompletionTokens
	}
	return o.MaxTokens
}

type TokenUsage struct {
	PromptTokens     int
	CompletionTokens int
	TotalTokens      int
	CachedTokens     int
	CacheReadTokens  int
	CacheWriteTokens int
	CacheMissTokens  int
}

type ResponseType string

const (
	ResponseTypeAnswer     ResponseType = "answer"
	ResponseTypeReferences ResponseType = "references"
	ResponseTypeThinking   ResponseType = "thinking"
	ResponseTypeProgress   ResponseType = "progress"
	ResponseTypeToolCall   ResponseType = "tool_call"
	ResponseTypeError      ResponseType = "error"
)

const FinishReasonIncomplete = "incomplete"
const StreamEndedEarlyError = "the model's response ended before it finished"

type ChatResponse struct {
	Content            string
	ReasoningContent   string
	ReasoningSignature string
	ReasoningMetadata  ProviderMetadata
	ToolCalls          []LLMToolCall
	FinishReason       string
	Usage              TokenUsage
}

type StreamResponse struct {
	ResponseType ResponseType
	Content      string
	Done         bool
	ToolCalls    []LLMToolCall
	Usage        *TokenUsage
	FinishReason string
}

type Chat interface {
	Chat(context.Context, []Message, *ChatOptions) (*ChatResponse, error)
	ChatStream(context.Context, []Message, *ChatOptions) (<-chan StreamResponse, error)
	GetModelName() string
	GetModelID() string
}
