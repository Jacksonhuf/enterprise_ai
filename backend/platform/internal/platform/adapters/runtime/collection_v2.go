package runtime

import (
	"bytes"
	"context"
	"encoding/json"
	"fmt"
	"regexp"
	"slices"
	"strings"

	app "github.com/Tencent/WeKnora/internal/platform/applications"
)

// Collection queries follow c2.semantic-query.v2. D caps one page at the task limit.
const collectionPageLimit = 100

var (
	queryToken  = regexp.MustCompile(`^[A-Za-z0-9][A-Za-z0-9._+-]{0,63}$`)
	queryIRI    = regexp.MustCompile(`^(urn:|https?://)[A-Za-z0-9._~:/?#@!$&'()*+,;=%-]+$`)
	queryCursor = regexp.MustCompile(`^[1-9][0-9]{0,18}\.[a-f0-9]{64}$`)
)

func isIRI(s string) bool      { return len(s) <= 1024 && queryIRI.MatchString(s) }
func isQueryKey(s string) bool { return queryToken.MatchString(s) || isIRI(s) }

type condition struct {
	Op         string          `json:"op"`
	Property   string          `json:"property,omitempty"`
	Operator   string          `json:"operator,omitempty"`
	Value      json.RawMessage `json:"value,omitempty"`
	Conditions []*condition    `json:"conditions,omitempty"`
	Path       []string        `json:"path,omitempty"`
	Where      *condition      `json:"where,omitempty"`
	Name       string          `json:"name,omitempty"`
}

type expansion struct {
	Path  []string `json:"path"`
	Mode  string   `json:"mode"`
	Match string   `json:"match,omitempty"`
}

type projection struct {
	Name     string `json:"name"`
	Property string `json:"property"`
	At       int    `json:"at,omitempty"`
}

type collectionQuery struct {
	Version    int          `json:"query_version,omitempty"`
	ObjectItem string       `json:"object_item,omitempty"`
	Subject    string       `json:"subject,omitempty"`
	Where      *condition   `json:"where,omitempty"`
	Select     []projection `json:"select,omitempty"`
	Expand     *expansion   `json:"expand,omitempty"`
	Operation  string       `json:"operation,omitempty"`
	Limit      int          `json:"limit,omitempty"`
	Cursor     string       `json:"cursor,omitempty"`
	Descending bool         `json:"descending,omitempty"`
}

// collectionPage keeps the original query and cursor on the server for this turn.
type collectionPage struct {
	asset    string
	config   []byte
	query    collectionQuery
	cursor   string
	negative bool
}

// isCollectionRequest leaves the single-field v1 shape on its original path.
func isCollectionRequest(args json.RawMessage) bool {
	var keys map[string]json.RawMessage
	if json.Unmarshal(args, &keys) != nil {
		return true
	}
	_, field := keys["field_item"]
	_, offset := keys["offset"]
	return !field && !offset
}

func validPath(path []string) bool {
	return len(path) >= 1 && len(path) <= 4 && !slices.ContainsFunc(path, func(k string) bool { return !isQueryKey(k) })
}

type conditionCheck struct {
	nodes    int
	negative bool
	named    map[string][]string
}

func (c *conditionCheck) check(n *condition, hops, depth int, required bool) bool {
	c.nodes++
	if n == nil || c.nodes > 32 || depth > 8 {
		return false
	}
	test := n.Property != "" || n.Operator != "" || len(n.Value) > 0
	related := len(n.Path) > 0 || n.Where != nil || n.Name != ""
	switch n.Op {
	case "AND", "OR":
		if test || related || len(n.Conditions) < 1 || len(n.Conditions) > 16 {
			return false
		}
		for _, child := range n.Conditions {
			if !c.check(child, hops, depth+1, required && n.Op == "AND") {
				return false
			}
		}
		return true
	case "TEST":
		if related || len(n.Conditions) > 0 || !isQueryKey(n.Property) ||
			!slices.Contains([]string{"eq", "ne", "lt", "le", "gt", "ge", "in"}, n.Operator) {
			return false
		}
		var v any
		if decodeValue(n.Value, &v) != nil {
			return false
		}
		values := []any{v}
		if n.Operator == "in" {
			list, ok := v.([]any)
			if !ok || len(list) < 1 || len(list) > 100 {
				return false
			}
			values = list
		}
		for _, value := range values {
			if !scalar(value) {
				return false
			}
			if _, isBool := value.(bool); isBool && !slices.Contains([]string{"eq", "ne", "in"}, n.Operator) {
				return false
			}
		}
		return true
	case "EXISTS", "NOT_EXISTS":
		if test || len(n.Conditions) > 0 || !validPath(n.Path) || hops+len(n.Path) > 4 {
			return false
		}
		if n.Name != "" {
			if !required || n.Op != "EXISTS" || !queryToken.MatchString(n.Name) || c.named[n.Name] != nil {
				return false
			}
			c.named[n.Name] = n.Path
		}
		c.negative = c.negative || n.Op == "NOT_EXISTS"
		return n.Where == nil || c.check(n.Where, hops+len(n.Path), depth+1, false)
	}
	return false
}

