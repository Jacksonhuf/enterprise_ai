package runtime

import (
	"context"
	"encoding/json"
	"fmt"
	"log"

	agentloop "github.com/Tencent/WeKnora/internal/platform/agent"
	"github.com/Tencent/WeKnora/internal/platform/llm/chat"
)

type governedTool interface {
	Name() string
	Description() string
	Parameters() json.RawMessage
	Execute(context.Context, json.RawMessage) (*ToolResult, error)
}

type governedToolBinding struct {
	tool governedTool
	mode agentloop.Mode
}

type governedToolAdapter struct {
	tool governedTool
	mode agentloop.Mode
}

func (a governedToolAdapter) Execute(ctx context.Context, call agentloop.ToolCall) (agentloop.ToolResult, error) {
	log.Printf("governed tool call name=%s args_bytes=%d", call.Name, len(call.Arguments))
	result, err := a.tool.Execute(ctx, call.Arguments)
	if err != nil {
		return agentloop.ToolResult{
			ModelContent: "tool execution failed", IsError: true,
			OutcomeUnknown: a.mode == agentloop.ModeWrite,
		}, err
	}
	if result == nil {
		return agentloop.ToolResult{
			ModelContent: "tool returned no result", IsError: true,
			OutcomeUnknown: a.mode == agentloop.ModeWrite,
		}, fmt.Errorf("tool returned no result")
	}
	return agentloop.ToolResult{
		ModelContent: result.Output,
		IsError:      !result.Success,
	}, nil
}

func newGovernedRegistry(bindings []governedToolBinding) (*agentloop.Registry, error) {
	tools := make([]agentloop.Tool, 0, len(bindings))
	for _, binding := range bindings {
		if binding.tool == nil {
			continue
		}
		tools = append(tools, agentloop.Tool{
			Definition: agentloop.ToolDefinition{
				Name:        binding.tool.Name(),
				Description: binding.tool.Description(),
				Parameters:  binding.tool.Parameters(),
				Mode:        binding.mode,
			},
			Executor: governedToolAdapter{tool: binding.tool, mode: binding.mode},
		})
	}
	return agentloop.NewRegistry(tools)
}

func runtimeToolBindings(names []string, service *serviceTool) []governedToolBinding {
	bindings := make([]governedToolBinding, 0, len(names))
	for _, name := range names {
		switch name {
		case service.Name():
			bindings = append(bindings, governedToolBinding{tool: service, mode: agentloop.ModeWrite})
		case "cognitive_update_plan":
			bindings = append(bindings, governedToolBinding{tool: &planTool{run: service}, mode: agentloop.ModeWrite})
		case "cognitive_discover_assets", "cognitive_get_asset_context":
			bindings = append(bindings, governedToolBinding{tool: &assetTool{kind: name, run: service}, mode: agentloop.ModeRead})
		case "cognitive_execute", "cognitive_execute_relational":
			bindings = append(bindings, governedToolBinding{tool: &assetTool{kind: name, run: service}, mode: agentloop.ModeWrite})
		case "cognitive_execute_task":
			bindings = append(bindings, governedToolBinding{tool: &taskTool{run: service}, mode: agentloop.ModeWrite})
		}
	}
	return bindings
}

type chatLoopModel struct {
	inner chat.Chat
}

func (m *chatLoopModel) Chat(ctx context.Context, request agentloop.ModelRequest) (agentloop.ModelResponse, error) {
	messages := make([]chat.Message, 0, len(request.Messages))
	for _, message := range request.Messages {
		converted := chat.Message{
			Role: message.Role, Content: message.Content, Name: message.Name,
			ToolCallID: message.ToolCallID,
		}
		for _, call := range message.ToolCalls {
			converted.ToolCalls = append(converted.ToolCalls, chat.ToolCall{
				ID: call.ID, Type: "function",
				Function: chat.FunctionCall{Name: call.Name, Arguments: string(call.Arguments)},
			})
		}
		messages = append(messages, converted)
	}
	tools := make([]chat.Tool, 0, len(request.Tools))
	for _, tool := range request.Tools {
		tools = append(tools, chat.Tool{
			Type: "function",
			Function: chat.FunctionDef{
				Name: tool.Name, Description: tool.Description, Parameters: tool.Parameters,
			},
		})
	}
	toolChoice := "auto"
	if len(tools) > 0 {
		hasToolResult := false
		for _, message := range messages {
			if message.Role == "tool" {
				hasToolResult = true
				break
			}
		}
		// Formal application turns must organize an authorized tool call before
		// free-form answers; after tool results land, allow a normal summary.
		if !hasToolResult {
			toolChoice = "required"
			for _, tool := range tools {
				if tool.Function.Name == "cognitive_execute" {
					// Prefer the metric/execution path when the release exposes it.
					toolChoice = "cognitive_execute"
					break
				}
			}
		}
	}
	stream, err := m.inner.ChatStream(ctx, messages, &chat.ChatOptions{
		Tools: tools, ToolChoice: toolChoice, MaxCompletionTokens: 24576,
	})
	if err != nil {
		return agentloop.ModelResponse{}, err
	}
	if stream == nil {
		return agentloop.ModelResponse{}, fmt.Errorf("model returned no stream")
	}
	var content string
	var calls []agentloop.ToolCall
	var finishReason string
	for event := range stream {
		if event.ResponseType == chat.ResponseTypeError {
			return agentloop.ModelResponse{}, fmt.Errorf("model stream failed: %s", event.Content)
		}
		if event.ResponseType == chat.ResponseTypeAnswer {
			content += event.Content
		}
		if event.FinishReason != "" {
			finishReason = event.FinishReason
		}
		if event.Done && len(event.ToolCalls) > 0 {
			calls = calls[:0]
			for _, call := range event.ToolCalls {
				calls = append(calls, agentloop.ToolCall{
					ID: call.ID, Name: call.Function.Name, Arguments: json.RawMessage(call.Function.Arguments),
				})
			}
		}
	}
	if ctx.Err() != nil {
		return agentloop.ModelResponse{}, ctx.Err()
	}
	if content == "" && len(calls) == 0 {
		return agentloop.ModelResponse{}, fmt.Errorf("model returned no answer or tool call")
	}
	return agentloop.ModelResponse{Content: content, ToolCalls: calls, FinishReason: finishReason}, nil
}
