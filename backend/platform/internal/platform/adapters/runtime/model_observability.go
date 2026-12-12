package runtime

import (
	"context"
	"errors"
	"fmt"
	"github.com/Tencent/WeKnora/internal/platform/llm"
	chat "github.com/Tencent/WeKnora/internal/models/chat"
	"github.com/Tencent/WeKnora/internal/types"
	"io"
	"math"
	"net"
	"net/http"
	"os"
	"strings"
	"sync"
	"time"
)

const (
	defaultTestTimeout   = 15 * time.Second
	maxTestTimeoutSecond = 120
	maxSecretFileBytes   = 4096
)

// UsageStatus indicates whether the upstream model provider reported token usage.
type UsageStatus string

const (
	UsageStatusReported UsageStatus = "REPORTED"
	UsageStatusUnknown  UsageStatus = "UNKNOWN"
)

// ProviderUsage represents provider-reported token usage. When Status is UNKNOWN,
// token counters remain nil so callers never mistake absent telemetry for zero.
type ProviderUsage struct {
	Status           UsageStatus `json:"status"`
	PromptTokens     *int        `json:"prompt_tokens,omitempty"`
	CompletionTokens *int        `json:"completion_tokens,omitempty"`
	TotalTokens      *int        `json:"total_tokens,omitempty"`
	Rounds           int         `json:"rounds,omitempty"`
	ReportedRounds   int         `json:"reported_rounds,omitempty"`
}

// ModelErrorKind is a fixed, secret-free classification of model request failures.
type ModelErrorKind string

const (
	ModelErrorMissingCredential ModelErrorKind = "MISSING_CREDENTIAL"
	ModelErrorAuthFailed        ModelErrorKind = "AUTH_FAILED"
	ModelErrorRateLimited       ModelErrorKind = "RATE_LIMITED"
	ModelErrorTimeout           ModelErrorKind = "TIMEOUT"
	ModelErrorCanceled          ModelErrorKind = "CANCELED"
	ModelErrorUpstream          ModelErrorKind = "UPSTREAM_UNAVAILABLE"
	ModelErrorEmptyResponse     ModelErrorKind = "EMPTY_RESPONSE"
	ModelErrorStreamInterrupted ModelErrorKind = "STREAM_INTERRUPTED"
	ModelErrorInvalidResponse   ModelErrorKind = "INVALID_RESPONSE"
)

// ModelError is a sanitized, structured model failure that never embeds secrets
// or raw upstream error bodies.
type ModelError struct {
	Kind       ModelErrorKind
	HTTPStatus int
	RetryAfter time.Duration
	Retryable  bool
}

func (e *ModelError) Error() string {
	if e == nil {
		return ""
	}
	if e.HTTPStatus > 0 {
		return fmt.Sprintf("model request failed: %s (http %d)", e.Kind, e.HTTPStatus)
	}
	return fmt.Sprintf("model request failed: %s", e.Kind)
}

// RetryAfterSeconds returns the ceiling of RetryAfter in whole seconds.
func (e *ModelError) RetryAfterSeconds() int {
	if e == nil || e.RetryAfter <= 0 {
		return 0
	}
	return int(math.Ceil(e.RetryAfter.Seconds()))
}

// ModelProbeResult holds the sanitized result of a model connection test.
type ModelProbeResult struct {
	Status        string         `json:"status"`
	Usage         ProviderUsage  `json:"usage"`
	FailureReason ModelErrorKind `json:"failure_reason,omitempty"`
	RetryAfterSec int            `json:"retry_after_seconds,omitempty"`
}

// UsageFromTokenUsage converts a wire TokenUsage into an explicit ProviderUsage.
// Missing or all-zero counters are classified as UNKNOWN rather than zero-reported.
func UsageFromTokenUsage(u types.TokenUsage) ProviderUsage {
	if u.PromptTokens <= 0 && u.CompletionTokens <= 0 && u.TotalTokens <= 0 {
		return ProviderUsage{Status: UsageStatusUnknown}
	}
	prompt := max(0, u.PromptTokens)
	completion := max(0, u.CompletionTokens)
	total := u.TotalTokens
	if total <= 0 {
		total = prompt + completion
	}
	return ProviderUsage{
		Status:           UsageStatusReported,
		PromptTokens:     &prompt,
		CompletionTokens: &completion,
		TotalTokens:      &total,
	}
}

