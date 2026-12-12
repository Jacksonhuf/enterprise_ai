package agent

import (
	"encoding/json"
	"fmt"
	"strings"
)

type Registry struct {
	tools       map[string]Tool
	definitions []ToolDefinition
}

func NewRegistry(tools []Tool) (*Registry, error) {
	registry := &Registry{
		tools:       make(map[string]Tool, len(tools)),
		definitions: make([]ToolDefinition, 0, len(tools)),
	}
	for _, tool := range tools {
		name := strings.TrimSpace(tool.Definition.Name)
		if name == "" || tool.Executor == nil {
			return nil, fmt.Errorf("%w: empty name or executor", ErrInvalidToolCall)
		}
		if tool.Definition.Mode != ModeRead && tool.Definition.Mode != ModeWrite {
			return nil, fmt.Errorf("%w: tool %q has invalid mode", ErrInvalidToolCall, name)
		}
		if _, duplicate := registry.tools[name]; duplicate {
			return nil, fmt.Errorf("%w: duplicate tool %q", ErrInvalidToolCall, name)
		}
		tool.Definition.Name = name
		tool.Definition.Parameters = append(json.RawMessage(nil), tool.Definition.Parameters...)
		registry.tools[name] = tool
		registry.definitions = append(registry.definitions, tool.Definition)
	}
	return registry, nil
}

func (r *Registry) Definitions() []ToolDefinition {
	if r == nil {
		return nil
	}
	out := make([]ToolDefinition, len(r.definitions))
	for i, definition := range r.definitions {
		out[i] = definition
		out[i].Parameters = append(json.RawMessage(nil), definition.Parameters...)
	}
	return out
}

func (r *Registry) Tool(name string) (Tool, bool) {
	if r == nil {
		return Tool{}, false
	}
	tool, ok := r.tools[name]
	return tool, ok
}
