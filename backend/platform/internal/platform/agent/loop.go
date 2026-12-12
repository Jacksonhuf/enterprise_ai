package agent

import (
	"context"
	"encoding/json"
	"fmt"
	"strings"
)

type Loop struct {
	model    ModelClient
	registry *Registry
	config   Config
}

func NewLoop(model ModelClient, registry *Registry, config Config) (*Loop, error) {
	if model == nil || registry == nil {
		return nil, fmt.Errorf("%w: model and registry are required", ErrInvalidToolCall)
	}
	return &Loop{model: model, registry: registry, config: config.normalize()}, nil
}

type preparedCall struct {
	call ToolCall
	tool Tool
}

func (l *Loop) Run(ctx context.Context, messages []Message) (*RunResult, error) {
	result := &RunResult{Messages: cloneMessages(messages)}
	usedCalls := 0
	seenCallIDs := make(map[string]bool)

	for round := 0; round < l.config.MaxRounds; round++ {
		response, err := l.model.Chat(ctx, ModelRequest{
			Messages: cloneMessages(result.Messages),
			Tools:    l.registry.Definitions(),
			Round:    round,
		})
		if err != nil {
			return result, err
		}
		result.Rounds = round + 1
		if len(response.ToolCalls) == 0 {
			result.Final = response
			result.Messages = append(result.Messages, Message{Role: "assistant", Content: response.Content})
			return result, nil
		}
		prepared, err := l.validateCalls(response.ToolCalls, usedCalls, seenCallIDs)
		if err != nil {
			return result, err
		}
		assistant := Message{
			Role: "assistant", Content: response.Content,
			ToolCalls: cloneToolCalls(response.ToolCalls),
		}
		result.Messages = append(result.Messages, assistant)

		records, fatal := l.executeRound(ctx, prepared)
		result.Executions = append(result.Executions, records...)
		usedCalls += len(prepared)
		for _, record := range records {
			result.Messages = append(result.Messages, Message{
				Role: "tool", Name: record.Call.Name, ToolCallID: record.Call.ID,
				Content: record.Result.ModelContent,
			})
		}
		if fatal != nil {
			return result, fatal
		}
	}
	return result, ErrMaxRounds
}

func (l *Loop) validateCalls(
	calls []ToolCall,
	usedCalls int,
	seenCallIDs map[string]bool,
) ([]preparedCall, error) {
	if usedCalls+len(calls) > l.config.MaxToolCalls {
		return nil, fmt.Errorf("%w: used=%d requested=%d limit=%d",
			ErrToolBudget, usedCalls, len(calls), l.config.MaxToolCalls)
	}
	prepared := make([]preparedCall, 0, len(calls))
	for _, raw := range calls {
		call := cloneToolCall(raw)
		call.ID = strings.TrimSpace(call.ID)
		call.Name = strings.TrimSpace(call.Name)
		if call.ID == "" || call.Name == "" {
			return nil, invalidCall("call id and name are required")
		}
		if seenCallIDs[call.ID] {
			return nil, fmt.Errorf("%w: %s", ErrDuplicateCallID, call.ID)
		}
		if len(call.Arguments) > l.config.MaxArgumentBytes {
			return nil, invalidCall("tool %q arguments exceed %d bytes", call.Name, l.config.MaxArgumentBytes)
		}
		if len(call.Arguments) > 0 && !json.Valid(call.Arguments) {
			return nil, invalidCall("tool %q arguments are invalid JSON", call.Name)
		}
		tool, ok := l.registry.Tool(call.Name)
		if !ok {
			return nil, fmt.Errorf("%w: %s", ErrUnknownTool, call.Name)
		}
		seenCallIDs[call.ID] = true
		prepared = append(prepared, preparedCall{call: call, tool: tool})
	}
	return prepared, nil
}

func (l *Loop) executeRound(ctx context.Context, calls []preparedCall) ([]ExecutionRecord, error) {
	records := make([]ExecutionRecord, 0, len(calls))
	for index := 0; index < len(calls); {
		if calls[index].tool.Definition.Mode == ModeWrite {
			record, fatal := l.executeOne(ctx, calls[index])
			records = append(records, record)
			if fatal != nil || record.Result.OutcomeUnknown {
				return records, fmt.Errorf("%w: tool=%s failure=%s",
					ErrToolOutcomeUnknown, record.Call.Name, record.Failure)
			}
			index++
			continue
		}
		end := index
		for end < len(calls) && calls[end].tool.Definition.Mode == ModeRead {
			end++
		}
		records = append(records, l.executeReadBatch(ctx, calls[index:end])...)
		index = end
	}
	return records, nil
}

func cloneMessages(messages []Message) []Message {
	out := make([]Message, len(messages))
	for i, message := range messages {
		out[i] = message
		out[i].ToolCalls = cloneToolCalls(message.ToolCalls)
	}
	return out
}

func cloneToolCalls(calls []ToolCall) []ToolCall {
	out := make([]ToolCall, len(calls))
	for i, call := range calls {
		out[i] = cloneToolCall(call)
	}
	return out
}

func cloneToolCall(call ToolCall) ToolCall {
	call.Arguments = append(json.RawMessage(nil), call.Arguments...)
	return call
}
