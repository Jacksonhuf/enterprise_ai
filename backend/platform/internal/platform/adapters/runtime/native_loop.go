package runtime

import (
	"context"
	"encoding/json"
	"fmt"
	"strings"

	"github.com/Tencent/WeKnora/internal/models/chat"
	"github.com/Tencent/WeKnora/internal/types"
)

// loopTool is the minimal tool surface the Cognara-native agent loop needs.
// Cognitive tools already satisfy this without importing WeKnora agent packages.
type loopTool interface {
	Name() string
	Description() string
	Parameters() json.RawMessage
	Execute(ctx context.Context, args json.RawMessage) (*types.ToolResult, error)
}

type nativeRegistry struct {
	byName map[string]loopTool
	order  []loopTool
}

func newNativeRegistry() *nativeRegistry {
	return &nativeRegistry{byName: map[string]loopTool{}}
}

func (r *nativeRegistry) Register(tool loopTool) {
	if r == nil || tool == nil {
		return
	}
	name := tool.Name()
	if name == "" {
		return
	}
	if _, exists := r.byName[name]; exists {
		return
	}
	r.byName[name] = tool
	r.order = append(r.order, tool)
}

func (r *nativeRegistry) llmTools() []chat.Tool {
	out := make([]chat.Tool, 0, len(r.order))
	for _, tool := range r.order {
		out = append(out, chat.Tool{
			Type: "function",
			Function: chat.FunctionDef{
				Name:        tool.Name(),
				Description: tool.Description(),
				Parameters:  tool.Parameters(),
			},
		})
	}
	return out
}

type nativeLoopResult struct {
	FinalAnswer string
	Complete    bool
}

// runNativeAgentLoop is the Cognara-owned model↔tool cycle used by
// cognara_standalone builds. It intentionally omits WeKnora AgentEngine
// features (MCP, compaction, event bus, knowledge RAG).
func runNativeAgentLoop(
	ctx context.Context,
	model chat.Chat,
	systemPrompt string,
	history []chat.Message,
	query string,
	seed []chat.Message,
	registry *nativeRegistry,
	maxIterations int,
) (*nativeLoopResult, error) {
	if model == nil {
		return nil, fmt.Errorf("native agent loop: model is nil")
	}
	if registry == nil {
		registry = newNativeRegistry()
	}
	if maxIterations < 1 {
		maxIterations = 1
	}
	if maxIterations > 5 {
		maxIterations = 5
	}

	var messages []chat.Message
	if len(seed) > 0 {
		messages = append([]chat.Message(nil), seed...)
	} else {
		messages = []chat.Message{{Role: "system", Content: systemPrompt}}
		messages = append(messages, history...)
		messages = append(messages, chat.Message{Role: "user", Content: query})
	}

	tools := registry.llmTools()
	opts := &chat.ChatOptions{
		MaxCompletionTokens: 8192,
		Tools:               tools,
		ToolChoice:          "auto",
	}

	for round := 0; round < maxIterations; round++ {
		if err := ctx.Err(); err != nil {
			return nil, err
		}
		stream, err := model.ChatStream(ctx, messages, opts)
		if err != nil {
			return nil, err
		}
		content, calls, finish, err := collectNativeStream(ctx, stream)
		if err != nil {
			return nil, err
		}
		if len(calls) == 0 {
			answer := strings.TrimSpace(content)
			if answer == "" || (finish != "" && finish != "stop") {
				return &nativeLoopResult{}, fmt.Errorf("native agent loop incomplete")
			}
			return &nativeLoopResult{FinalAnswer: answer, Complete: true}, nil
		}

		assistant := chat.Message{Role: "assistant", Content: content}
		for _, call := range calls {
			assistant.ToolCalls = append(assistant.ToolCalls, chat.ToolCall{
				ID:   call.ID,
				Type: "function",
				Function: chat.FunctionCall{
					Name:      call.Function.Name,
					Arguments: call.Function.Arguments,
				},
			})
		}
		messages = append(messages, assistant)

		for _, call := range calls {
			toolMsg := chat.Message{
				Role:       "tool",
				ToolCallID: call.ID,
				Name:       call.Function.Name,
				Content:    "tool failed",
			}
			tool, ok := registry.byName[call.Function.Name]
			if !ok {
				toolMsg.Content = "unknown tool: " + call.Function.Name
				messages = append(messages, toolMsg)
				continue
			}
			args := json.RawMessage(call.Function.Arguments)
			if !json.Valid(args) {
				args = json.RawMessage(`{}`)
			}
			execCtx := WithToolCallID(ctx, call.ID)
			result, execErr := tool.Execute(execCtx, args)
			switch {
			case result != nil && result.Success && strings.TrimSpace(result.Output) != "":
				toolMsg.Content = result.Output
			case result != nil && strings.TrimSpace(result.Error) != "":
				toolMsg.Content = result.Error
			case execErr != nil:
				toolMsg.Content = execErr.Error()
			case result != nil && strings.TrimSpace(result.Output) != "":
				toolMsg.Content = result.Output
			}
			messages = append(messages, toolMsg)
		}
	}
	return &nativeLoopResult{}, fmt.Errorf("native agent loop exhausted iterations")
}

func collectNativeStream(
	ctx context.Context,
	stream <-chan types.StreamResponse,
) (content string, calls []types.LLMToolCall, finish string, err error) {
	var answer strings.Builder
	for chunk := range stream {
		if chunk.ResponseType == types.ResponseTypeError {
			return answer.String(), calls, finish, fmt.Errorf("model stream error")
		}
		if chunk.ResponseType == types.ResponseTypeAnswer && chunk.Content != "" {
			answer.WriteString(chunk.Content)
		}
		if len(chunk.ToolCalls) > 0 {
			calls = chunk.ToolCalls
		}
		if chunk.FinishReason != "" {
			finish = chunk.FinishReason
		}
	}
	if err := ctx.Err(); err != nil {
		return answer.String(), calls, finish, err
	}
	return answer.String(), calls, finish, nil
}