func (q *collectionQuery) normalize() (*conditionCheck, string) {
	if q.Version != 0 && q.Version != 2 || q.Cursor != "" {
		return nil, "query version and cursor are bound by the server; use continue_from"
	}
	q.Version = 2
	if q.Operation == "" {
		q.Operation = "LIST"
	}
	if q.Limit == 0 {
		q.Limit = collectionPageLimit
	}
	if !isQueryKey(q.ObjectItem) || q.Subject != "" && !isIRI(q.Subject) ||
		q.Operation != "LIST" && q.Operation != "COUNT" || q.Limit < 1 || q.Limit > collectionPageLimit {
		return nil, "invalid collection query; provide a semantic object_item, LIST or COUNT and limit 1..100"
	}
	check := &conditionCheck{named: map[string][]string{}}
	if q.Where != nil && !check.check(q.Where, 0, 0, true) {
		return nil, "invalid where tree; use TEST, AND, OR, EXISTS or NOT_EXISTS within 32 nodes and 4 hops"
	}
	columns := []string{"subject"}
	if e := q.Expand; e != nil {
		matched := e.Mode == "MATCHED" && e.Match != "" && slices.Equal(check.named[e.Match], e.Path)
		if !validPath(e.Path) || !matched && !(e.Mode == "ALL" && e.Match == "") {
			return nil, "invalid expand; MATCHED needs a named required EXISTS on the same path"
		}
		for i := range e.Path {
			columns = append(columns, fmt.Sprintf("related_%d", i+1))
		}
	}
	if q.Operation == "COUNT" && (q.Expand != nil || q.Descending) {
		return nil, "COUNT cannot be combined with expand or descending"
	}
	hops := len(columns) - 1
	if len(q.Select) > 12 {
		return nil, "select allows at most 12 columns"
	}
	for _, col := range q.Select {
		if !queryToken.MatchString(col.Name) || !isQueryKey(col.Property) || col.At < 0 || col.At > hops || slices.Contains(columns, col.Name) {
			return nil, "invalid select column"
		}
		columns = append(columns, col.Name)
	}
	return check, ""
}

func (t *assetTool) executeCollection(ctx context.Context, args json.RawMessage) (*ToolResult, error) {
	soft := func(message string) (*ToolResult, error) { return &ToolResult{Output: message}, nil }
	var in struct {
		ID           string `json:"asset_id"`
		ContinueFrom string `json:"continue_from"`
		PlanStepKey  string `json:"plan_step_key"`
		collectionQuery
	}
	if strictDecode(args, &in) != nil || in.ID == "" || len(in.ID) > 128 || len(in.PlanStepKey) > 64 {
		return soft("invalid collection query arguments")
	}
	page := &collectionPage{asset: in.ID, query: in.collectionQuery}
	if in.ContinueFrom != "" {
		if given, _ := json.Marshal(in.collectionQuery); string(given) != "{}" {
			return soft("continue_from reuses the original query; omit other query fields")
		}
		t.run.mu.Lock()
		prior := t.run.pages[in.ContinueFrom]
		t.run.mu.Unlock()
		if prior == nil || prior.asset != in.ID {
			return soft("no further page is available for that execution in this turn; start a new query")
		}
		copied := *prior
		copied.query.Cursor = prior.cursor
		page = &copied
	} else {
		check, problem := page.query.normalize()
		if problem != "" {
			return soft(problem)
		}
		page.negative = check.negative
	}
	stepID, err := t.run.beginPlanStep(ctx, in.PlanStepKey, "RELATIONAL_SEMANTIC_QUERY", in.ID)
	if err != nil {
		return soft("plan step correlation is unavailable for relational execution; omit plan_step_key or create a plan first")
	}
	if !t.allowed(in.ID, "execution.invoke") || !t.allowed(in.ID, "asset.context.read") {
		return t.denyExecution(ctx, in.PlanStepKey, "asset is not selected or not authorized for relational execution")
	}
	stop := func(status, message string) (*ToolResult, error) {
		t.run.releasePlanStep(ctx, in.PlanStepKey)
		return t.run.refuse(outcomeExecution, status, message)
	}
	target, err := t.executionTarget(ctx, in.ID)
	if err != nil {
		t.run.releasePlanStep(ctx, in.PlanStepKey)
		return t.run.refuseA4(outcomeExecution, err, "relational execution context is unavailable; no query was dispatched")
	}
	var config map[string]any
	if target.Ready != "READY" || decodeValue(target.Execution.ConfigRef, &config) != nil || len(config) == 0 {
		return stop(app.OutcomeNotReady, "relational execution context is not ready; no query was dispatched")
	}
	bound, _ := json.Marshal([]any{target.Version, config})
	if page.config != nil && !bytes.Equal(page.config, bound) {
		return stop(app.OutcomeConflict, "the query configuration changed; start again from the first page")
	}
	page.config = bound
	callID := executionToolCallID(ctx)
	body := t.executionBody("RELATIONAL_SEMANTIC_QUERY", in.ID, callID,
		map[string]any{"query_ir": map[string]any{"config": config, "call_id": callID, "query": page.query}},
		map[string]int{"limit": collectionPageLimit, "timeout_ms": relationalExecutionTimeoutMS})
	out, stopped, err := t.dispatchDirect(ctx, in.ID, in.PlanStepKey, stepID, callID, body)
	if out == nil {
		if stopped != nil && strings.Contains(stopped.Output, `"VERSION_INCOMPATIBLE"`) {
			stopped.Output += "\nThe query was not executed. Either complete coverage evidence is missing, or the version or page basis changed. Do not infer absence; start again from the first page if retrying."
		}
		return stopped, err
	}
	if out.Status == "FAILED" {
		return t.finishDirect(ctx, in.ID, in.PlanStepKey, out, json.RawMessage("null"),
			fmt.Sprintf(`{"execution_id":%q,"status":"FAILED","result":null}`, out.ID))
	}
	result, ok := parseCollection(out.Result)
	grain := "SUBJECT"
	if page.query.Expand != nil {
		grain = "PATH"
	}
	if !ok || result.C2.Page.Grain != grain || page.negative && result.C2.Page.Coverage != "COMPLETE" ||
		result.C2.HasMore != (out.Status == "PARTIAL") {
		return nil, t.failDirect(ctx, in.PlanStepKey, "collection result lacks consistent page evidence")
	}
	if result.C2.HasMore {
		page.cursor = result.C2.Page.NextCursor
		t.run.mu.Lock()
		if t.run.pages == nil {
			t.run.pages = map[string]*collectionPage{}
		}
		t.run.pages[out.ID] = page
		t.run.mu.Unlock()
	}
	projected := result.project()
	output, _ := json.Marshal(map[string]any{"execution_id": out.ID, "status": out.Status, "result": projected})
	return t.finishDirect(ctx, in.ID, in.PlanStepKey, out, projected, string(output))
}

