//go:build cognara_standalone

package runtime

import (
	"context"
	"fmt"

	app "github.com/Tencent/WeKnora/internal/platform/applications"
)

func (e *Engine) Run(ctx context.Context, r Request) (Result, error) {
	_ = ctx
	_ = r
	_ = e
	return Result{ModelUsage: ProviderUsage{Status: UsageStatusUnknown}}, fmt.Errorf("%w", ErrAgentEngineUnlinked)
}

func (e *Engine) ContinueRun(
	ctx context.Context,
	r Request,
	c app.ModelContinuation,
	query string,
) (Result, error) {
	_ = ctx
	_ = r
	_ = c
	_ = query
	_ = e
	return Result{ModelUsage: ProviderUsage{Status: UsageStatusUnknown}}, fmt.Errorf("%w", ErrAgentEngineUnlinked)
}

func executionToolCallID(ctx context.Context) string {
	_ = ctx
	return app.ID("tool")
}
