package llm

import (
	"bufio"
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"io"
	"net/http"
	"net/url"
	"sort"
	"strings"
	"time"
)

const (
	defaultChatTimeout   = 300 * time.Second
	defaultStreamTimeout = 600 * time.Second
	maxResponseBytes     = 64 << 20
)

type Config struct {
	ID                 string
	Name               string
	Model              string
	BaseURL            string
	APIKey             string
	HTTP               *http.Client
	IncludeStreamUsage bool
}

type Client struct {
	cfg Config
}

func New(cfg Config) (*Client, error) {
	u, err := url.Parse(strings.TrimSpace(cfg.BaseURL))
	if err != nil || u == nil || u.Host == "" || (u.Scheme != "http" && u.Scheme != "https") || u.User != nil {
		return nil, errors.New("invalid model base URL")
	}
	if strings.TrimSpace(cfg.Model) == "" || strings.TrimSpace(cfg.APIKey) == "" {
		return nil, errors.New("model and API key are required")
	}
	if cfg.HTTP == nil {
		cfg.HTTP = &http.Client{}
	}
	cfg.BaseURL = strings.TrimRight(cfg.BaseURL, "/")
	return &Client{cfg: cfg}, nil
}

func (c *Client) GetModelName() string { return c.cfg.Model }
func (c *Client) GetModelID() string   { return c.cfg.ID }

type wireRequest struct {
	Model               string         `json:"model"`
	Messages            []wireMessage  `json:"messages"`
	Stream              bool           `json:"stream,omitempty"`
	StreamOptions       map[string]any `json:"stream_options,omitempty"`
	MaxCompletionTokens int            `json:"max_completion_tokens,omitempty"`
	Temperature         *float64       `json:"temperature,omitempty"`
	TopP                *float64       `json:"top_p,omitempty"`
	FrequencyPenalty    *float64       `json:"frequency_penalty,omitempty"`
	PresencePenalty     *float64       `json:"presence_penalty,omitempty"`
	Seed                *int           `json:"seed,omitempty"`
	Tools               []Tool         `json:"tools,omitempty"`
	ToolChoice          any            `json:"tool_choice,omitempty"`
	ParallelToolCalls   *bool          `json:"parallel_tool_calls,omitempty"`
}

type wireMessage struct {
	Role               string          `json:"role"`
	Content            any             `json:"content,omitempty"`
	Name               string          `json:"name,omitempty"`
	ToolCallID         string          `json:"tool_call_id,omitempty"`
	ToolCalls          []ToolCall      `json:"tool_calls,omitempty"`
	ReasoningContent   string          `json:"reasoning_content,omitempty"`
	Images             []string        `json:"-"`
}

type wireUsage struct {
	PromptTokens            int `json:"prompt_tokens"`
	CompletionTokens        int `json:"completion_tokens"`
	TotalTokens             int `json:"total_tokens"`
	PromptCacheHitTokens    int `json:"prompt_cache_hit_tokens"`
	PromptCacheMissTokens   int `json:"prompt_cache_miss_tokens"`
	PromptTokensDetails     struct {
		CachedTokens int `json:"cached_tokens"`
	} `json:"prompt_tokens_details"`
}

func usageFromWire(u *wireUsage) TokenUsage {
	if u == nil {
		return TokenUsage{}
	}
	read := u.PromptTokensDetails.CachedTokens
	if read == 0 {
		read = u.PromptCacheHitTokens
	}
	return TokenUsage{
		PromptTokens: u.PromptTokens, CompletionTokens: u.CompletionTokens,
		TotalTokens: u.TotalTokens, CachedTokens: read, CacheReadTokens: read,
		CacheMissTokens: u.PromptCacheMissTokens,
	}
}

type wireChoice struct {
	Message struct {
		Content          any           `json:"content"`
		ReasoningContent string        `json:"reasoning_content"`
		ToolCalls        []wireToolRaw `json:"tool_calls"`
	} `json:"message"`
	Delta struct {
		Content          string        `json:"content"`
		ReasoningContent string        `json:"reasoning_content"`
		ToolCalls        []wireToolRaw `json:"tool_calls"`
	} `json:"delta"`
	FinishReason string `json:"finish_reason"`
}

type wireToolRaw struct {
	Index    *int   `json:"index,omitempty"`
	ID       string `json:"id"`
	Type     string `json:"type"`
	Function struct {
		Name      string `json:"name"`
		Arguments string `json:"arguments"`
	} `json:"function"`
}

type wireResponse struct {
	Choices []wireChoice `json:"choices"`
	Usage   *wireUsage   `json:"usage,omitempty"`
	Error   *struct {
		Message string `json:"message"`
		Code    any    `json:"code"`
	} `json:"error,omitempty"`
}

