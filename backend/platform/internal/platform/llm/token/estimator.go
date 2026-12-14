package token

import (
	"encoding/json"
	"fmt"
	"math"
	"strings"
	"sync/atomic"

	"github.com/tiktoken-go/tokenizer"
)

const (
	perMessageOverhead   = 3
	perConversationTail  = 3
	perToolCallOverhead  = 4
	perToolDefinition    = 8
	estimatedImageTokens = 1200
)

const (
	MinScale = 0.5
	MaxScale = 1.5
)

type Estimator struct {
	codec tokenizer.Codec
	scale atomic.Uint64
}

func NewEstimator() (*Estimator, error) {
	codec, err := tokenizer.Get(tokenizer.Cl100kBase)
	if err != nil {
		return nil, fmt.Errorf("token: initialize tokenizer: %w", err)
	}
	estimator := &Estimator{codec: codec}
	estimator.SetScale(1)
	return estimator, nil
}

func (e *Estimator) Scale() float64 {
	if e == nil {
		return 1
	}
	return math.Float64frombits(e.scale.Load())
}

func (e *Estimator) SetScale(scale float64) {
	if e == nil {
		return
	}
	if scale <= 0 || math.IsNaN(scale) {
		scale = 1
	}
	scale = min(max(scale, MinScale), MaxScale)
	e.scale.Store(math.Float64bits(scale))
}

func (e *Estimator) Unscaled() *Estimator {
	if e == nil {
		return nil
	}
	unscaled := &Estimator{codec: e.codec}
	unscaled.SetScale(1)
	return unscaled
}

func (e *Estimator) EstimateMessages(messages []Message) int {
	if e == nil {
		return 0
	}
	total := perConversationTail
	for i := range messages {
		total += e.EstimateMessage(&messages[i])
	}
	return total
}

func (e *Estimator) EstimateString(value string) int {
	if e == nil || len(value) == 0 {
		return 0
	}
	count := (len(value) + 3) / 4
	if ids, _, err := e.codec.Encode(value); err == nil {
		count = len(ids)
	}
	if scale := e.Scale(); scale != 1 {
		return int(math.Round(float64(count) * scale))
	}
	return count
}

func (e *Estimator) EstimateMessage(message *Message) int {
	if e == nil || message == nil {
		return 0
	}
	tokens := perMessageOverhead
	tokens += e.EstimateString(message.Role)
	tokens += e.EstimateString(message.Content)
	tokens += e.EstimateString(message.Name)
	tokens += e.EstimateString(message.ToolCallID)
	tokens += e.EstimateReasoning(message)
	tokens += e.estimateImageParts(message)
	for _, call := range message.ToolCalls {
		tokens += e.EstimateString(call.Function.Name)
		tokens += e.EstimateString(call.Function.Arguments)
		tokens += e.estimateProviderMetadata(call.ProviderMetadata)
		tokens += perToolCallOverhead
	}
	return tokens
}

func (e *Estimator) EstimateReasoning(message *Message) int {
	text, artifacts := e.estimateReasoning(message)
	return text + artifacts
}

func (e *Estimator) EstimateReasoningArtifacts(message *Message) int {
	_, artifacts := e.estimateReasoning(message)
	return artifacts
}

func (e *Estimator) estimateReasoning(message *Message) (text, artifacts int) {
	if message == nil {
		return 0, 0
	}
	if raw := message.ReasoningMetadata["anthropic_thinking_blocks"]; len(raw) > 0 {
		var blocks []struct {
			Type      string `json:"type"`
			Thinking  string `json:"thinking"`
			Signature string `json:"signature"`
			Data      string `json:"data"`
		}
		if json.Unmarshal(raw, &blocks) == nil {
			for key, value := range message.ReasoningMetadata {
				if key != "anthropic_redacted_thinking" {
					artifacts += e.EstimateString(key) + e.EstimateString(string(value))
				}
			}
			return 0, artifacts
		}
	}
	signature := message.ReasoningSignature
	if _, payload, found := strings.Cut(signature, ":"); found {
		signature = payload
	}
	artifacts = e.EstimateString(signature) + e.estimateProviderMetadata(message.ReasoningMetadata)
	return e.EstimateString(message.ReasoningContent), artifacts
}

func (e *Estimator) estimateProviderMetadata(metadata Metadata) int {
	tokens := 0
	for key, raw := range metadata {
		tokens += e.EstimateString(key)
		tokens += e.EstimateString(string(raw))
	}
	return tokens
}

func (e *Estimator) estimateImageParts(message *Message) int {
	if len(message.MultiContent) == 0 {
		return len(message.Images) * estimatedImageTokens
	}
	tokens := 0
	for _, part := range message.MultiContent {
		if part.ImageURL != nil || part.Type == "image_url" {
			tokens += estimatedImageTokens
			continue
		}
		tokens += e.EstimateString(part.Text)
	}
	return tokens
}

func (e *Estimator) EstimateTools(tools []Tool) int {
	if e == nil {
		return 0
	}
	total := 0
	for _, tool := range tools {
		total += e.EstimateString(tool.Function.Name)
		total += e.EstimateString(tool.Function.Description)
		total += e.EstimateString(string(tool.Function.Parameters))
		total += perToolDefinition
	}
	return total
}
