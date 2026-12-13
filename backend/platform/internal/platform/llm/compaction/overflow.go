package compaction

import (
	"context"
	"errors"
	"regexp"
	"strings"
)

var overflowPatterns = []*regexp.Regexp{
	regexp.MustCompile(`(?i)prompt is too long`),
	regexp.MustCompile(`(?i)request_too_large`),
	regexp.MustCompile(`(?i)input is too long for requested model`),
	regexp.MustCompile(`(?i)exceeds the context window`),
	regexp.MustCompile(`(?i)exceeds (the )?(model'?s )?maximum context length`),
	regexp.MustCompile(`(?i)input token count.*exceeds the maximum`),
	regexp.MustCompile(`(?i)maximum prompt length is \d+`),
	regexp.MustCompile(`(?i)reduce the length of the messages`),
	regexp.MustCompile(`(?i)maximum context length is \d+ tokens`),
	regexp.MustCompile(`(?i)exceeds (the )?maximum allowed input length`),
	regexp.MustCompile(`(?i)is longer than the model'?s context length`),
	regexp.MustCompile(`(?i)exceeds the limit of \d+`),
	regexp.MustCompile(`(?i)exceeds the available context size`),
	regexp.MustCompile(`(?i)greater than the context length`),
	regexp.MustCompile(`(?i)context window exceeds limit`),
	regexp.MustCompile(`(?i)exceeded model token limit`),
	regexp.MustCompile(`(?i)too large for model with \d+ maximum context length`),
	regexp.MustCompile(`(?i)model_context_window_exceeded`),
	regexp.MustCompile(`(?i)prompt too long; exceeded (max )?context length`),
	regexp.MustCompile(`(?i)range of input length should be`),
	regexp.MustCompile(`(?i)context[_ ]length[_ ]exceeded`),
	regexp.MustCompile(`(?i)too many tokens`),
	regexp.MustCompile(`(?i)token limit exceeded`),
}

var nonOverflowPatterns = []*regexp.Regexp{
	regexp.MustCompile(`(?i)throttling`),
	regexp.MustCompile(`(?i)service unavailable`),
	regexp.MustCompile(`(?i)rate limit`),
	regexp.MustCompile(`(?i)too many requests`),
}

func IsOverflowError(err error) bool {
	if err == nil {
		return false
	}
	message := err.Error()
	for _, pattern := range nonOverflowPatterns {
		if pattern.MatchString(message) {
			return false
		}
	}
	for _, pattern := range overflowPatterns {
		if pattern.MatchString(message) {
			return true
		}
	}
	return false
}

func ResponseHitContextLimit(response *Response, contextWindow, completionBudget int) bool {
	if response == nil {
		return false
	}
	prompt := response.Usage.PromptTokens
	completion := response.Usage.CompletionTokens
	lengthStop := isLengthStop(response.FinishReason)
	if contextWindow > 0 && prompt > contextWindow {
		return true
	}
	if contextWindow > 0 && lengthStop && completion == 0 && prompt > 0 &&
		prompt >= contextWindow*99/100 {
		return true
	}
	return lengthStop && completionBudget > 0 && completion > 0 && completion < completionBudget
}

func isLengthStop(reason string) bool {
	switch strings.ToLower(strings.TrimSpace(reason)) {
	case "length", "max_tokens", "max_output_tokens", "model_context_window_exceeded":
		return true
	default:
		return false
	}
}

// ExecuteWithOverflowRetry performs one model call and, only when that call
// reports a full context window, compacts once and retries exactly once.
func (c *Compactor) ExecuteWithOverflowRetry(
	ctx context.Context,
	messages []Message,
	completionBudget int,
	call CallFunc,
) (*Result, *Response, error) {
	if call == nil {
		return nil, nil, errors.New("model call is required")
	}
	response, err := call(ctx, messages)
	overflow := IsOverflowError(err) ||
		ResponseHitContextLimit(response, c.Settings().MaxContextTokens, completionBudget)
	if !overflow {
		return nil, response, err
	}
	result, compactErr := c.Compact(ctx, messages, ReasonOverflow)
	if compactErr != nil {
		return nil, nil, compactErr
	}
	retried, retryErr := call(ctx, result.Messages)
	if IsOverflowError(retryErr) ||
		ResponseHitContextLimit(retried, c.Settings().MaxContextTokens, completionBudget) {
		return result, retried, ErrOverflowAfterRetry
	}
	return result, retried, retryErr
}
