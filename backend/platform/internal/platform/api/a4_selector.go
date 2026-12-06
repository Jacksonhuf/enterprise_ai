package api

import (
	"errors"
	"net/http"
	"strings"

	"github.com/Tencent/WeKnora/internal/platform/connectors/abc"
	"github.com/Tencent/WeKnora/internal/platform/governance"
)

func (s *Server) a4SelectorClient(r *http.Request) (*abc.Client, error) {
	headers := r.Header.Values("Authorization")
	if len(headers) != 1 || !strings.HasPrefix(headers[0], "Bearer ") ||
		strings.TrimSpace(strings.TrimPrefix(headers[0], "Bearer ")) == "" {
		return nil, fail(401, "AUTHENTICATION_REQUIRED", "A4 资产目录需要可验证的登录凭据")
	}
	base := s.abcBaseURL()
	if base == "" {
		return nil, fail(503, "CAPABILITY_UNAVAILABLE", "A4 资产目录未连接")
	}
	return &abc.Client{BaseURL: base, Authorization: headers[0]}, nil
}

func (s *Server) runtimeA4Client(p governance.Principal) (*abc.Client, error) {
	if s.catalogMode() != "abc" {
		return nil, nil
	}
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
	client, err := s.a4SelectorClient(r)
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
	client, err := s.a4SelectorClient(r)
	if err != nil {
		return err
	}
	var result map[string]any
	if strings.EqualFold(strings.TrimSpace(level), "EXECUTION_CONTEXT") {
		result, err = client.GetContext(r.Context(), assetID, level)
		if err != nil {
			return a4SelectorError(err)
		}
	} else {
		bundle, bundleErr := client.GetContextBundle(r.Context(), abc.ContextBundleOptions{
			AssetID: assetID, Level: level,
		})
		if bundleErr != nil {
			return a4SelectorError(bundleErr)
		}
		result = abc.MapContextBundleResponse(assetID, bundle)
	}
	w.Header().Set("Cache-Control", "no-store")
	Write(w, result)
	return nil
}
