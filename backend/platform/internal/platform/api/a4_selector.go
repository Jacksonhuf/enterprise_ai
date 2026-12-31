package api

import (
	"context"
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
		ContextV2:     envContextV2(),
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

func catalogToken(value string) bool {
	if value == "" || len(value) > 64 {
		return value == ""
	}
	for i, c := range value {
		switch {
		case c >= 'A' && c <= 'Z', c >= 'a' && c <= 'z', c >= '0' && c <= '9':
		case i > 0 && (c == '.' || c == '_' || c == '+' || c == '-'):
		default:
			return false
		}
	}
	return true
}

var catalogKinds = map[string]bool{
	"B1_MODEL": true, "B2_TERM": true, "B2_METRIC": true, "B2_RULE": true,
	"B31_EXPERIENCE": true, "B32_METHOD": true, "B33_JUDGMENT": true, "B34_DECISION": true, "B35_ACTION": true,
	"C1_RESOURCE": true, "A5_MAPPING": true,
}

func (s *Server) discoverA4(w http.ResponseWriter, r *http.Request, query, domain, tag, kind, view, cursor string, limit int, types any) error {
	p := Principal(r)
	if !catalogToken(domain) || !catalogToken(tag) {
		return fail(400, "INVALID_REQUEST", "A4 查询参数无效")
	}
	if kind != "" && !catalogKinds[kind] {
		return fail(400, "INVALID_REQUEST", "A4 查询参数无效")
	}
	if view == "" {
		view = "CONSUMER"
	}
	if view != "CONSUMER" && view != "GOVERNANCE" {
		return fail(400, "INVALID_REQUEST", "A4 查询参数无效")
	}
	if view == "GOVERNANCE" && p.Role != "admin" {
		return fail(403, "AUTHORIZATION_DENIED", "当前账户没有治理目录权限")
	}
	p.Purpose = "application_configuration"
	client, err := s.runtimeA4Client(p)
	if err != nil {
		return err
	}
	query = strings.TrimSpace(query)
	out := map[string]any{"catalog_source": "ABC_A4"}
	var items []map[string]any
	var next string
	if view == "GOVERNANCE" && query != "" {
		var limited bool
		items, next, limited, err = searchGovernance(r.Context(), client, query, domain, tag, kind, cursor, limit)
		out["search_mode"] = "LOCAL"
		if limited {
			out["truncated"] = true
		}
	} else {
		items, next, err = client.DiscoverFiltered(r.Context(), query, domain, tag, kind, view, cursor, limit)
	}
	if err != nil {
		var remote *abc.RemoteError
		if errors.As(err, &remote) {
			if remote.Code == "RESPONSE_LIMIT" {
				return fail(413, "RESPONSE_LIMIT", "目录结果超出单页上限，请缩小筛选范围后重试")
			}
			if remote.Code == "UNAVAILABLE" && remote.Status >= 500 {
				return fail(503, "CAPABILITY_UNAVAILABLE", "A4 资产目录暂不可用，或可见资产数超出目录上限，请重试或联系管理员")
			}
		}
		return a4SelectorError(err)
	}
	if next != "" {
		next = "a4:" + next
	}
	out["items"], out["next_cursor"] = filterAssetTypes(items, types), nullableCursor(next)
	w.Header().Set("Cache-Control", "no-store")
	Write(w, out)
	return nil
}

const governanceScanPages = 10

// searchGovernance filters the governance listing because A4 accepts keywords only in the consumer view.
func searchGovernance(ctx context.Context, client *abc.Client, query, domain, tag, kind, after string, limit int) ([]map[string]any, string, bool, error) {
	limit = min(max(limit, 1), 20)
	needle := strings.ToLower(query)
	found := []map[string]any{}
	for range governanceScanPages {
		items, next, err := client.DiscoverFiltered(ctx, "", domain, tag, kind, "GOVERNANCE", after, 20)
		if err != nil {
			return nil, "", false, err
		}
		for i, item := range items {
			if !catalogHit(item, needle) {
				continue
			}
			found = append(found, item)
			if len(found) == limit {
				if i == len(items)-1 {
					return found, next, false, nil
				}
				id, _ := item["asset_id"].(string)
				return found, id, false, nil
			}
		}
		if next == "" {
			return found, "", false, nil
		}
		after = next
	}
	return found, after, true, nil
}

func catalogHit(item map[string]any, needle string) bool {
	for _, key := range []string{"name", "asset_id", "domains", "tags"} {
		switch v := item[key].(type) {
		case string:
			if strings.Contains(strings.ToLower(v), needle) {
				return true
			}
		case []any:
			for _, entry := range v {
				if text, ok := entry.(string); ok && strings.Contains(strings.ToLower(text), needle) {
					return true
				}
			}
		}
	}
	return false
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