func (c *Client) Chat(ctx context.Context, messages []Message, opts *Options) (*ChatResponse, error) {
	ctx, cancel := withDefaultTimeout(ctx, defaultChatTimeout)
	defer cancel()
	req, err := c.newRequest(ctx, messages, opts, false)
	if err != nil {
		return nil, err
	}
	resp, err := c.do(req)
	if err != nil {
		return nil, err
	}
	defer resp.Body.Close()
	raw, err := io.ReadAll(io.LimitReader(resp.Body, maxResponseBytes+1))
	if err != nil {
		return nil, &TransportError{Err: err}
	}
	if len(raw) > maxResponseBytes {
		return nil, errors.New("model response exceeds limit")
	}
	var payload wireResponse
	if err := json.Unmarshal(raw, &payload); err != nil {
		return nil, errors.New("invalid model response")
	}
	if payload.Error != nil {
		return nil, errors.New("model endpoint returned an error")
	}
	if len(payload.Choices) == 0 {
		return nil, errors.New("model response has no choices")
	}
	choice := payload.Choices[0]
	out := &ChatResponse{
		Content: contentString(choice.Message.Content), ReasoningContent: choice.Message.ReasoningContent,
		FinishReason: choice.FinishReason, Usage: usageFromWire(payload.Usage),
	}
	for _, rawCall := range choice.Message.ToolCalls {
		out.ToolCalls = append(out.ToolCalls, toolCallFromWire(rawCall))
	}
	return out, nil
}

func (c *Client) ChatStream(ctx context.Context, messages []Message, opts *Options) (<-chan StreamEvent, error) {
	ctx, cancel := withDefaultTimeout(ctx, defaultStreamTimeout)
	req, err := c.newRequest(ctx, messages, opts, true)
	if err != nil {
		cancel()
		return nil, err
	}
	resp, err := c.do(req)
	if err != nil {
		cancel()
		return nil, err
	}
	events := make(chan StreamEvent)
	go func() {
		defer cancel()
		defer close(events)
		defer resp.Body.Close()
		c.readStream(ctx, resp.Body, events)
	}()
	return events, nil
}

func withDefaultTimeout(ctx context.Context, timeout time.Duration) (context.Context, context.CancelFunc) {
	if _, ok := ctx.Deadline(); ok {
		return ctx, func() {}
	}
	return context.WithTimeout(ctx, timeout)
}

func (c *Client) newRequest(ctx context.Context, messages []Message, opts *Options, stream bool) (*http.Request, error) {
	wireMessages := make([]wireMessage, 0, len(messages)+1)
	for _, msg := range messages {
		content := msg.Content
		var encoded any = content
		if len(msg.Images) > 0 {
			parts := make([]map[string]any, 0, len(msg.Images)+1)
			for _, image := range msg.Images {
				parts = append(parts, map[string]any{"type": "image_url", "image_url": map[string]string{"url": image}})
			}
			parts = append(parts, map[string]any{"type": "text", "text": content})
			encoded = parts
		} else if content == "" && len(msg.ToolCalls) > 0 {
			encoded = ""
		}
		wireMessages = append(wireMessages, wireMessage{
			Role: msg.Role, Content: encoded, Name: msg.Name, ToolCallID: msg.ToolCallID,
			ToolCalls: msg.ToolCalls, ReasoningContent: msg.ReasoningContent,
		})
	}
	if opts != nil && strings.TrimSpace(opts.RuntimeNotice) != "" {
		wireMessages = append(wireMessages, wireMessage{Role: "system", Content: opts.RuntimeNotice})
	}
	body := wireRequest{Model: c.cfg.Model, Messages: wireMessages, Stream: stream}
	if stream && c.cfg.IncludeStreamUsage {
		body.StreamOptions = map[string]any{"include_usage": true}
	}
	if opts != nil {
		body.MaxCompletionTokens = opts.MaxCompletionTokens
		if opts.Temperature > 0 || opts.Isolated {
			v := opts.Temperature
			if opts.Isolated {
				v = 0
			}
			body.Temperature = &v
		}
		if opts.TopP > 0 {
			v := opts.TopP
			body.TopP = &v
		}
		if opts.FrequencyPenalty > 0 {
			v := opts.FrequencyPenalty
			body.FrequencyPenalty = &v
		}
		if opts.PresencePenalty > 0 {
			v := opts.PresencePenalty
			body.PresencePenalty = &v
		}
		if opts.Seed > 0 {
			v := opts.Seed
			body.Seed = &v
		}
		body.Tools = opts.Tools
		body.ParallelToolCalls = opts.ParallelToolCalls
		switch opts.ToolChoice {
		case "", "auto", "none", "required":
			if opts.ToolChoice != "" {
				body.ToolChoice = opts.ToolChoice
			}
		default:
			body.ToolChoice = map[string]any{
				"type": "function", "function": map[string]string{"name": opts.ToolChoice},
			}
		}
	}
	raw, err := json.Marshal(body)
	if err != nil {
		return nil, err
	}
	req, err := http.NewRequestWithContext(ctx, http.MethodPost, c.cfg.BaseURL+"/chat/completions", bytes.NewReader(raw))
	if err != nil {
		return nil, err
	}
	req.Header.Set("Authorization", "Bearer "+c.cfg.APIKey)
	req.Header.Set("Content-Type", "application/json")
	req.Header.Set("Accept", "text/event-stream")
	return req, nil
}