// ClassifyModelError maps any upstream/transport/context error into a secret-free ModelError.
func ClassifyModelError(ctx context.Context, err error) *ModelError {
	if err == nil {
		return nil
	}
	var existing *ModelError
	if errors.As(err, &existing) {
		return existing
	}
	if errors.Is(err, context.Canceled) || (ctx != nil && errors.Is(ctx.Err(), context.Canceled)) {
		return &ModelError{Kind: ModelErrorCanceled, Retryable: false}
	}
	if errors.Is(err, context.DeadlineExceeded) || (ctx != nil && errors.Is(ctx.Err(), context.DeadlineExceeded)) {
		return &ModelError{Kind: ModelErrorTimeout, Retryable: true}
	}
	var httpErr *llm.HTTPError
	if errors.As(err, &httpErr) {
		switch {
		case httpErr.StatusCode == http.StatusUnauthorized || httpErr.StatusCode == http.StatusForbidden:
			return &ModelError{Kind: ModelErrorAuthFailed, HTTPStatus: httpErr.StatusCode, Retryable: false}
		case httpErr.StatusCode == http.StatusTooManyRequests:
			return &ModelError{Kind: ModelErrorRateLimited, HTTPStatus: httpErr.StatusCode, RetryAfter: httpErr.RetryAfter, Retryable: true}
		case httpErr.StatusCode == http.StatusRequestTimeout || httpErr.StatusCode == http.StatusGatewayTimeout:
			return &ModelError{Kind: ModelErrorTimeout, HTTPStatus: httpErr.StatusCode, Retryable: true}
		case httpErr.StatusCode >= 500:
			return &ModelError{Kind: ModelErrorUpstream, HTTPStatus: httpErr.StatusCode, Retryable: true}
		default:
			return &ModelError{Kind: ModelErrorInvalidResponse, HTTPStatus: httpErr.StatusCode, Retryable: false}
		}
	}
	var netErr net.Error
	if errors.As(err, &netErr) && netErr.Timeout() {
		return &ModelError{Kind: ModelErrorTimeout, Retryable: true}
	}
	var transportErr *llm.TransportError
	if errors.As(err, &transportErr) {
		if errors.Is(transportErr.Err, context.Canceled) {
			return &ModelError{Kind: ModelErrorCanceled, Retryable: false}
		}
		if errors.Is(transportErr.Err, context.DeadlineExceeded) {
			return &ModelError{Kind: ModelErrorTimeout, Retryable: true}
		}
		return &ModelError{Kind: ModelErrorUpstream, Retryable: true}
	}
	msg := err.Error()
	if strings.Contains(msg, "API stream error") || strings.Contains(msg, "decode stream chunk") || errors.Is(err, io.ErrUnexpectedEOF) {
		return &ModelError{Kind: ModelErrorStreamInterrupted, Retryable: true}
	}
	return &ModelError{Kind: ModelErrorUpstream, Retryable: false}
}

// RedactSecrets replaces any supplied secret values (and Bearer forms) with [REDACTED].
func RedactSecrets(text string, secrets ...string) string {
	out := text
	for _, secret := range secrets {
		s := strings.TrimSpace(secret)
		if s == "" {
			continue
		}
		out = strings.ReplaceAll(out, "Bearer "+s, "Bearer [REDACTED]")
		out = strings.ReplaceAll(out, s, "[REDACTED]")
	}
	return out
}

func readSecretFile(path string) string {
	path = strings.TrimSpace(path)
	if path == "" {
		return ""
	}
	info, err := os.Stat(path)
	if err != nil || info.IsDir() || info.Size() > maxSecretFileBytes {
		return ""
	}
	f, err := os.Open(path)
	if err != nil {
		return ""
	}
	defer f.Close()
	raw, err := io.ReadAll(io.LimitReader(f, maxSecretFileBytes+1))
	if err != nil || len(raw) > maxSecretFileBytes {
		return ""
	}
	return strings.TrimSpace(string(raw))
}

