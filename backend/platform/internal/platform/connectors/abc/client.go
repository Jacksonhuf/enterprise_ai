package abc

import (
	"bytes"
	"context"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"net/url"
	"strconv"
	"strings"
	"time"
)

// Client performs read-only BE-09 A4 catalog HTTP calls from F/G server-side only.
type Client struct {
	BaseURL       string
	Authorization string
	Delegation    string
	RequestID     string
	HTTP          *http.Client
}

type DiscoverOptions struct {
	Query          string
	Domain         string
	Kind           string
	After          string
	Cursor         string
	Clues          []string
	Expanded       []string
	PreferKinds    []string
	UnitKind       string
	IncludeRelated *bool
	Limit          int
}

type DiscoverPage struct {
	Items                []map[string]any
	NextAfter            string
	NextCursor           string
	Status               string
	Ambiguous            bool
	Completeness         string
	EvidenceCompleteness string
}

func (c *Client) httpClient() *http.Client {
	client := http.Client{Timeout: 8 * time.Second}
	if c.HTTP != nil {
		client = *c.HTTP
	}
	client.CheckRedirect = func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse }
	return &client
}

func (c *Client) setHeaders(req *http.Request) {
	req.Header.Set("Accept", "application/json")
	if c.Authorization != "" {
		req.Header.Set("Authorization", c.Authorization)
	}
	if c.Delegation != "" {
		req.Header.Set("X-Delegation-Token", c.Delegation)
	}
	if c.RequestID != "" {
		req.Header.Set("X-Request-ID", c.RequestID)
	}
}

// Discover maps GET /api/a4/assets into F/G selector item rows.
func (c *Client) Discover(ctx context.Context, query, domain, after string, limit int) ([]map[string]any, string, error) {
	if strings.TrimSpace(c.BaseURL) == "" {
		return nil, "", fmt.Errorf("ABC_BASE_URL unset")
	}
	if limit < 1 {
		limit = 20
	}
	if limit > 20 {
		limit = 20
	}
	q := url.Values{}
	q.Set("view", "CONSUMER")
	q.Set("limit", strconv.Itoa(limit))
	if domain != "" {
		q.Set("domain", domain)
	}
	if after != "" {
		q.Set("after", after)
	}
	endpoint := strings.TrimRight(c.BaseURL, "/") + "/api/a4/assets?" + q.Encode()
	req, err := http.NewRequestWithContext(ctx, http.MethodGet, endpoint, nil)
	if err != nil {
		return nil, "", err
	}
	c.setHeaders(req)
	resp, err := c.httpClient().Do(req)
	if err != nil {
		return nil, "", err
	}
	defer resp.Body.Close()
	body, err := io.ReadAll(io.LimitReader(resp.Body, 1<<20+1))
	if err != nil {
		return nil, "", err
	}
	if len(body) > 1<<20 {
		return nil, "", fmt.Errorf("ABC response too large")
	}
	if resp.StatusCode != http.StatusOK {
		var errBody struct {
			Error struct {
				Code string `json:"code"`
			} `json:"error"`
		}
		_ = json.Unmarshal(body, &errBody)
		code := errBody.Error.Code
		if code == "" {
			code = "UNAVAILABLE"
		}
		return nil, "", &RemoteError{Status: resp.StatusCode, Code: code}
	}
	var parsed struct {
		Items     []map[string]any `json:"items"`
		NextAfter string           `json:"next_after"`
	}
	decoder := json.NewDecoder(bytes.NewReader(body))
	decoder.UseNumber()
	if err := decoder.Decode(&parsed); err != nil {
		return nil, "", err
	}
	if err := decoder.Decode(new(json.RawMessage)); err != io.EOF {
		return nil, "", fmt.Errorf("ABC response must contain a single JSON value")
	}
	items := make([]map[string]any, 0, len(parsed.Items))
	search := strings.ToLower(strings.TrimSpace(query))
	for _, raw := range parsed.Items {
		item := MapDiscoverItem(raw)
		if search != "" &&
			!strings.Contains(strings.ToLower(item["asset_id"].(string)), search) &&
			!strings.Contains(strings.ToLower(item["name"].(string)), search) &&
			!strings.Contains(strings.ToLower(item["summary"].(string)), search) {
			continue
		}
		items = append(items, item)
	}
	return items, parsed.NextAfter, nil
}

