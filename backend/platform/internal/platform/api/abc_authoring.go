package api

import (
	"bytes"
	"encoding/json"
	"io"
	"net/http"
	"strings"
	"time"
)

const abcAuthoringBodyLimit = 3 * 1024 * 1024

func (s *Server) registerABCAsset(w http.ResponseWriter, r *http.Request) error {
	return s.abcAuthoring(w, r, "/api/a1/assets")
}

func (s *Server) importABCModel(w http.ResponseWriter, r *http.Request) error {
	return s.abcAuthoring(w, r, "/api/b1/model-imports")
}

func (s *Server) browseABCVersion(w http.ResponseWriter, r *http.Request) error {
	return s.abcAuthoring(w, r, "/api/b1/version-browser")
}

func (s *Server) listABCModelVersions(w http.ResponseWriter, r *http.Request) error {
	return s.abcAuthoring(w, r, "/api/b1/model-versions")
}

func (s *Server) browseABCReferences(w http.ResponseWriter, r *http.Request) error {
	return s.abcAuthoring(w, r, "/api/b1/version-references")
}

func (s *Server) browseABCGraph(w http.ResponseWriter, r *http.Request) error {
	return s.abcAuthoring(w, r, "/api/b1/version-graph")
}

func (s *Server) discoverABCModels(w http.ResponseWriter, r *http.Request) error {
	return s.abcAuthoring(w, r, "/api/b1/model-discovery")
}

func (s *Server) compareABCVersions(w http.ResponseWriter, r *http.Request) error {
	return s.abcAuthoring(w, r, "/api/b1/version-comparison")
}

func (s *Server) abcAuthoring(w http.ResponseWriter, r *http.Request, path string) error {
	role := Principal(r).Role
	if role != "engineer" && role != "admin" {
		return fail(403, "AUTHORIZATION_DENIED", "当前账户无权编制资产")
	}
	// The A/B host must independently validate this credential and apply its own policy.
	credentials := r.Header.Values("Authorization")
	if len(credentials) != 1 || !strings.HasPrefix(credentials[0], "Bearer ") || len(credentials[0]) == len("Bearer ") {
		return fail(401, "AUTHENTICATION_REQUIRED", "资产编制需要可验证的登录凭据")
	}
	base := strings.TrimRight(s.abcBaseURL(), "/")
	if base == "" {
		return fail(503, "UNAVAILABLE", "A1/B1 编制服务未连接")
	}
	body, err := io.ReadAll(io.LimitReader(r.Body, abcAuthoringBodyLimit+1))
	if err != nil {
		return fail(400, "INVALID_REQUEST", "无法读取提交内容")
	}
	if len(body) > abcAuthoringBodyLimit {
		return fail(413, "PAYLOAD_TOO_LARGE", "提交内容超过大小上限")
	}
	request, err := http.NewRequestWithContext(r.Context(), http.MethodPost, base+path, bytes.NewReader(body))
	if err != nil {
		return fail(503, "UNAVAILABLE", "A1/B1 编制服务不可用")
	}
	request.Header.Set("Authorization", credentials[0])
	request.Header.Set("Content-Type", "application/json")
	client := &http.Client{
		Timeout: 20 * time.Second,
		CheckRedirect: func(*http.Request, []*http.Request) error {
			return http.ErrUseLastResponse
		},
	}
	response, err := client.Do(request)
	if err != nil {
		return fail(503, "UNAVAILABLE", "A1/B1 编制服务不可用")
	}
	defer response.Body.Close()
	payload, err := io.ReadAll(io.LimitReader(response.Body, 4*1024*1024+1))
	if err != nil || len(payload) > 4*1024*1024 || !json.Valid(payload) {
		return fail(503, "UNAVAILABLE", "A1/B1 编制响应不可用")
	}
	switch response.StatusCode {
	case 200, 400, 401, 403, 404, 409, 413, 422, 503:
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		w.Header().Set("Cache-Control", "no-store")
		w.WriteHeader(response.StatusCode)
		_, _ = w.Write(payload)
		return nil
	default:
		return fail(503, "UNAVAILABLE", "A1/B1 编制服务不可用")
	}
}
