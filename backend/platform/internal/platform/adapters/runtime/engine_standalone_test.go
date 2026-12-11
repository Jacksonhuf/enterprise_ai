//go:build cognara_standalone

package runtime

import (
	"context"
	"errors"
	"testing"

	app "github.com/Tencent/WeKnora/internal/platform/applications"
)

func TestStandaloneEngineUsesNativeLoopNotUnlinkedStub(t *testing.T) {
	engine := &Engine{}
	_, err := engine.Run(context.Background(), Request{
		Release: app.Release{Config: app.Config{ModelPrompt: app.ModelPrompt{ModelID: "missing-model"}}},
	})
	if errors.Is(err, ErrAgentEngineUnlinked) {
		t.Fatalf("standalone Run still returns ErrAgentEngineUnlinked; native loop not wired")
	}
	if err == nil {
		t.Fatal("expected model resolution error")
	}
}
