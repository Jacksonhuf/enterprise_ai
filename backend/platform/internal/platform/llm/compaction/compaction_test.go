package compaction

import (
	"context"
	"errors"
	"strings"
	"testing"

	agenttoken "github.com/Tencent/WeKnora/internal/platform/llm/token"
)

type stubSummarizer struct {
	response SummaryResponse
	err      error
	requests []SummaryRequest
}

type stubSink struct {
	checkpoints []Checkpoint
	err         error
}

func (s *stubSink) SaveCompactionCheckpoint(_ context.Context, checkpoint Checkpoint) error {
	s.checkpoints = append(s.checkpoints, checkpoint)
	return s.err
}

func (s *stubSummarizer) Summarize(_ context.Context, request SummaryRequest) (SummaryResponse, error) {
	s.requests = append(s.requests, request)
	return s.response, s.err
}

func newEstimator(t *testing.T) *agenttoken.Estimator {
	t.Helper()
	estimator, err := agenttoken.NewEstimator()
	if err != nil {
		t.Fatal(err)
	}
	return estimator
}

func smallSettings() Settings {
	return Settings{
		Enabled: true, MaxContextTokens: 480, ReserveTokens: 120,
		KeepRecentTokens: 80, MaxSummaryTokens: 80,
	}
}

func filler(count int) string {
	return strings.Repeat("inventory discussion and deterministic execution context ", count)
}

func TestCompactionKeepsRecentMessagesAndCreatesCheckpoint(t *testing.T) {
	estimator := newEstimator(t)
	summarizer := &stubSummarizer{response: SummaryResponse{Content: "## Goal\nfinish inventory flow", FinishReason: "stop"}}
	compactor := New(summarizer, estimator, smallSettings())
	messages := []Message{
		{Role: "system", Content: "stable system contract"},
		{Role: "user", Content: filler(8), TurnID: "turn-1"},
		{Role: "assistant", Content: filler(8), TurnID: "turn-1"},
		{Role: "user", Content: filler(8), TurnID: "turn-2"},
		{Role: "assistant", Content: filler(8), TurnID: "turn-2"},
		{Role: "user", Content: "latest request", TurnID: "live"},
	}
	sink := &stubSink{}
	result, err := compactor.CompactAndSave(context.Background(), messages, ReasonThreshold, sink)
	if err != nil {
		t.Fatal(err)
	}
	if result.Freed() <= 0 || result.TokensAfter >= result.TokensBefore {
		t.Fatalf("compaction did not free tokens: before=%d after=%d", result.TokensBefore, result.TokensAfter)
	}
	if !strings.Contains(result.Summary, "finish inventory flow") || result.Checkpoint == nil ||
		result.Checkpoint.TurnID == "" {
		t.Fatalf("missing summary checkpoint: %+v", result)
	}
	if len(sink.checkpoints) != 1 || sink.checkpoints[0].TurnID != result.Checkpoint.TurnID {
		t.Fatalf("checkpoint was not persisted through Cognara sink: %+v", sink.checkpoints)
	}
	if result.Messages[0].Role != "system" || result.Messages[1].Kind != summaryKind {
		t.Fatalf("unexpected compacted layout: %+v", result.Messages)
	}
	if result.Messages[len(result.Messages)-1].Content != "latest request" {
		t.Fatal("recent live request was not retained verbatim")
	}
	expectedRequests := 1
	if result.SplitTurn {
		expectedRequests = 2
	}
	if len(summarizer.requests) != expectedRequests {
		t.Fatalf("expected %d summarization requests, got %d", expectedRequests, len(summarizer.requests))
	}
}

func TestProtectedEvidenceIsNeverSentToSummarizer(t *testing.T) {
	estimator := newEstimator(t)
	summarizer := &stubSummarizer{response: SummaryResponse{Content: "summary", FinishReason: "stop"}}
	compactor := New(summarizer, estimator, smallSettings())
	protected := Message{
		Role: "user", Preserve: true,
		Content: "EVIDENCE evidence-42 tenant=tenant-a resource=order:SO1002",
	}
	messages := []Message{
		{Role: "system", Content: "stable"},
		protected,
		{Role: "user", Content: filler(8)},
		{Role: "assistant", Content: filler(8)},
		{Role: "user", Content: filler(8)},
		{Role: "assistant", Content: filler(8)},
		{Role: "user", Content: "latest"},
	}
	result, err := compactor.Compact(context.Background(), messages, ReasonThreshold)
	if err != nil {
		t.Fatal(err)
	}
	found := false
	for _, message := range result.Messages {
		if message.Content == protected.Content && message.Preserve {
			found = true
		}
	}
	if !found {
		t.Fatal("protected evidence was not copied through verbatim")
	}
	for _, request := range summarizer.requests {
		for _, message := range request.Messages {
			if strings.Contains(message.Content, protected.Content) {
				t.Fatal("protected evidence was sent to the summarizer")
			}
		}
	}
}

