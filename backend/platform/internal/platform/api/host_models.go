package api

import (
	"context"

	agentruntime "github.com/Tencent/WeKnora/internal/platform/adapters/runtime"
	"github.com/Tencent/WeKnora/internal/platform/governance"
	"github.com/Tencent/WeKnora/internal/platform/llm/chat"
)

func (s *Server) modelOptions(context.Context, governance.Principal) ([]agentruntime.ModelView, error) {
	if s.Models == nil {
		return nil, nil
	}
	return s.Models.List(), nil
}

func (s *Server) modelClient(_ context.Context, _ governance.Principal, id string) (chat.Chat, error) {
	return s.Models.Client(id)
}

func (s *Server) hostModelResolver(p governance.Principal) func(context.Context, string) (chat.Chat, error) {
	return func(ctx context.Context, id string) (chat.Chat, error) {
		return s.modelClient(ctx, p, id)
	}
}
