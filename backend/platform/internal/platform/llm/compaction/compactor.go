package compaction

import (
	"context"
	"errors"
	"fmt"
	"strings"

	agenttoken "github.com/Tencent/WeKnora/internal/platform/llm/token"
)

const maxSummarizationAttempts = 2

type Compactor struct {
	summarizer Summarizer
	estimator  *agenttoken.Estimator
	settings   Settings
}

func New(summarizer Summarizer, estimator *agenttoken.Estimator, settings Settings) *Compactor {
	if summarizer == nil || estimator == nil || settings.MaxContextTokens <= 0 {
		return nil
	}
	return &Compactor{summarizer: summarizer, estimator: estimator, settings: settings.Normalize()}
}

func (c *Compactor) Settings() Settings {
	if c == nil {
		return Settings{}
	}
	return c.settings
}

func (c *Compactor) Compact(ctx context.Context, messages []Message, reason Reason) (*Result, error) {
	if c == nil {
		return nil, ErrNothingToCompact
	}
	preparation := Prepare(messages, c.settings, c.estimator)
	if preparation == nil {
		return nil, ErrNothingToCompact
	}
	history, historyDegraded := c.summarizeHistory(ctx, preparation)
	summary, prefixDegraded := c.appendTurnPrefix(ctx, preparation, history)
	compacted := Apply(messages, preparation, summary)
	tokensAfter := c.estimator.EstimateMessages(compacted)
	if len(preparation.PreservedMessages) > 0 && c.settings.Threshold() > 0 &&
		tokensAfter > c.settings.Threshold() {
		return nil, fmt.Errorf("%w: protected=%d after=%d threshold=%d",
			ErrProtectedOverflow, len(preparation.PreservedMessages), tokensAfter, c.settings.Threshold())
	}
	return &Result{
		Messages:       compacted,
		Summary:        summary,
		Reason:         reason,
		TokensBefore:   preparation.TokensBefore,
		TokensAfter:    tokensAfter,
		MessagesBefore: len(messages),
		MessagesAfter:  len(compacted),
		Degraded:       historyDegraded || prefixDegraded,
		SplitTurn:      preparation.IsSplitTurn,
		Checkpoint:     preparation.checkpoint(history, historyDegraded),
		Omitted:        preparation.OmittedHistory + preparation.OmittedPrefix,
	}, nil
}

// CompactAndSave persists a checkpoint through the caller-owned Cognara store.
func (c *Compactor) CompactAndSave(
	ctx context.Context,
	messages []Message,
	reason Reason,
	sink CheckpointSink,
) (*Result, error) {
	result, err := c.Compact(ctx, messages, reason)
	if err != nil {
		return nil, err
	}
	if result.Checkpoint != nil && sink != nil {
		if err := sink.SaveCompactionCheckpoint(ctx, *result.Checkpoint); err != nil {
			return result, fmt.Errorf("persist compaction checkpoint: %w", err)
		}
	}
	return result, nil
}

func (c *Compactor) summarizeHistory(ctx context.Context, preparation *Preparation) (string, bool) {
	if len(preparation.MessagesToSummarize) == 0 {
		return preparation.PreviousSummary, false
	}
	instructions := initialSummarizationInstructions
	if preparation.PreviousSummary != "" {
		instructions = updateSummarizationInstructions
	}
	text, err := c.summarize(
		ctx, preparation.MessagesToSummarize, preparation.OmittedHistory,
		preparation.PreviousSummary, instructions, c.settings.SummaryBudget(),
	)
	if err != nil {
		return c.fallbackHistory(preparation), true
	}
	return text, false
}

func (c *Compactor) appendTurnPrefix(ctx context.Context, preparation *Preparation, history string) (string, bool) {
	if !preparation.IsSplitTurn || len(preparation.TurnPrefixMessages) == 0 {
		return history, false
	}
	degraded := false
	prefix, err := c.summarize(
		ctx, preparation.TurnPrefixMessages, preparation.OmittedPrefix, "",
		turnPrefixInstructions, c.settings.turnPrefixBudget(),
	)
	if err != nil {
		degraded = true
		prefix = rawArchive(preparation.TurnPrefixMessages, c.settings.turnPrefixBudget(), c.estimator)
	}
	if history == "" {
		history = "No prior history."
	}
	return history + splitTurnSeparator + prefix, degraded
}

func (c *Compactor) summarize(
	ctx context.Context,
	messages []Message,
	omitted int,
	previousSummary, instructions string,
	maxTokens int,
) (string, error) {
	var lastErr error
	for attempt := 1; attempt <= maxSummarizationAttempts; attempt++ {
		response, err := c.summarizer.Summarize(ctx, SummaryRequest{
			Messages:        messages,
			Omitted:         omitted,
			PreviousSummary: previousSummary,
			Instructions:    instructions,
			MaxTokens:       maxTokens,
		})
		if err == nil {
			err = validateSummary(response.Content, response.FinishReason)
		}
		if err == nil {
			return strings.TrimSpace(response.Content), nil
		}
		lastErr = err
		if ctx.Err() != nil {
			break
		}
	}
	return "", fmt.Errorf("summarization failed after %d attempts: %w", maxSummarizationAttempts, lastErr)
}

func validateSummary(content, finishReason string) error {
	if strings.TrimSpace(content) == "" {
		return errors.New("empty summary")
	}
	switch strings.ToLower(strings.TrimSpace(finishReason)) {
	case "incomplete":
		return errors.New("summary stream ended before completion")
	case "length", "max_tokens", "max_output_tokens", "model_context_window_exceeded":
		return errors.New("summary was truncated by the token cap")
	default:
		return nil
	}
}

func buildSummarizationPrompt(messages []Message, omitted int, previousSummary, instructions string) string {
	var builder strings.Builder
	builder.WriteString("<conversation>\n")
	if omitted > 0 {
		fmt.Fprintf(&builder,
			"[%d earlier messages are not shown because they did not fit in one request. Do not guess their content.]\n\n",
			omitted)
	}
	builder.WriteString(serializeConversation(messages))
	builder.WriteString("\n</conversation>\n\n")
	if previousSummary != "" {
		builder.WriteString("<previous-summary>\n")
		builder.WriteString(previousSummary)
		builder.WriteString("\n</previous-summary>\n\n")
	}
	builder.WriteString(instructions)
	return builder.String()
}

func joinNonEmpty(parts ...string) string {
	kept := parts[:0]
	for _, part := range parts {
		if strings.TrimSpace(part) != "" {
			kept = append(kept, part)
		}
	}
	return strings.Join(kept, "\n\n")
}
