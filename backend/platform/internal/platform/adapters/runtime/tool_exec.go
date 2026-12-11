package runtime

import "context"

type toolCallIDKey struct{}

// WithToolCallID attaches the model-issued tool call id for controlled tools.
func WithToolCallID(ctx context.Context, id string) context.Context {
	if id == "" {
		return ctx
	}
	return context.WithValue(ctx, toolCallIDKey{}, id)
}

// ToolCallIDFrom returns the tool call id from context, if any.
func ToolCallIDFrom(ctx context.Context) string {
	id, _ := ctx.Value(toolCallIDKey{}).(string)
	return id
}