// resolveSecrets loads active candidate API keys fresh on every call without caching plaintext secrets.
// Precedence: mounted secret file (APIKeyFileEnv) -> primary env (APIKeyEnv) -> rotation fallback (PreviousAPIKeyEnv).
func resolveSecrets(c ModelConfig) []string {
	var candidates []string
	add := func(v string) {
		v = strings.TrimSpace(v)
		if v == "" {
			return
		}
		for _, existing := range candidates {
			if existing == v {
				return
			}
		}
		candidates = append(candidates, v)
	}
	if c.APIKeyFileEnv != "" {
		add(readSecretFile(os.Getenv(c.APIKeyFileEnv)))
	}
	if c.APIKeyEnv != "" {
		add(os.Getenv(c.APIKeyEnv))
	}
	if c.PreviousAPIKeyEnv != "" {
		add(os.Getenv(c.PreviousAPIKeyEnv))
	}
	return candidates
}

type usageAccumulator struct {
	mu               sync.Mutex
	rounds           int
	reportedRounds   int
	promptTokens     int
	completionTokens int
	totalTokens      int
	lastErr          *ModelError
}

func (u *usageAccumulator) RecordRound(usage ProviderUsage) {
	if u == nil {
		return
	}
	u.mu.Lock()
	defer u.mu.Unlock()
	u.rounds++
	if usage.Status == UsageStatusReported && usage.PromptTokens != nil && usage.CompletionTokens != nil && usage.TotalTokens != nil {
		u.reportedRounds++
		u.promptTokens += *usage.PromptTokens
		u.completionTokens += *usage.CompletionTokens
		u.totalTokens += *usage.TotalTokens
	}
}

func (u *usageAccumulator) RecordError(err *ModelError) {
	if u == nil || err == nil {
		return
	}
	u.mu.Lock()
	defer u.mu.Unlock()
	u.lastErr = err
}

func (u *usageAccumulator) LastError() *ModelError {
	if u == nil {
		return nil
	}
	u.mu.Lock()
	defer u.mu.Unlock()
	return u.lastErr
}

func (u *usageAccumulator) Snapshot() ProviderUsage {
	if u == nil {
		return ProviderUsage{Status: UsageStatusUnknown}
	}
	u.mu.Lock()
	defer u.mu.Unlock()
	if u.rounds == 0 || u.reportedRounds < u.rounds {
		return ProviderUsage{
			Status:         UsageStatusUnknown,
			Rounds:         u.rounds,
			ReportedRounds: u.reportedRounds,
		}
	}
	p, c, t := u.promptTokens, u.completionTokens, u.totalTokens
	return ProviderUsage{
		Status:           UsageStatusReported,
		PromptTokens:     &p,
		CompletionTokens: &c,
		TotalTokens:      &t,
		Rounds:           u.rounds,
		ReportedRounds:   u.reportedRounds,
	}
}

// managedChat wraps the Cognara-owned OpenAI-compatible client with live
// secret lookup, 401 rotation fallback,
// secret-free error classification, and explicit REPORTED/UNKNOWN provider usage tracking.
type managedChat struct {
	cfg     ModelConfig
	tracker *usageAccumulator
}

func (m *managedChat) openClient(key string) (*llm.Client, error) {
	return llm.New(llm.Config{
		ID: m.cfg.ID, Name: m.cfg.Name, Model: m.cfg.Model,
		BaseURL: m.cfg.BaseURL, APIKey: key, HTTP: m.cfg.HTTP,
		IncludeStreamUsage: m.cfg.IncludeStreamUsage,
	})
}

func isUnauthorizedHTTP(err error) bool {
	var httpErr *llm.HTTPError
	return errors.As(err, &httpErr) && httpErr.StatusCode == http.StatusUnauthorized
}

