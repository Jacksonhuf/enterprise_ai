package agent

import (
	"context"
	"errors"
	"fmt"
	"strings"
	"sync"
	"sync/atomic"
	"testing"
	"time"
)

type scriptedModel struct {
	mu        sync.Mutex
	responses []ModelResponse
	requests  []ModelRequest
	calls     int
}

func (m *scriptedModel) Chat(_ context.Context, request ModelRequest) (ModelResponse, error) {
	m.mu.Lock()
	defer m.mu.Unlock()
	if m.calls >= len(m.responses) {
		return ModelResponse{}, errors.New("no scripted response")
	}
	response := m.responses[m.calls]
	m.requests = append(m.requests, request)
	m.calls++
	return response, nil
}

func tool(name string, mode Mode, executor ToolExecutor) Tool {
	return Tool{Definition: ToolDefinition{Name: name, Mode: mode}, Executor: executor}
}

func TestReadToolsRunInParallelBeforeWriteBarrier(t *testing.T) {
	var activeReads atomic.Int32
	var maxReads atomic.Int32
	var writeSawActiveReads atomic.Int32
	read := func(_ context.Context, call ToolCall) (ToolResult, error) {
		active := activeReads.Add(1)
		for {
			current := maxReads.Load()
			if active <= current || maxReads.CompareAndSwap(current, active) {
				break
			}
		}
		time.Sleep(40 * time.Millisecond)
		activeReads.Add(-1)
		return ToolResult{ModelContent: call.Name + "-ok"}, nil
	}
	write := func(context.Context, ToolCall) (ToolResult, error) {
		writeSawActiveReads.Store(activeReads.Load())
		return ToolResult{ModelContent: "write-ok"}, nil
	}
	registry, err := NewRegistry([]Tool{
		tool("read-a", ModeRead, ExecutorFunc(read)),
		tool("read-b", ModeRead, ExecutorFunc(read)),
		tool("write-c", ModeWrite, ExecutorFunc(write)),
	})
	if err != nil {
		t.Fatal(err)
	}
	model := &scriptedModel{responses: []ModelResponse{
		{ToolCalls: []ToolCall{
			{ID: "1", Name: "read-a", Arguments: []byte(`{}`)},
			{ID: "2", Name: "read-b", Arguments: []byte(`{}`)},
			{ID: "3", Name: "write-c", Arguments: []byte(`{}`)},
		}},
		{Content: "finished", FinishReason: "stop"},
	}}
	loop, err := NewLoop(model, registry, Config{MaxToolCalls: 3, MaxParallelReadOnly: 2})
	if err != nil {
		t.Fatal(err)
	}
	result, err := loop.Run(context.Background(), []Message{{Role: "user", Content: "run"}})
	if err != nil {
		t.Fatal(err)
	}
	if maxReads.Load() < 2 {
		t.Fatalf("read tools did not run in parallel: max=%d", maxReads.Load())
	}
	if writeSawActiveReads.Load() != 0 {
		t.Fatalf("write crossed the read barrier: active-reads=%d", writeSawActiveReads.Load())
	}
	if len(result.Executions) != 3 || result.Executions[0].Call.ID != "1" ||
		result.Executions[1].Call.ID != "2" || result.Executions[2].Call.ID != "3" {
		t.Fatalf("execution order changed: %+v", result.Executions)
	}
	if result.Messages[len(result.Messages)-1].Content != "finished" {
		t.Fatal("loop did not return the final model answer")
	}
	if len(model.requests) != 2 || len(model.requests[1].Messages) < 2 ||
		model.requests[1].Messages[len(model.requests[1].Messages)-1].Role != "tool" {
		t.Fatal("next model round did not receive the tool result history")
	}
}

func TestPanicTimeoutAndResultLimitAreContained(t *testing.T) {
	registry, err := NewRegistry([]Tool{
		tool("panic-read", ModeRead, ExecutorFunc(func(context.Context, ToolCall) (ToolResult, error) {
			panic("secret panic payload")
		})),
		tool("slow-read", ModeRead, ExecutorFunc(func(ctx context.Context, _ ToolCall) (ToolResult, error) {
			<-ctx.Done()
			return ToolResult{}, ctx.Err()
		})),
		tool("large-read", ModeRead, ExecutorFunc(func(context.Context, ToolCall) (ToolResult, error) {
			return ToolResult{ModelContent: strings.Repeat("evidence-", 100)}, nil
		})),
	})
	if err != nil {
		t.Fatal(err)
	}
	model := &scriptedModel{responses: []ModelResponse{
		{ToolCalls: []ToolCall{
			{ID: "panic", Name: "panic-read"},
			{ID: "slow", Name: "slow-read"},
			{ID: "large", Name: "large-read"},
		}},
		{Content: "recovered", FinishReason: "stop"},
	}}
	loop, err := NewLoop(model, registry, Config{
		MaxToolCalls: 3, MaxParallelReadOnly: 3,
		ToolTimeout: 30 * time.Millisecond, MaxResultBytes: 48,
	})
	if err != nil {
		t.Fatal(err)
	}
	result, err := loop.Run(context.Background(), nil)
	if err != nil {
		t.Fatal(err)
	}
	if len(result.Executions) != 3 {
		t.Fatalf("expected three execution records, got %d", len(result.Executions))
	}
	if result.Executions[0].Failure != FailurePanic ||
		strings.Contains(result.Executions[0].Result.ModelContent, "secret") {
		t.Fatalf("panic was not contained or leaked: %+v", result.Executions[0])
	}
	if result.Executions[1].Failure != FailureTimeout {
		t.Fatalf("timeout was not classified: %+v", result.Executions[1])
	}
	if !strings.Contains(result.Executions[2].Result.ModelContent, "result truncated") {
		t.Fatalf("large result was not bounded: %q", result.Executions[2].Result.ModelContent)
	}
}

