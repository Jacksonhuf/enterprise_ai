package compaction

import (
	"encoding/json"
	"fmt"
	"sort"
	"strings"

	agenttoken "github.com/Tencent/WeKnora/internal/platform/llm/token"
)

const (
	toolResultMaxChars = 2000
	textMaxChars       = 4000
	toolArgsMaxChars   = 400
)

func serializeConversation(messages []Message) string {
	parts := make([]string, 0, len(messages))
	for i := range messages {
		message := &messages[i]
		text := messageText(*message)
		switch message.Role {
		case "system":
			continue
		case "user":
			if content := truncate(text, textMaxChars); content != "" {
				parts = append(parts, "[User]: "+content)
			}
		case "assistant":
			if message.ReasoningContent != "" {
				parts = append(parts, "[Assistant thinking]: "+truncate(message.ReasoningContent, textMaxChars))
			}
			if text != "" {
				parts = append(parts, "[Assistant]: "+truncate(text, textMaxChars))
			}
			if calls := serializeToolCalls(message.ToolCalls); calls != "" {
				parts = append(parts, "[Assistant tool calls]: "+calls)
			}
		case "tool":
			if content := truncate(text, toolResultMaxChars); content != "" {
				parts = append(parts, fmt.Sprintf("[Tool result %s]: %s", message.Name, content))
			}
		}
	}
	return strings.Join(parts, "\n\n")
}

func serializeToolCalls(calls []ToolCall) string {
	rendered := make([]string, 0, len(calls))
	for _, call := range calls {
		rendered = append(rendered, fmt.Sprintf("%s(%s)", call.Function.Name, renderToolArgs(call.Function.Arguments)))
	}
	return strings.Join(rendered, "; ")
}

func renderToolArgs(arguments string) string {
	var parsed map[string]any
	if err := json.Unmarshal([]byte(arguments), &parsed); err != nil {
		return truncate(arguments, toolArgsMaxChars)
	}
	keys := make([]string, 0, len(parsed))
	for key := range parsed {
		keys = append(keys, key)
	}
	sort.Strings(keys)
	pairs := make([]string, 0, len(keys))
	for _, key := range keys {
		encoded, err := json.Marshal(parsed[key])
		if err == nil {
			pairs = append(pairs, fmt.Sprintf("%s=%s", key, truncate(string(encoded), toolArgsMaxChars)))
		}
	}
	return strings.Join(pairs, ", ")
}

func truncate(value string, maxChars int) string {
	value = strings.TrimSpace(value)
	runes := []rune(value)
	if len(runes) <= maxChars {
		return value
	}
	return fmt.Sprintf("%s\n\n[... %d more characters truncated]", string(runes[:maxChars]), len(runes)-maxChars)
}

func rawArchive(messages []Message, budget int, estimator *agenttoken.Estimator) string {
	lines := make([]string, 0, len(messages))
	for i := range messages {
		if line := archiveLine(&messages[i]); line != "" {
			lines = append(lines, line)
		}
	}
	kept := len(lines)
	if budget > 0 && estimator != nil {
		used := 0
		for i := len(lines) - 1; i >= 0; i-- {
			used += estimator.EstimateString(lines[i])
			if used > budget && i < len(lines)-1 {
				kept = len(lines) - 1 - i
				break
			}
		}
	}
	var builder strings.Builder
	builder.WriteString("Raw conversation archive (LLM summarization unavailable):\n\n")
	if omitted := len(lines) - kept; omitted > 0 {
		fmt.Fprintf(&builder, "[%d earlier messages omitted]\n", omitted)
	}
	for _, line := range lines[len(lines)-kept:] {
		builder.WriteString(line)
	}
	return builder.String()
}

func archiveLine(message *Message) string {
	text := messageText(*message)
	switch message.Role {
	case "user":
		return fmt.Sprintf("- User: %s\n", truncate(text, 500))
	case "assistant":
		if calls := serializeToolCalls(message.ToolCalls); calls != "" {
			return fmt.Sprintf("- Assistant [%s]: %s\n", calls, truncate(text, 500))
		}
		return fmt.Sprintf("- Assistant: %s\n", truncate(text, 500))
	case "tool":
		return fmt.Sprintf("- Tool[%s]: %s\n", message.Name, truncate(text, 500))
	default:
		return ""
	}
}

func messageText(message Message) string {
	if len(message.MultiContent) == 0 {
		return message.Content
	}
	var builder strings.Builder
	for _, part := range message.MultiContent {
		if part.Type == "text" {
			builder.WriteString(part.Text)
		}
	}
	return builder.String()
}