// DiscoverCatalog exposes the complete A4 discovery contract to trusted F/G
// runtime tools, including search evidence, ambiguity, and opaque cursors.
func (c *Client) DiscoverCatalog(ctx context.Context, options DiscoverOptions) (DiscoverPage, error) {
	if strings.TrimSpace(c.BaseURL) == "" {
		return DiscoverPage{}, fmt.Errorf("ABC_BASE_URL unset")
	}
	limit := options.Limit
	if limit < 1 {
		limit = 20
	}
	if limit > 20 {
		limit = 20
	}
	q := url.Values{}
	q.Set("view", "CONSUMER")
	q.Set("limit", strconv.Itoa(limit))
	for key, value := range map[string]string{
		"query":     options.Query,
		"domain":    options.Domain,
		"kind":      options.Kind,
		"after":     options.After,
		"cursor":    options.Cursor,
		"unit_kind": options.UnitKind,
	} {
		if strings.TrimSpace(value) != "" {
			q.Set(key, value)
		}
	}
	for key, values := range map[string][]string{
		"clues":        options.Clues,
		"expanded":     options.Expanded,
		"prefer_kinds": options.PreferKinds,
	} {
		if len(values) > 0 {
			encoded, err := json.Marshal(values)
			if err != nil {
				return DiscoverPage{}, err
			}
			q.Set(key, string(encoded))
		}
	}
	if options.IncludeRelated != nil {
		q.Set("include_related", strconv.FormatBool(*options.IncludeRelated))
	}
	endpoint := strings.TrimRight(c.BaseURL, "/") + "/api/a4/assets?" + q.Encode()
	req, err := http.NewRequestWithContext(ctx, http.MethodGet, endpoint, nil)
	if err != nil {
		return DiscoverPage{}, err
	}
	c.setHeaders(req)
	resp, err := c.httpClient().Do(req)
	if err != nil {
		return DiscoverPage{}, err
	}
	defer resp.Body.Close()
	body, err := io.ReadAll(io.LimitReader(resp.Body, 1<<20+1))
	if err != nil {
		return DiscoverPage{}, err
	}
	if len(body) > 1<<20 {
		return DiscoverPage{}, fmt.Errorf("ABC response too large")
	}
	if resp.StatusCode != http.StatusOK {
		var errBody struct {
			Error struct {
				Code string `json:"code"`
			} `json:"error"`
		}
		_ = json.Unmarshal(body, &errBody)
		code := errBody.Error.Code
		if code == "" {
			code = "UNAVAILABLE"
		}
		return DiscoverPage{}, &RemoteError{Status: resp.StatusCode, Code: code}
	}
	var parsed struct {
		Items                []map[string]any `json:"items"`
		NextAfter            string           `json:"next_after"`
		NextCursor           string           `json:"next_cursor"`
		Status               string           `json:"status"`
		Ambiguous            bool             `json:"ambiguous"`
		Completeness         string           `json:"completeness"`
		EvidenceCompleteness string           `json:"evidence_completeness"`
	}
	decoder := json.NewDecoder(bytes.NewReader(body))
	decoder.UseNumber()
	if err := decoder.Decode(&parsed); err != nil {
		return DiscoverPage{}, err
	}
	if err := decoder.Decode(new(json.RawMessage)); err != io.EOF {
		return DiscoverPage{}, fmt.Errorf("ABC response must contain a single JSON value")
	}
	items := make([]map[string]any, 0, len(parsed.Items))
	for _, raw := range parsed.Items {
		items = append(items, MapDiscoverItem(raw))
	}
	status := parsed.Status
	if status == "" {
		if len(items) == 0 {
			status = "NO_MATCH"
		} else {
			status = "MATCHES"
		}
	}
	return DiscoverPage{
		Items: items, NextAfter: parsed.NextAfter, NextCursor: parsed.NextCursor,
		Status: status, Ambiguous: parsed.Ambiguous,
		Completeness: parsed.Completeness, EvidenceCompleteness: parsed.EvidenceCompleteness,
	}, nil
}