func TestSummarizerFailureFallsBackToBoundedArchive(t *testing.T) {
	estimator := newEstimator(t)
	summarizer := &stubSummarizer{err: errors.New("model unavailable")}
	compactor := New(summarizer, estimator, smallSettings())
	messages := []Message{
		{Role: "system", Content: "stable"},
		{Role: "user", Content: filler(8)},
		{Role: "assistant", Content: filler(8)},
		{Role: "user", Content: filler(8)},
		{Role: "assistant", Content: filler(8)},
		{Role: "user", Content: "latest"},
	}
	result, err := compactor.Compact(context.Background(), messages, ReasonThreshold)
	if err != nil {
		t.Fatal(err)
	}
	if !result.Degraded || !strings.Contains(result.Summary, "Raw conversation archive") {
		t.Fatalf("expected degraded raw archive, got %+v", result)
	}
	expectedAttempts := maxSummarizationAttempts
	if result.SplitTurn {
		expectedAttempts *= 2
	}
	if len(summarizer.requests) != expectedAttempts {
		t.Fatalf("expected %d attempts, got %d", expectedAttempts, len(summarizer.requests))
	}
}

func TestTruncatedSummaryIsRejectedAndFallsBack(t *testing.T) {
	estimator := newEstimator(t)
	summarizer := &stubSummarizer{response: SummaryResponse{Content: "partial", FinishReason: "length"}}
	compactor := New(summarizer, estimator, smallSettings())
	messages := []Message{
		{Role: "system", Content: "stable"},
		{Role: "user", Content: filler(8)},
		{Role: "assistant", Content: filler(8)},
		{Role: "user", Content: filler(8)},
		{Role: "assistant", Content: filler(8)},
		{Role: "user", Content: "latest"},
	}
	result, err := compactor.Compact(context.Background(), messages, ReasonThreshold)
	if err != nil {
		t.Fatal(err)
	}
	if !result.Degraded || strings.Contains(result.Summary, "partial") {
		t.Fatalf("truncated summary escaped validation: %+v", result)
	}
}

func TestOverflowCompactsAndRetriesExactlyOnce(t *testing.T) {
	estimator := newEstimator(t)
	summarizer := &stubSummarizer{response: SummaryResponse{Content: "summary", FinishReason: "stop"}}
	compactor := New(summarizer, estimator, smallSettings())
	messages := []Message{
		{Role: "system", Content: "stable"},
		{Role: "user", Content: filler(8)},
		{Role: "assistant", Content: filler(8)},
		{Role: "user", Content: filler(8)},
		{Role: "assistant", Content: filler(8)},
		{Role: "user", Content: "latest"},
	}
	calls := 0
	result, response, err := compactor.ExecuteWithOverflowRetry(
		context.Background(), messages, 256,
		func(_ context.Context, callMessages []Message) (*Response, error) {
			calls++
			if calls == 1 {
				return nil, errors.New("prompt is too long")
			}
			if estimator.EstimateMessages(callMessages) >= estimator.EstimateMessages(messages) {
				t.Fatal("retry did not receive compacted messages")
			}
			return &Response{FinishReason: "stop"}, nil
		},
	)
	if err != nil || result == nil || response == nil || calls != 2 {
		t.Fatalf("unexpected overflow recovery: result=%+v response=%+v calls=%d err=%v", result, response, calls, err)
	}
}

func TestFindCutPointNeverStartsAtOrphanToolResult(t *testing.T) {
	estimator := newEstimator(t)
	messages := []Message{
		{Role: "system", Content: "stable"},
		{Role: "user", Content: "request"},
		{Role: "assistant", ToolCalls: []ToolCall{{Function: agenttoken.FunctionCall{Name: "lookup"}}}},
		{Role: "tool", Name: "lookup", Content: filler(4)},
		{Role: "assistant", Content: "answer"},
	}
	cut := FindCutPoint(messages, 1, 1, estimator)
	if cut.FirstKeptIdx < len(messages) && messages[cut.FirstKeptIdx].Role == "tool" {
		t.Fatalf("cut produced an orphan tool result: %+v", cut)
	}
}
