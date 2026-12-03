package api

import (
	"context"
	"errors"
	"strconv"
	"strings"

	"github.com/Tencent/WeKnora/internal/models/chat"
	agentruntime "github.com/Tencent/WeKnora/internal/platform/adapters/runtime"
	"github.com/Tencent/WeKnora/internal/platform/governance"
	"github.com/Tencent/WeKnora/internal/types"
)

const hostModelPrefix = "weknora:"

func hostModelContext(ctx context.Context, p governance.Principal) (context.Context, error) {
	tenant, err := strconv.ParseUint(p.TenantID, 10, 64)
	if err != nil || tenant == 0 {
		return nil, errors.New("invalid model tenant")
	}
	return types.WithExecutionTenant(ctx, tenant), nil
}

func (s *Server) modelOptions(ctx context.Context, p governance.Principal) ([]agentruntime.ModelView, error) {
	options := s.Models.List()
	if s.HostModels == nil {
		return options, nil
	}
	ctx, err := hostModelContext(ctx, p)
	if err != nil {
		return nil, err
	}
	models, err := s.HostModels.ListModels(ctx)
	if err != nil {
		return nil, err
	}
	for _, model := range models {
		if model == nil || model.Type != types.ModelTypeKnowledgeQA || model.Status != types.ModelStatusActive {
			continue
		}
		name := model.DisplayName
		if name == "" {
			name = model.Name
		}
		options = append(options, agentruntime.ModelView{ID: hostModelPrefix + model.ID, Name: name, Configured: true, Status: "NOT_TESTED"})
	}
	return options, nil
}

func (s *Server) modelClient(ctx context.Context, p governance.Principal, id string) (chat.Chat, error) {
	rawID, hostModel := strings.CutPrefix(id, hostModelPrefix)
	if !hostModel {
		return s.Models.Client(id)
	}
	if s.HostModels == nil || rawID == "" {
		return nil, errors.New("host model unavailable")
	}
	ctx, err := hostModelContext(ctx, p)
	if err != nil {
		return nil, err
	}
	model, err := s.HostModels.GetModelByID(ctx, rawID)
	if err != nil || model == nil || model.Type != types.ModelTypeKnowledgeQA || model.Status != types.ModelStatusActive {
		return nil, errors.New("host chat model unavailable")
	}
	return s.HostModels.GetChatModel(ctx, rawID)
}

func (s *Server) hostModelResolver(p governance.Principal) func(context.Context, string) (chat.Chat, error) {
	return func(ctx context.Context, id string) (chat.Chat, error) {
		return s.modelClient(ctx, p, id)
	}
}