func (c *Client) do(req *http.Request) (*http.Response, error) {
	resp, err := c.cfg.HTTP.Do(req)
	if err != nil {
		return nil, &TransportError{Err: err}
	}
	if resp.StatusCode >= 200 && resp.StatusCode < 300 {
		return resp, nil
	}
	defer resp.Body.Close()
	_, _ = io.Copy(io.Discard, io.LimitReader(resp.Body, 8<<10))
	return nil, &HTTPError{StatusCode: resp.StatusCode, RetryAfter: retryAfter(resp)}
}

func (c *Client) readStream(ctx context.Context, body io.Reader, events chan<- StreamEvent) {
	scanner := bufio.NewScanner(body)
	scanner.Buffer(make([]byte, 64<<10), 2<<20)
	toolCalls := map[int]*ToolCall{}
	var usage *TokenUsage
	finishReason := ""
	sawDone := false
	for scanner.Scan() {
		if ctx.Err() != nil {
			return
		}
		line := strings.TrimSpace(scanner.Text())
		if !strings.HasPrefix(line, "data:") {
			continue
		}
		data := strings.TrimSpace(strings.TrimPrefix(line, "data:"))
		if data == "" {
			continue
		}
		if data == "[DONE]" {
			sawDone = true
			break
		}
		var chunk wireResponse
		if err := json.Unmarshal([]byte(data), &chunk); err != nil {
			sendEvent(ctx, events, StreamEvent{ResponseType: ResponseTypeError, Content: "invalid model stream response", Done: true})
			return
		}
		if chunk.Error != nil {
			sendEvent(ctx, events, StreamEvent{ResponseType: ResponseTypeError, Content: "model stream returned an error", Done: true})
			return
		}
		if chunk.Usage != nil {
			u := usageFromWire(chunk.Usage)
			usage = &u
		}
		for _, choice := range chunk.Choices {
			if choice.Delta.ReasoningContent != "" {
				sendEvent(ctx, events, StreamEvent{ResponseType: ResponseTypeThinking, Content: choice.Delta.ReasoningContent})
			}
			if choice.Delta.Content != "" {
				sendEvent(ctx, events, StreamEvent{ResponseType: ResponseTypeAnswer, Content: choice.Delta.Content})
			}
			for _, rawCall := range choice.Delta.ToolCalls {
				index := 0
				if rawCall.Index != nil {
					index = *rawCall.Index
				}
				call := toolCalls[index]
				if call == nil {
					call = &ToolCall{Type: "function"}
					toolCalls[index] = call
				}
				if rawCall.ID != "" {
					call.ID = rawCall.ID
				}
				if rawCall.Type != "" {
					call.Type = rawCall.Type
				}
				if rawCall.Function.Name != "" && call.Function.Name != rawCall.Function.Name {
					call.Function.Name += rawCall.Function.Name
				}
				call.Function.Arguments += rawCall.Function.Arguments
			}
			if choice.FinishReason != "" {
				finishReason = choice.FinishReason
			}
		}
	}
	if err := scanner.Err(); err != nil {
		sendEvent(ctx, events, StreamEvent{ResponseType: ResponseTypeError, Content: "model stream interrupted", Done: true, Usage: usage, FinishReason: FinishReasonIncomplete})
		return
	}
	if finishReason == "" && !sawDone {
		finishReason = FinishReasonIncomplete
	}
	sendEvent(ctx, events, StreamEvent{
		ResponseType: ResponseTypeAnswer, Done: true, ToolCalls: orderedToolCalls(toolCalls),
		Usage: usage, FinishReason: finishReason,
	})
}

func sendEvent(ctx context.Context, ch chan<- StreamEvent, event StreamEvent) bool {
	select {
	case ch <- event:
		return true
	case <-ctx.Done():
		return false
	}
}

func orderedToolCalls(calls map[int]*ToolCall) []ToolCall {
	indices := make([]int, 0, len(calls))
	for index := range calls {
		indices = append(indices, index)
	}
	sort.Ints(indices)
	out := make([]ToolCall, 0, len(indices))
	for _, index := range indices {
		if call := calls[index]; call != nil {
			out = append(out, *call)
		}
	}
	return out
}

func contentString(raw any) string {
	switch value := raw.(type) {
	case string:
		return value
	case []any:
		var b strings.Builder
		for _, part := range value {
			if item, ok := part.(map[string]any); ok && item["type"] == "text" {
				text, _ := item["text"].(string)
				b.WriteString(text)
			}
		}
		return b.String()
	default:
		return ""
	}
}

func toolCallFromWire(raw wireToolRaw) ToolCall {
	callType := raw.Type
	if callType == "" {
		callType = "function"
	}
	return ToolCall{
		ID: raw.ID, Type: callType,
		Function: FunctionCall{Name: raw.Function.Name, Arguments: raw.Function.Arguments},
	}
}

func isUnauthorized(err error) bool {
	var httpErr *HTTPError
	return errors.As(err, &httpErr) && httpErr.StatusCode == http.StatusUnauthorized
}