// GetContext reads GET /api/a4/assets/{asset_id}/context for selector detail / release hints.
func (c *Client) GetContext(ctx context.Context, assetID, level string) (map[string]any, error) {
	if strings.TrimSpace(c.BaseURL) == "" || strings.TrimSpace(assetID) == "" {
		return nil, fmt.Errorf("ABC_BASE_URL or asset_id unset")
	}
	lvl := strings.ToUpper(strings.TrimSpace(level))
	if lvl == "" {
		lvl = "STANDARD"
	}
	q := url.Values{}
	q.Set("level", lvl)
	q.Set("view", "CONSUMER")
	path := strings.TrimRight(c.BaseURL, "/") + "/api/a4/assets/" + url.PathEscape(assetID) + "/context?" + q.Encode()
	req, err := http.NewRequestWithContext(ctx, http.MethodGet, path, nil)
	if err != nil {
		return nil, err
	}
	c.setHeaders(req)
	resp, err := c.httpClient().Do(req)
	if err != nil {
		return nil, err
	}
	defer resp.Body.Close()
	body, err := io.ReadAll(io.LimitReader(resp.Body, 1<<20+1))
	if err != nil {
		return nil, err
	}
	if len(body) > 1<<20 {
		return nil, fmt.Errorf("ABC response too large")
	}
	if resp.StatusCode != http.StatusOK {
		var errBody struct {
			Error struct {
				Code string `json:"code"`
			} `json:"error"`
		}
		_ = json.Unmarshal(body, &errBody)
		code := errBody.Error.Code
		if code == "" {
			code = "UNAVAILABLE"
		}
		return nil, &RemoteError{Status: resp.StatusCode, Code: code}
	}
	var parsed map[string]any
	decoder := json.NewDecoder(bytes.NewReader(body))
	decoder.UseNumber()
	if err := decoder.Decode(&parsed); err != nil {
		return nil, err
	}
	if err := decoder.Decode(new(json.RawMessage)); err != io.EOF {
		return nil, fmt.Errorf("ABC response must contain a single JSON value")
	}
	return MapContextResponse(parsed), nil
}

// RemoteError is a non-sensitive ABC catalog failure for fallback handling.
type RemoteError struct {
	Status int
	Code   string
}

func (e *RemoteError) Error() string { return e.Code }

func MapKindToAssetType(kind string) string {
	switch kind {
	case "B1_MODEL":
		return "KNOWLEDGE"
	case "B2_METRIC", "METRIC":
		return "METRIC"
	case "B2_RULE", "RULE":
		return "RULE"
	case "B31_EXPERIENCE", "B32_METHOD", "B33_JUDGMENT", "B34_DECISION", "B35_ACTION":
		return "METHOD"
	default:
		return "KNOWLEDGE"
	}
}

func MapDiscoverItem(a4 map[string]any) map[string]any {
	id, _ := a4["asset_id"].(string)
	kind, _ := a4["kind"].(string)
	name, _ := a4["name"].(string)
	version := formatVersion(a4)
	item := map[string]any{
		"asset_id":           id,
		"asset_type":         MapKindToAssetType(kind),
		"name":               name,
		"summary":            joinDomains(a4),
		"effective_version":  version,
		"lifecycle_revision": a4["lifecycle_revision"],
		"data_source":        "ABC_A4",
		"kind":               kind,
		"status":             a4["status"],
	}
	for _, key := range []string{
		"categories", "technical_types", "tags", "professional_name",
		"professional_domain", "score", "type_preferred", "matches",
		"associations", "matches_truncated", "match_kind", "exact_reference",
	} {
		if value, ok := a4[key]; ok {
			item[key] = value
		}
	}
	return item
}

func formatVersion(a4 map[string]any) string {
	if rev, ok := a4["lifecycle_revision"]; ok && rev != nil {
		switch v := rev.(type) {
		case float64:
			return fmt.Sprintf("r%d", int(v))
		case json.Number:
			if i, err := v.Int64(); err == nil {
				return fmt.Sprintf("r%d", i)
			}
		}
	}
	return "目录未提供版本"
}

