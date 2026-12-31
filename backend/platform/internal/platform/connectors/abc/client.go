package abc

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net/http"
	"net/url"
	"regexp"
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
	// ContextV2 opts in to a4.context-bundle.consumer.v2. A failed v2 read never falls back to v1.
	ContextV2 bool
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

const ContextBundleContractRevision = "a4.context-bundle.consumer.v1"
const ContextBundleContractRevisionV2 = "a4.context-bundle.consumer.v2"

type ContextBundleBudget struct {
	Units         *int `json:"units,omitempty"`
	Relations     *int `json:"relations,omitempty"`
	ResponseBytes *int `json:"response_bytes,omitempty"`
	Seconds       *int `json:"seconds,omitempty"`
}

type ContextBundleOptions struct {
	AssetID        string
	Exact          json.RawMessage
	Steps          []string
	Perspectives   []string
	Level          string
	Depth          *int
	IncludeRelated *bool
	Budget         *ContextBundleBudget
	// v2 only.
	IncludeOptional  *bool
	ResourceRevision *int
	ResourceActive   *int
}

type ContextBundleResponse struct {
	ContractRevision string           `json:"contract_revision"`
	Status           string           `json:"status"`
	View             string           `json:"view"`
	Level            string           `json:"level"`
	ObservedAt       string           `json:"observed_at"`
	Depth            int              `json:"depth"`
	Primary          []map[string]any `json:"primary"`
	Contents         []map[string]any `json:"contents"`
	Relations        []map[string]any `json:"relations"`
	Followup         []map[string]any `json:"followup"`
	Completeness     string           `json:"completeness"`
	Limits           []string         `json:"limits"`
	Truncated        bool             `json:"truncated"`
	Warnings         []string         `json:"warnings"`

	Scope              []map[string]any `json:"scope,omitempty"`
	DependencyCoverage string           `json:"dependency_coverage,omitempty"`
	ExecutionReadiness string           `json:"execution_readiness,omitempty"`
}

func (c *Client) httpClient() *http.Client {
	// A4 execution-context resolution can take longer than the old 8s
	// budget (it is aligned with the 15s A4 observation budget). Keep the
	// selector/detail client above that budget so slow-but-successful A4
	// responses are not reported as an unavailable catalog.
	client := http.Client{Timeout: 20 * time.Second}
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
	return c.DiscoverFiltered(ctx, query, domain, "", "", "CONSUMER", after, limit)
}

// A4 signs keyword-search cursors as offset.signature; listing cursors are asset ids.
var searchCursor = regexp.MustCompile(`^[0-9]{1,2}\.[a-f0-9]{64}$`)