type collectionResult struct {
	Rows     []json.RawMessage `json:"rows"`
	RowCount int               `json:"row_count"`
	Columns  json.RawMessage   `json:"columns"`
	C2       struct {
		HasMore bool `json:"has_more"`
		Page    *struct {
			Version    int    `json:"query_version"`
			Grain      string `json:"grain"`
			Total      int    `json:"total"`
			Coverage   string `json:"coverage"`
			NextCursor string `json:"next_cursor"`
		} `json:"page"`
	} `json:"c2"`
}

func parseCollection(raw json.RawMessage) (collectionResult, bool) {
	var r collectionResult
	if json.Unmarshal(raw, &r) != nil || r.C2.Page == nil {
		return r, false
	}
	p := r.C2.Page
	ok := p.Version == 2 && (p.Grain == "SUBJECT" || p.Grain == "PATH") &&
		(p.Coverage == "COMPLETE" || p.Coverage == "AUTHORIZED_ONLY") &&
		p.Total >= 0 && r.RowCount == len(r.Rows) &&
		(r.C2.HasMore && queryCursor.MatchString(p.NextCursor) || !r.C2.HasMore && p.NextCursor == "")
	return r, ok
}

// project drops configuration, read receipts, digests and the cursor.
func (r collectionResult) project() json.RawMessage {
	rows := r.Rows
	if rows == nil {
		rows = []json.RawMessage{}
	}
	out := map[string]any{
		"rows": rows, "row_count": r.RowCount,
		"c2": map[string]any{"has_more": r.C2.HasMore, "page": map[string]any{
			"query_version": 2, "grain": r.C2.Page.Grain, "total": r.C2.Page.Total, "coverage": r.C2.Page.Coverage,
		}},
	}
	if len(r.Columns) > 0 {
		out["columns"] = r.Columns
	}
	encoded, _ := json.Marshal(out)
	return encoded
}

func isCollectionResult(raw json.RawMessage) bool {
	var r collectionResult
	_ = json.Unmarshal(raw, &r)
	return r.C2.Page != nil
}

// ProjectCollectionResult applies the same projection to recovered results.
func ProjectCollectionResult(raw json.RawMessage) json.RawMessage {
	if !isCollectionResult(raw) {
		return raw
	}
	r, ok := parseCollection(raw)
	if !ok {
		return json.RawMessage("null")
	}
	return r.project()
}

func ProjectCollectionResponse(raw json.RawMessage) json.RawMessage {
	var out directOutput
	if json.Unmarshal(raw, &out) != nil || !isCollectionResult(out.Result) {
		return raw
	}
	encoded, _ := json.Marshal(map[string]any{"execution_id": out.ID, "status": out.Status, "result": ProjectCollectionResult(out.Result)})
	return encoded
}