func joinDomains(a4 map[string]any) string {
	raw, ok := a4["domains"].([]any)
	if !ok || len(raw) == 0 {
		return "认知平台 A4 目录"
	}
	parts := make([]string, 0, len(raw))
	for _, d := range raw {
		if s, ok := d.(string); ok && s != "" {
			parts = append(parts, s)
		}
	}
	if len(parts) == 0 {
		return "认知平台 A4 目录"
	}
	return strings.Join(parts, " · ")
}

// MapContextResponse projects BE-09 context into F/G selector detail fields (release-check still uses D/E).
func MapContextResponse(a4 map[string]any) map[string]any {
	asset, _ := a4["asset"].(map[string]any)
	assetID, _ := asset["asset_id"].(string)
	out := map[string]any{
		"asset_id":    assetID,
		"level":       a4["level"],
		"data_source": "ABC_A4",
		"items":       []map[string]any{MapContextItem(assetID, a4)},
	}
	if prof, ok := a4["professional"].(map[string]any); ok {
		out["professional"] = prof
		if label, ok := prof["model_label"].(string); ok && label != "" {
			out["mapping_version"] = label
		} else if d, ok := prof["model_name"].(string); ok && d != "" {
			out["mapping_version"] = d
		}
		if digest, ok := prof["package_digest"].(string); ok && digest != "" {
			out["package_digest"] = digest
		}
	}
	if exact, ok := a4["exact_reference"].(map[string]any); ok && len(exact) > 0 {
		out["exact_reference"] = exact
	}
	if exec, ok := a4["execution"].(map[string]any); ok {
		out["execution"] = exec
		status, _ := exec["status"].(string)
		out["execution_readiness"] = MapExecutionReadiness(status)
		if refs, ok := exec["references"].([]any); ok {
			for _, ref := range refs {
				row, ok := ref.(map[string]any)
				if !ok {
					continue
				}
				if id, ok := row["evidence_id"].(string); ok && id != "" {
					out["evidence_id"] = id
					break
				}
			}
		}
	} else {
		out["execution_readiness"] = "NOT_READY"
	}
	if associations, ok := a4["associations"].(map[string]any); ok {
		out["associations"] = associations
	}
	if ver, ok := asset["version"].(map[string]any); ok {
		if pv, ok := ver["package_version"].(string); ok {
			out["resolved_version"] = pv
		}
		if rev, ok := ver["activation_revision"]; ok && rev != nil {
			out["activation_revision"] = rev
		}
	}
	return out
}

func MapContextItem(assetID string, a4 map[string]any) map[string]any {
	item := map[string]any{"asset_id": assetID, "level": a4["level"], "data_source": "ABC_A4"}
	if professional, ok := a4["professional"].(map[string]any); ok {
		item["professional_content"] = professional
	}
	if associations, ok := a4["associations"].(map[string]any); ok {
		item["associations"] = associations
	}
	if exact, ok := a4["exact_reference"].(map[string]any); ok && len(exact) > 0 {
		item["exact_reference"] = exact
	}
	if exec, ok := a4["execution"].(map[string]any); ok {
		status, _ := exec["status"].(string)
		item["execution_readiness"] = MapExecutionReadiness(status)
		item["execution_status"] = status
	} else {
		item["execution_readiness"] = "NOT_READY"
		item["execution_status"] = "NOT_READY"
	}
	if v, ok := a4["asset"].(map[string]any); ok {
		if ver, ok := v["version"].(map[string]any); ok {
			if pv, ok := ver["package_version"].(string); ok {
				item["resolved_version"] = pv
			}
			if rev, ok := ver["activation_revision"]; ok && rev != nil {
				item["activation_revision"] = rev
			}
		}
	}
	return item
}

func MapExecutionReadiness(a4Status string) string {
	switch strings.ToUpper(strings.TrimSpace(a4Status)) {
	case "COMPATIBLE":
		return "READY"
	default:
		return "NOT_READY"
	}
}
