package agent

import (
	"context"
	"fmt"

	"github.com/Tencent/WeKnora/internal/logger"
	"github.com/Tencent/WeKnora/internal/models/chat"
	"github.com/Tencent/WeKnora/internal/types"
)

// Continue resumes a controlled run from an already validated model transcript.
// The transcript must end at a complete model boundary (typically a tool result).
// Unlike Execute, this method does not append the user query again.
func (e *AgentEngine) Continue(
	ctx context.Context,
	sessionID, messageID, query string,
	messages []chat.Message,
) (*types.AgentState, error) {
	if len(messages) < 2 || messages[0].Role != "system" ||
		messages[len(messages)-1].Role != "tool" {
		return nil, fmt.Errorf("invalid continuation transcript")
	}
	defer e.toolRegistry.Cleanup(ctx)

	state := &types.AgentState{
		RoundSteps:    []types.AgentStep{},
		KnowledgeRefs: []*types.SearchResult{},
		CurrentRound:  0,
		TurnUsage:     types.TokenUsage{ContextTokenScale: e.config.ContextTokenScale},
	}
	e.beginTurn(query, nil, state)
	if e.toolRegistry != nil {
		e.toolRegistry.RememberMCPHistory(messages)
		e.toolRegistry.RefreshMCPTools(ctx)
	}
	tools := e.buildToolsForLLM()
	logger.Infof(ctx, "[Agent] Continuing: session=%s message=%s messages=%d tools=%d",
		sessionID, messageID, len(messages), len(tools))
	if _, err := e.executeLoop(ctx, state, query, messages, tools, sessionID, messageID); err != nil {
		return nil, err
	}
	return state, nil
}