func (m *managedChat) Chat(ctx context.Context, messages []chat.Message, opts *chat.ChatOptions) (*types.ChatResponse, error) {
	keys := resolveSecrets(m.cfg)
	if len(keys) == 0 {
		me := &ModelError{Kind: ModelErrorMissingCredential}
		m.tracker.RecordError(me)
		return nil, me
	}
	var lastErr error
	for i, key := range keys {
		client, err := m.openClient(key)
		if err == nil {
			resp, callErr := client.Chat(ctx, llmMessages(messages), llmOptions(opts))
			if callErr == nil {
				if resp != nil {
					m.tracker.RecordRound(usageFromLLM(resp.Usage))
				}
				return llmChatResponse(resp), nil
			}
			err = callErr
		}
		lastErr = err
		if i+1 < len(keys) && isUnauthorizedHTTP(err) && ctx.Err() == nil {
			continue
		}
		break
	}
	me := ClassifyModelError(ctx, lastErr)
	m.tracker.RecordError(me)
	return nil, me
}

func (m *managedChat) ChatStream(ctx context.Context, messages []chat.Message, opts *chat.ChatOptions) (<-chan types.StreamResponse, error) {
	keys := resolveSecrets(m.cfg)
	if len(keys) == 0 {
		me := &ModelError{Kind: ModelErrorMissingCredential}
		m.tracker.RecordError(me)
		return nil, me
	}
	var (
		upstreamCh <-chan llm.StreamEvent
		lastErr    error
	)
	for i, key := range keys {
		client, err := m.openClient(key)
		if err != nil {
			lastErr = err
			break
		}
		ch, err := client.ChatStream(ctx, llmMessages(messages), llmOptions(opts))
		if err == nil {
			upstreamCh = ch
			break
		}
		lastErr = err
		if i+1 < len(keys) && isUnauthorizedHTTP(err) && ctx.Err() == nil {
			continue
		}
		break
	}
	if upstreamCh == nil {
		me := ClassifyModelError(ctx, lastErr)
		m.tracker.RecordError(me)
		return nil, me
	}

	out := make(chan types.StreamResponse, 16)
	go func() {
		defer close(out)
		var (
			roundUsage ProviderUsage = ProviderUsage{Status: UsageStatusUnknown}
			hadError   bool
		)
		for {
			select {
			case <-ctx.Done():
				m.tracker.RecordError(ClassifyModelError(ctx, ctx.Err()))
				return
			case event, ok := <-upstreamCh:
				if !ok {
					if !hadError && ctx.Err() == nil {
						m.tracker.RecordRound(roundUsage)
					} else if ctx.Err() != nil {
						m.tracker.RecordError(ClassifyModelError(ctx, ctx.Err()))
					}
					return
				}
				chunk := llmStreamResponse(event)
				if event.Usage != nil {
					if u := usageFromLLM(*event.Usage); u.Status == UsageStatusReported {
						roundUsage = u
					}
				}
				if chunk.ResponseType == types.ResponseTypeError {
					hadError = true
					var me *ModelError
					if ctx.Err() != nil {
						me = ClassifyModelError(ctx, ctx.Err())
					} else {
						me = &ModelError{Kind: ModelErrorStreamInterrupted, Retryable: true}
					}
					m.tracker.RecordError(me)
					// Never expose raw upstream error bodies (which could echo secrets) in stream chunks.
					chunk.Content = me.Error()
				}
				select {
				case out <- chunk:
				case <-ctx.Done():
					m.tracker.RecordError(ClassifyModelError(ctx, ctx.Err()))
					return
				}
			}
		}
	}()
	return out, nil
}

func (m *managedChat) GetModelID() string   { return m.cfg.ID }
func (m *managedChat) GetModelName() string { return m.cfg.Model }

