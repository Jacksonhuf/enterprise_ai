package agent

import "context"

type toolCallContextKey struct{}

// WithToolCall exposes the current bounded-loop call to tool executors without
// relying on a host-specific context package.
func WithToolCall(ctx context.Context, call ToolCall) context.Context {
	return context.WithValue(ctx, toolCallContextKey{}, cloneToolCall(call))
}

func ToolCallFromContext(ctx context.Context) (ToolCall, bool) {
	call, ok := ctx.Value(toolCallContextKey{}).(ToolCall)
	return cloneToolCall(call), ok
}
