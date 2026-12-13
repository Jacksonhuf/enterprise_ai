// Package compaction keeps Cognara's model context within an explicit token
// budget by replacing old conversation with a structured checkpoint.
package compaction

import (
	"context"
	"errors"

	agenttoken "github.com/Tencent/WeKnora/internal/platform/llm/token"
)

type (
	Message  = agenttoken.Message
	ToolCall = agenttoken.ToolCall
)

type Reason string

const (
	ReasonThreshold Reason = "threshold"
	ReasonOverflow  Reason = "overflow"
)

var (
	ErrNothingToCompact   = errors.New("compaction: nothing outside the keep-recent budget")
	ErrProtectedOverflow  = errors.New("compaction: protected evidence or authorization context exceeds the budget")
	ErrOverflowAfterRetry = errors.New("compaction: provider still reports context overflow after one compaction retry")
)

type SummaryRequest struct {
	Messages        []Message
	Omitted         int
	PreviousSummary string
	Instructions    string
	MaxTokens       int
}

type SummaryResponse struct {
	Content      string
	FinishReason string
}

type Summarizer interface {
	Summarize(context.Context, SummaryRequest) (SummaryResponse, error)
}

type SummarizerFunc func(context.Context, SummaryRequest) (SummaryResponse, error)

func (f SummarizerFunc) Summarize(ctx context.Context, request SummaryRequest) (SummaryResponse, error) {
	return f(ctx, request)
}

type Usage struct {
	PromptTokens     int
	CompletionTokens int
}

type Response struct {
	Usage        Usage
	FinishReason string
}

type CallFunc func(context.Context, []Message) (*Response, error)

type Checkpoint struct {
	TurnID   string
	Summary  string
	Degraded bool
}

// CheckpointSink is implemented by Cognara's session/continuation store.
type CheckpointSink interface {
	SaveCompactionCheckpoint(context.Context, Checkpoint) error
}

type Result struct {
	Messages       []Message
	Summary        string
	Reason         Reason
	TokensBefore   int
	TokensAfter    int
	MessagesBefore int
	MessagesAfter  int
	Degraded       bool
	SplitTurn      bool
	Checkpoint     *Checkpoint
	Omitted        int
}

func (r *Result) Freed() int {
	if r == nil {
		return 0
	}
	return r.TokensBefore - r.TokensAfter
}