func llmMessages(messages []chat.Message) []llm.Message {
	out := make([]llm.Message, 0, len(messages))
	for _, message := range messages {
		converted := llm.Message{
			Role: message.Role, Content: message.Content, Name: message.Name,
			ToolCallID: message.ToolCallID, ReasoningContent: message.ReasoningContent,
			ReasoningSignature: message.ReasoningSignature,
			ReasoningMetadata:  llm.Metadata(message.ReasoningMetadata),
			Images:             append([]string(nil), message.Images...),
		}
		for _, call := range message.ToolCalls {
			converted.ToolCalls = append(converted.ToolCalls, llm.ToolCall{
				ID: call.ID, Type: call.Type,
				Function: llm.FunctionCall{Name: call.Function.Name, Arguments: call.Function.Arguments},
				ProviderMetadata: llm.Metadata(call.ProviderMetadata),
			})
		}
		out = append(out, converted)
	}
	return out
}

func llmOptions(opts *chat.ChatOptions) *llm.Options {
	if opts == nil {
		return nil
	}
	out := &llm.Options{
		MaxCompletionTokens: opts.CompletionBudget(),
		Temperature:         opts.Temperature,
		TopP:                opts.TopP,
		FrequencyPenalty:    opts.FrequencyPenalty,
		PresencePenalty:     opts.PresencePenalty,
		Seed:                opts.Seed,
		ToolChoice:          opts.ToolChoice,
		ParallelToolCalls:   opts.ParallelToolCalls,
		RuntimeNotice:       opts.RuntimeNotice,
		Isolated:            opts.Isolated,
	}
	for _, tool := range opts.Tools {
		out.Tools = append(out.Tools, llm.Tool{
			Type: tool.Type,
			Function: llm.FunctionDef{
				Name: tool.Function.Name, Description: tool.Function.Description,
				Parameters: tool.Function.Parameters,
			},
		})
	}
	return out
}

func llmChatResponse(response *llm.ChatResponse) *types.ChatResponse {
	if response == nil {
		return nil
	}
	out := &types.ChatResponse{
		Content: response.Content, ReasoningContent: response.ReasoningContent,
		ReasoningSignature: response.ReasoningSignature,
		ReasoningMetadata:  types.ProviderMetadata(response.ReasoningMetadata),
		FinishReason:       response.FinishReason,
		Usage:              tokenUsageFromLLM(response.Usage),
	}
	for _, call := range response.ToolCalls {
		out.ToolCalls = append(out.ToolCalls, types.LLMToolCall{
			ID: call.ID, Type: call.Type,
			Function:         types.FunctionCall{Name: call.Function.Name, Arguments: call.Function.Arguments},
			ProviderMetadata: types.ToolCallMetadata(call.ProviderMetadata),
		})
	}
	return out
}

func llmStreamResponse(event llm.StreamEvent) types.StreamResponse {
	responseType := types.ResponseTypeAnswer
	switch event.ResponseType {
	case llm.ResponseTypeThinking:
		responseType = types.ResponseTypeThinking
	case llm.ResponseTypeError:
		responseType = types.ResponseTypeError
	}
	out := types.StreamResponse{
		ResponseType: responseType, Content: event.Content, Done: event.Done,
		FinishReason: event.FinishReason,
	}
	if event.Usage != nil {
		usage := tokenUsageFromLLM(*event.Usage)
		out.Usage = &usage
	}
	for _, call := range event.ToolCalls {
		out.ToolCalls = append(out.ToolCalls, types.LLMToolCall{
			ID: call.ID, Type: call.Type,
			Function:         types.FunctionCall{Name: call.Function.Name, Arguments: call.Function.Arguments},
			ProviderMetadata: types.ToolCallMetadata(call.ProviderMetadata),
		})
	}
	return out
}

func tokenUsageFromLLM(usage llm.TokenUsage) types.TokenUsage {
	return types.TokenUsage{
		PromptTokens: usage.PromptTokens, CompletionTokens: usage.CompletionTokens,
		TotalTokens: usage.TotalTokens, CachedTokens: usage.CachedTokens,
		CacheReadTokens: usage.CacheReadTokens, CacheWriteTokens: usage.CacheWriteTokens,
		CacheMissTokens: usage.CacheMissTokens,
	}
}

func usageFromLLM(usage llm.TokenUsage) ProviderUsage {
	return UsageFromTokenUsage(tokenUsageFromLLM(usage))
}