func TestInvalidOrOverBudgetCallsExecuteNothing(t *testing.T) {
	tests := []struct {
		name  string
		cfg   Config
		calls []ToolCall
		want  error
	}{
		{
			name: "unknown", calls: []ToolCall{{ID: "1", Name: "unknown"}},
			want: ErrUnknownTool,
		},
		{
			name: "budget", cfg: Config{MaxToolCalls: 1},
			calls: []ToolCall{{ID: "1", Name: "read"}, {ID: "2", Name: "read"}},
			want: ErrToolBudget,
		},
		{
			name: "duplicate", calls: []ToolCall{{ID: "same", Name: "read"}, {ID: "same", Name: "read"}},
			want: ErrDuplicateCallID,
		},
	}
	for _, test := range tests {
		t.Run(test.name, func(t *testing.T) {
			var executions atomic.Int32
			registry, err := NewRegistry([]Tool{tool("read", ModeRead, ExecutorFunc(
				func(context.Context, ToolCall) (ToolResult, error) {
					executions.Add(1)
					return ToolResult{ModelContent: "ok"}, nil
				},
			))})
			if err != nil {
				t.Fatal(err)
			}
			model := &scriptedModel{responses: []ModelResponse{{ToolCalls: test.calls}}}
			loop, err := NewLoop(model, registry, test.cfg)
			if err != nil {
				t.Fatal(err)
			}
			_, err = loop.Run(context.Background(), nil)
			if !errors.Is(err, test.want) {
				t.Fatalf("expected %v, got %v", test.want, err)
			}
			if executions.Load() != 0 {
				t.Fatalf("invalid call reached the executor %d times", executions.Load())
			}
		})
	}
}

func TestWriteFailureStopsAsUnknownOutcome(t *testing.T) {
	var modelCalls atomic.Int32
	model := &scriptedModel{responses: []ModelResponse{
		{ToolCalls: []ToolCall{{ID: "write", Name: "write"}}},
		{Content: "must not be called"},
	}}
	registry, err := NewRegistry([]Tool{tool("write", ModeWrite, ExecutorFunc(
		func(context.Context, ToolCall) (ToolResult, error) {
			return ToolResult{}, errors.New("connection reset after request")
		},
	))})
	if err != nil {
		t.Fatal(err)
	}
	originalChat := model.Chat
	_ = originalChat
	loop, err := NewLoop(modelClientFunc(func(ctx context.Context, request ModelRequest) (ModelResponse, error) {
		modelCalls.Add(1)
		return model.Chat(ctx, request)
	}), registry, Config{})
	if err != nil {
		t.Fatal(err)
	}
	_, err = loop.Run(context.Background(), nil)
	if !errors.Is(err, ErrToolOutcomeUnknown) {
		t.Fatalf("expected unknown write outcome, got %v", err)
	}
	if modelCalls.Load() != 1 {
		t.Fatalf("loop continued after ambiguous write, model calls=%d", modelCalls.Load())
	}
}

type modelClientFunc func(context.Context, ModelRequest) (ModelResponse, error)

func (f modelClientFunc) Chat(ctx context.Context, request ModelRequest) (ModelResponse, error) {
	return f(ctx, request)
}

func TestMaxRoundsIsBounded(t *testing.T) {
	registry, err := NewRegistry([]Tool{tool("read", ModeRead, ExecutorFunc(
		func(_ context.Context, call ToolCall) (ToolResult, error) {
			return ToolResult{ModelContent: call.ID}, nil
		},
	))})
	if err != nil {
		t.Fatal(err)
	}
	var calls atomic.Int32
	loop, err := NewLoop(modelClientFunc(func(context.Context, ModelRequest) (ModelResponse, error) {
		call := calls.Add(1)
		return ModelResponse{ToolCalls: []ToolCall{{
			ID: fmt.Sprintf("call-%d", call), Name: "read",
		}}}, nil
	}), registry, Config{MaxRounds: 2, MaxToolCalls: 10})
	if err != nil {
		t.Fatal(err)
	}
	if _, err := loop.Run(context.Background(), nil); !errors.Is(err, ErrMaxRounds) {
		t.Fatalf("expected max rounds, got %v", err)
	}
	if calls.Load() != 2 {
		t.Fatalf("model was called %d times", calls.Load())
	}
}
