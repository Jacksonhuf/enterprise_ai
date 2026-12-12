package agent

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"strings"
	"sync"
	"time"
	"unicode/utf8"
)

func (l *Loop) executeReadBatch(ctx context.Context, calls []preparedCall) []ExecutionRecord {
	records := make([]ExecutionRecord, len(calls))
	semaphore := make(chan struct{}, l.config.MaxParallelReadOnly)
	var wait sync.WaitGroup
	for i := range calls {
		wait.Add(1)
		go func(index int) {
			defer wait.Done()
			select {
			case semaphore <- struct{}{}:
				defer func() { <-semaphore }()
			case <-ctx.Done():
				records[index] = l.cancelledRecord(calls[index], ctx.Err())
				return
			}
			records[index], _ = l.executeOne(ctx, calls[index])
		}(i)
	}
	wait.Wait()
	return records
}

func (l *Loop) executeOne(ctx context.Context, prepared preparedCall) (ExecutionRecord, error) {
	started := time.Now()
	timeout := prepared.tool.Definition.Timeout
	if timeout <= 0 {
		timeout = l.config.ToolTimeout
	}
	callCtx, cancel := context.WithTimeout(ctx, timeout)
	defer cancel()
	callCtx = WithToolCall(callCtx, prepared.call)

	type outcome struct {
		result  ToolResult
		err     error
		failure FailureKind
	}
	done := make(chan outcome, 1)
	go func() {
		result, err, failure := invokeExecutor(callCtx, prepared.tool.Executor, prepared.call)
		done <- outcome{result: result, err: err, failure: failure}
	}()

	var state outcome
	select {
	case state = <-done:
	case <-callCtx.Done():
		select {
		case state = <-done:
		default:
			state = outcome{
				result: ToolResult{ModelContent: "tool execution failed", IsError: true},
				err: callCtx.Err(), failure: FailureTimeout,
			}
		}
	}
	limit := prepared.tool.Definition.MaxResultBytes
	if limit <= 0 {
		limit = l.config.MaxResultBytes
	}
	state.result.ModelContent = boundedResult(state.result.ModelContent, limit)
	state.result.Evidence = append(json.RawMessage(nil), state.result.Evidence...)
	if state.err != nil {
		state.result.IsError = true
	}
	if prepared.tool.Definition.Mode == ModeWrite &&
		(state.err != nil || state.result.OutcomeUnknown || state.failure != "") {
		state.result.OutcomeUnknown = true
	}
	return ExecutionRecord{
		Call: prepared.call, Mode: prepared.tool.Definition.Mode,
		Result: state.result, Failure: state.failure, Duration: time.Since(started),
	}, state.err
}

func invokeExecutor(
	ctx context.Context,
	executor ToolExecutor,
	call ToolCall,
) (result ToolResult, err error, failure FailureKind) {
	defer func() {
		if recover() != nil {
			result = ToolResult{ModelContent: "tool execution failed", IsError: true, OutcomeUnknown: true}
			err = fmt.Errorf("tool executor panicked")
			failure = FailurePanic
		}
	}()
	result, err = executor.Execute(ctx, cloneToolCall(call))
	if err != nil {
		result.IsError = true
		if strings.TrimSpace(result.ModelContent) == "" {
			result.ModelContent = "tool execution failed"
		}
		if errors.Is(err, context.DeadlineExceeded) || errors.Is(err, context.Canceled) {
			failure = FailureTimeout
		} else {
			failure = FailureExecutor
		}
	}
	return result, err, failure
}

func (l *Loop) cancelledRecord(prepared preparedCall, err error) ExecutionRecord {
	result := ToolResult{ModelContent: "tool execution cancelled", IsError: true}
	if prepared.tool.Definition.Mode == ModeWrite {
		result.OutcomeUnknown = true
	}
	return ExecutionRecord{
		Call: prepared.call, Mode: prepared.tool.Definition.Mode,
		Result: result, Failure: FailureTimeout,
	}
}

func boundedResult(content string, limit int) string {
	content = strings.ToValidUTF8(content, "�")
	if limit <= 0 || len(content) <= limit {
		return content
	}
	const marker = "\n\n[result truncated by Cognara]"
	if limit <= len(marker) {
		return marker[:limit]
	}
	cut := limit - len(marker)
	for cut > 0 && !utf8.ValidString(content[:cut]) {
		cut--
	}
	return content[:cut] + marker
}
