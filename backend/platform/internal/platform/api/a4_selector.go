package api

import (
	"errors"
	"net/http"
	"strings"

	app "github.com/Tencent/WeKnora/internal/platform/applications"
	"github.com/Tencent/WeKnora/internal/platform/connectors/abc"
	"github.com/Tencent/WeKnora/internal/platform/governance"
)

func (s *Server) runtimeA4Client(p governance.Principal) (*abc.Client, error) {
	base := s.abcBaseURL()
	if base == "" {
		return nil, fail(503, "CAPABILITY_UNAVAILABLE", "A4 资产目录未连接")
	}
	if strings.TrimSpace(s.ServiceToken) == "" || len(s.SigningKey) == 0 {
		return nil, fail(503, "CAPABILITY_UNAVAILABLE", "A4 服务委托凭据不可用")
	}
	delegation := governance.Sign(p, s.SigningKey)
	if delegation == "" {
		return nil, fail(503, "CAPABILITY_UNAVAILABLE", "A4 服务委托凭据不可用")
	}
	return &abc.Client{
		BaseURL:       base,
		Authorization: "Bearer " + s.ServiceToken,
		Delegation:    delegation,
	}, nil
}

func (s *Server) runtimeA4ClientForRelease(p governance.Principal, release app.Release) (*abc.Client, error) {
	for _, tool := range release.Config.CapabilityRefs.ToolNames {
		switch tool {
		case "cognitive_discover_assets", "cognitive_get_asset_context", "cognitive_execute", "cognitive_execute_relational", "cognitive_execute_task":
			return s.runtimeA4Client(p)
		}
	}
	return nil, nil
}

func a4SelectorError(err error) error {
	var remote *abc.RemoteError
	if errors.As(err, &remote) {
		switch remote.Status {
		case http.StatusBadRequest:
			return fail(400, "INVALID_REQUEST", "A4 查询参数无效")
		case http.StatusUnauthorized:
			return fail(401, "AUTHENTICATION_REQUIRED", "A4 登录凭据无效")
		case http.StatusForbidden:
			return fail(403, "AUTHORIZATION_DENIED", "当前账户无权访问该目录")
		case http.StatusNotFound:
			return fail(404, "ASSET_UNAVAILABLE", "资产不存在或不可访问")
		case http.StatusConflict:
			return fail(409, "VERSION_INCOMPATIBLE", "A4 分页游标已失效，请重新查询")
		case http.StatusRequestEntityTooLarge:
			return fail(413, "RESPONSE_LIMIT", "A4 上下文超出授权预算")
		}
	}
	return fail(503, "CAPABILITY_UNAVAILABLE", "A4 资产目录暂不可用，请重试")
}

func (s *Server) discoverA4(w http.ResponseWriter, r *http.Request, query, domain, cursor string, limit int, types any) error {
	p := Principal(r)
	p.Purpose = "application_configuration"
	client, err := s.runtimeA4Client(p)
	if err != nil {
		return err
	}
	items, next, err := client.Discover(r.Context(), query, domain, cursor, limit)
	if err != nil {
		return a4SelectorError(err)
	}
	if next != "" {
		next = "a4:" + next
	}
	w.Header().Set("Cache-Control", "no-store")
	Write(w, map[string]any{"items": filterAssetTypes(items, types), "next_cursor": nullableCursor(next), "catalog_source": "ABC_A4"})
	return nil
}

func (s *Server) readA4Context(w http.ResponseWriter, r *http.Request, assetID, level string) error {
	p := Principal(r)
	p.Purpose = "application_configuration"
	client, err := s.runtimeA4Client(p)
	if err != nil {
		return err
	}
	result, err := client.GetContext(r.Context(), assetID, level)
	if err != nil {
		return a4SelectorError(err)
	}
	w.Header().Set("Cache-Control", "no-store")
	Write(w, result)
	return nil
}