// DiscoverFiltered forwards A4 catalog filters used by the P2 governance check.
func (c *Client) DiscoverFiltered(ctx context.Context, query, domain, tag, kind, view, after string, limit int) ([]map[string]any, string, error) {
	if strings.TrimSpace(c.BaseURL) == "" {
		return nil, "", fmt.Errorf("ABC_BASE_URL unset")
	}
	if limit < 1 {
		limit = 20
	}
	if limit > 20 {
		limit = 20
	}
	if view == "" {
		view = "CONSUMER"
	}
	q := url.Values{}
	q.Set("view", view)
	q.Set("limit", strconv.Itoa(limit))
	if domain != "" {
		q.Set("domain", domain)
	}
	if tag != "" {
		q.Set("tag", tag)
	}
	if kind != "" {
		q.Set("kind", kind)
	}
	query = strings.TrimSpace(query)
	if after != "" && query != "" && searchCursor.MatchString(after) {
		q.Set("cursor", after)
	} else if after != "" {
		q.Set("after", after)
	}
	if query != "" {
		q.Set("query", query)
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
		Items      []map[string]any `json:"items"`
		NextAfter  string           `json:"next_after"`
		NextCursor string           `json:"next_cursor"`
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
	for _, raw := range parsed.Items {
		items = append(items, MapDiscoverItem(raw))
	}
	if parsed.NextCursor != "" {
		return items, parsed.NextCursor, nil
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

// ErrInvalidContextOptions marks caller-supplied options rejected before any request.
var ErrInvalidContextOptions = errors.New("invalid context bundle options")

func (c *Client) GetContextBundle(ctx context.Context, options ContextBundleOptions) (ContextBundleResponse, error) {
	if strings.TrimSpace(c.BaseURL) == "" || strings.TrimSpace(options.AssetID) == "" {
		return ContextBundleResponse{}, fmt.Errorf("ABC_BASE_URL or asset_id unset")
	}
	level := strings.ToUpper(strings.TrimSpace(options.Level))
	if level == "" {
		level = "STANDARD"
	}
	if level != "SUMMARY" && level != "STANDARD" {
		return ContextBundleResponse{}, fmt.Errorf("invalid context bundle level")
	}
	if len(options.Steps) > 12 || len(options.Perspectives) > 12 {
		return ContextBundleResponse{}, fmt.Errorf("context bundle method selection exceeds limit")
	}
	if options.Depth != nil && (*options.Depth < 0 || *options.Depth > 2) {
		return ContextBundleResponse{}, fmt.Errorf("invalid context bundle depth")
	}
	if options.Budget != nil {
		for _, bound := range []struct {
			value *int
			min   int
			max   int
		}{
			{options.Budget.Units, 1, 24},
			{options.Budget.Relations, 1, 64},
			{options.Budget.ResponseBytes, 1, 196608},
			{options.Budget.Seconds, 1, 15},
		} {
			if bound.value != nil && (*bound.value < bound.min || *bound.value > bound.max) {
				return ContextBundleResponse{}, fmt.Errorf("%w: budget", ErrInvalidContextOptions)
			}
		}
	}
	reference := map[string]any{"asset_id": options.AssetID}
	hasExact := len(options.Exact) > 0 && string(options.Exact) != "null"
	pinned := options.ResourceRevision != nil || options.ResourceActive != nil
	if !c.ContextV2 && (pinned || options.IncludeOptional != nil) {
		return ContextBundleResponse{}, fmt.Errorf("option requires context bundle v2")
	}
	if pinned {
		if options.ResourceRevision == nil || options.ResourceActive == nil || *options.ResourceRevision < 1 ||
			*options.ResourceActive < 1 || hasExact || len(options.Steps) > 0 || len(options.Perspectives) > 0 {
			return ContextBundleResponse{}, fmt.Errorf("invalid resource reference")
		}
		reference["resource_revision"] = *options.ResourceRevision
		reference["activation_revision"] = *options.ResourceActive
	}
	if len(options.Exact) > 0 && string(options.Exact) != "null" {
		var exact map[string]any
		decoder := json.NewDecoder(bytes.NewReader(options.Exact))
		decoder.UseNumber()
		if err := decoder.Decode(&exact); err != nil {
			return ContextBundleResponse{}, fmt.Errorf("%w: exact reference", ErrInvalidContextOptions)
		}
		if err := decoder.Decode(new(json.RawMessage)); err != io.EOF {
			return ContextBundleResponse{}, fmt.Errorf("exact reference must contain one JSON value")
		}
		reference["exact"] = exact
	}
	if len(options.Steps) > 0 {
		reference["steps"] = options.Steps
	}
	if len(options.Perspectives) > 0 {
		reference["perspectives"] = options.Perspectives
	}
	requestBody := map[string]any{
		"references": []map[string]any{reference},
		"view":       "CONSUMER",
		"level":      level,
	}
	revision := ContextBundleContractRevision
	if c.ContextV2 {
		revision = ContextBundleContractRevisionV2
		requestBody["contract_revision"] = revision
		if options.IncludeOptional != nil {
			requestBody["include_optional"] = *options.IncludeOptional
		}
	}
	if options.Depth != nil {
		requestBody["depth"] = *options.Depth
	}
	if options.IncludeRelated != nil {
		requestBody["include_related"] = *options.IncludeRelated
	}
	if options.Budget != nil {
		requestBody["budget"] = options.Budget
	}
	encoded, err := json.Marshal(requestBody)
	if err != nil {
		return ContextBundleResponse{}, err
	}
	if len(encoded) > 32768 {
		return ContextBundleResponse{}, &RemoteError{
			Status: http.StatusRequestEntityTooLarge, Code: "REQUEST_LIMIT",
		}
	}
	endpoint := strings.TrimRight(c.BaseURL, "/") + "/api/a4/context-bundle"
	req, err := http.NewRequestWithContext(ctx, http.MethodPost, endpoint, bytes.NewReader(encoded))
	if err != nil {
		return ContextBundleResponse{}, err
	}
	c.setHeaders(req)
	req.Header.Set("Content-Type", "application/json")
	client := c.httpClient()
	if client.Timeout < 16*time.Second {
		client.Timeout = 16 * time.Second
	}
	resp, err := client.Do(req)
	if err != nil {
		return ContextBundleResponse{}, err
	}
	defer resp.Body.Close()
	body, err := io.ReadAll(io.LimitReader(resp.Body, 196608+1))
	if err != nil {
		return ContextBundleResponse{}, err
	}
	if len(body) > 196608 {
		return ContextBundleResponse{}, &RemoteError{
			Status: http.StatusRequestEntityTooLarge, Code: "RESPONSE_LIMIT",
		}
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
		return ContextBundleResponse{}, &RemoteError{Status: resp.StatusCode, Code: code}
	}
	var parsed ContextBundleResponse
	decoder := json.NewDecoder(bytes.NewReader(body))
	decoder.UseNumber()
	if err := decoder.Decode(&parsed); err != nil {
		return ContextBundleResponse{}, err
	}
	if err := decoder.Decode(new(json.RawMessage)); err != io.EOF {
		return ContextBundleResponse{}, fmt.Errorf("ABC response must contain a single JSON value")
	}
	if c.ContextV2 {
		switch parsed.DependencyCoverage {
		case "COVERED", "INCOMPLETE", "PENDING", "NOT_CHECKED":
		default:
			return ContextBundleResponse{}, fmt.Errorf("ABC context bundle coverage mismatch")
		}
		if parsed.ExecutionReadiness != "UNKNOWN" {
			return ContextBundleResponse{}, fmt.Errorf("ABC context bundle readiness mismatch")
		}
	} else {
		parsed.Scope, parsed.DependencyCoverage, parsed.ExecutionReadiness = nil, "", ""
	}
	if parsed.ContractRevision != revision || parsed.Status != "OK" ||
		parsed.View != "CONSUMER" || len(parsed.Primary) == 0 {
		return ContextBundleResponse{}, fmt.Errorf("ABC context bundle response mismatch")
	}
	found := false
	for _, primary := range parsed.Primary {
		if primary["asset_id"] == options.AssetID {
			found = true
			break
		}
	}
	if !found {
		return ContextBundleResponse{}, fmt.Errorf("ABC context bundle primary mismatch")
	}
	return parsed, nil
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
		"domains", "categories", "technical_types", "tags", "professional_name",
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
		out["execution"] = normalizeContextExecution(exec)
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
		if pv := contextVersion(asset, ver); pv != "" {
			out["resolved_version"] = pv
		}
		if rev, ok := ver["activation_revision"]; ok && rev != nil {
			out["activation_revision"] = rev
		}
	}
	return out
}

func MapContextBundleResponse(assetID string, bundle ContextBundleResponse) map[string]any {
	var exact map[string]any
	for _, primary := range bundle.Primary {
		if primary["asset_id"] == assetID {
			exact, _ = primary["exact"].(map[string]any)
			break
		}
	}
	item := map[string]any{
		"asset_id": assetID, "level": bundle.Level, "data_source": "ABC_A4",
		"execution_readiness": "NOT_READY", "execution_status": "NOT_READY",
	}
	if exact != nil {
		item["exact_reference"] = exact
		if version, ok := exact["version"].(string); ok {
			item["resolved_version"] = version
		}
		if revision, ok := exact["activation_revision"]; ok {
			item["activation_revision"] = revision
		}
	}
	for _, content := range bundle.Contents {
		reference, _ := content["reference"].(map[string]any)
		if reference["asset_id"] != assetID {
			continue
		}
		if professional, ok := content["content"]; ok {
			item["professional_content"] = professional
		}
		if label, ok := content["label"]; ok {
			item["label"] = label
		}
		item["asset_kind"] = content["asset_kind"]
		item["source"] = content["source"]
		item["untrusted"] = true
		break
	}
	return map[string]any{
		"asset_id": assetID, "level": bundle.Level, "data_source": "ABC_A4",
		"items": []map[string]any{item}, "exact_reference": exact,
		"completeness": bundle.Completeness, "limits": bundle.Limits,
		"truncated": bundle.Truncated, "warnings": bundle.Warnings,
		"contract_revision": bundle.ContractRevision,
	}
}

func ContextBundleFamilies(bundle ContextBundleResponse) []string {
	present := map[string]bool{}
	for _, content := range bundle.Contents {
		kind, _ := content["asset_kind"].(string)
		switch {
		case strings.HasPrefix(kind, "B1_"):
			present["B1"] = true
		case strings.HasPrefix(kind, "B2_"):
			present["B2"] = true
		case strings.HasPrefix(kind, "B3"):
			present["B3"] = true
		case kind == "C1_RESOURCE":
			present["C1"] = true
		}
	}
	families := make([]string, 0, 4)
	for _, family := range []string{"B1", "B2", "B3", "C1"} {
		if present[family] {
			families = append(families, family)
		}
	}
	return families
}

func MissingContextFamilies(bundle ContextBundleResponse) []string {
	present := map[string]bool{}
	for _, family := range ContextBundleFamilies(bundle) {
		present[family] = true
	}
	missing := make([]string, 0, 4)
	for _, family := range []string{"B1", "B2", "B3", "C1"} {
		if !present[family] {
			missing = append(missing, family)
		}
	}
	return missing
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
		item["execution"] = normalizeContextExecution(exec)
		status, _ := exec["status"].(string)
		item["execution_readiness"] = MapExecutionReadiness(status)
		item["execution_status"] = status
	} else {
		item["execution_readiness"] = "NOT_READY"
		item["execution_status"] = "NOT_READY"
	}
	if v, ok := a4["asset"].(map[string]any); ok {
		if ver, ok := v["version"].(map[string]any); ok {
			if pv := contextVersion(v, ver); pv != "" {
				item["resolved_version"] = pv
			}
			if rev, ok := ver["activation_revision"]; ok && rev != nil {
				item["activation_revision"] = rev
			}
		}
	}
	return item
}

func contextVersion(asset, version map[string]any) string {
	kind, _ := asset["kind"].(string)
	keys := []string{"package_version", "professional_version"}
	if strings.HasPrefix(kind, "B2_") || strings.HasPrefix(kind, "B3_") {
		keys[0], keys[1] = keys[1], keys[0]
	}
	for _, key := range keys {
		if v, ok := version[key].(string); ok && strings.TrimSpace(v) != "" {
			return v
		}
	}
	return ""
}

func normalizeContextExecution(exec map[string]any) map[string]any {
	out := make(map[string]any, len(exec)+1)
	for key, value := range exec {
		out[key] = value
	}
	if _, ok := out["config_ref"]; !ok {
		if references, ok := exec["references"].(map[string]any); ok {
			if configRef, ok := references["config_ref"]; ok {
				out["config_ref"] = configRef
			}
		}
	}
	// A4 projects the binding as flat fields; C2 expects those identity fields
	// inside its ConfigKey. Preserve the pinned revision and digest verbatim.
	if ref, ok := out["config_ref"].(map[string]any); ok && ref["key"] == nil {
		asset, _ := ref["asset_id"].(string)
		mapping, _ := ref["mapping_id"].(string)
		if asset != "" && mapping != "" && ref["revision"] != nil && ref["digest"] != nil {
			out["config_ref"] = map[string]any{
				"key":      map[string]any{"asset_id": asset, "mapping_id": mapping},
				"revision": ref["revision"], "digest": ref["digest"],
			}
		}
	}
	return out
}

func MapExecutionReadiness(a4Status string) string {
	switch strings.ToUpper(strings.TrimSpace(a4Status)) {
	case "COMPATIBLE":
		return "READY"
	default:
		return "NOT_READY"
	}
}
