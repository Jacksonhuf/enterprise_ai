//go:build cognara_standalone

package runtime

import (
	"context"
	"errors"
	"testing"

	app "github.com/Tencent/WeKnora/internal/platform/applications"
)

func TestStandaloneEngineRunReturnsUnlinked(t *testing.T) {
	engine := &Engine{}
	_, err := engine.Run(context.Background(), Request{})
	if !errors.Is(err, ErrAgentEngineUnlinked) {
		t.Fatalf("Run err=%v want ErrAgentEngineUnlinked", err)
	}
	_, err = engine.ContinueRun(context.Background(), Request{}, app.ModelContinuation{}, "")
	if !errors.Is(err, ErrAgentEngineUnlinked) {
		t.Fatalf("ContinueRun err=%v want ErrAgentEngineUnlinked", err)
	}
}
