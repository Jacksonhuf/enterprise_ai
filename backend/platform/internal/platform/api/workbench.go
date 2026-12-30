package api

import (
	"bytes"
	"context"
	"encoding/json"
	"io"
	"net/http"
	"strings"
	"time"
	"unicode"

	app "github.com/Tencent/WeKnora/internal/platform/applications"
	"github.com/Tencent/WeKnora/internal/platform/governance"
)

// Workbench profile 0.14.1 (contracts/api/fg-workbench-v0.14.1.openapi.json).
// The gateway checks the route action, then hands the trusted ABC host a signed
// delegation. The host asks G again for every object and action.
const (
	workbenchPrefix       = "/api/v1/cognitive/workbench/v1"
	workbenchProfile      = "0.14.1"
	workbenchBodyLimit    = 3 * 1024 * 1024
	workbenchResultLimit  = 4 * 1024 * 1024
	workbenchRequestIDMax = 160
	workbenchKeyMax       = 128
)

type workbenchOperation struct {
	ID, Path, ABCPath, Action string
	Write, Keyless            bool
	Delegated, Professional   bool
	Mapping                   bool
}

var workbenchOperations = []workbenchOperation{
	{ID: "wbSearch", Path: "/catalog/search", ABCPath: "/api/workbench/v1/catalog/search", Action: "draft.read"},
	{ID: "wbSelector", Path: "/versions/read", ABCPath: "/api/workbench/v1/versions/read", Action: "@read"},
	{ID: "wbPick", Path: "/references/search", ABCPath: "/api/workbench/v1/references/search", Action: "draft.read"},
	{ID: "wbCreate", Path: "/drafts/create", ABCPath: "/api/workbench/v1/drafts/create", Action: "@create", Write: true},
	{ID: "wbSave", Path: "/drafts/save", ABCPath: "/api/workbench/v1/drafts/save", Action: "draft.save", Write: true},
	{ID: "wbPublish", Path: "/drafts/publish", ABCPath: "/api/workbench/v1/drafts/publish", Action: "draft.publish", Write: true},
}

var workbenchMessages = map[string]string{
	"INVALID_REQUEST":         "请求格式不正确",
	"AUTHENTICATION_REQUIRED": "请重新登录",
	"ACTION_DENIED":           "无权执行该操作",
	"PAYLOAD_TOO_LARGE":       "请求正文过大",
	"COMMIT_UNKNOWN":          "暂时无法确认结果，请保留原操作标识和内容后重试",
	"UNAVAILABLE":             "工作台暂不可用",
}

var workbenchStatuses = map[int]bool{200: true, 400: true, 401: true, 403: true, 404: true, 409: true, 413: true, 422: true, 503: true}

func (s *Server) registerWorkbench(m *http.ServeMux) {
	m.HandleFunc("GET "+workbenchPrefix+"/access", s.authenticated(s.workbenchAccess))
	for _, op := range workbenchOperations {
		m.HandleFunc("POST "+workbenchPrefix+op.Path, s.workbench(op))
	}
}

func (s *Server) workbench(op workbenchOperation) http.HandlerFunc {
	return func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Cache-Control", "no-store")
		rid, ok := workbenchHeader(r, "X-Request-ID", workbenchRequestIDMax)
		if rid == "" {
			rid = requestID(r)
		}
		w.Header().Set("X-Request-ID", rid)
		if !ok {
			writeWorkbenchError(w, rid, 400, "INVALID_REQUEST")
			return
		}
		p, err := s.browserPrincipal(r)
		if err != nil {
			status, _, _ := publicError(err)
			if status >= 500 {
				writeWorkbenchError(w, rid, 503, "UNAVAILABLE")
			} else {
				writeWorkbenchError(w, rid, 401, "AUTHENTICATION_REQUIRED")
			}
			return
		}
		// Workbench writes stay bound to an explicit Bearer so ambient cookies cannot drive them.
		credentials := r.Header.Values("Authorization")
		if len(credentials) != 1 || !strings.HasPrefix(credentials[0], "Bearer ") || strings.TrimSpace(credentials[0][len("Bearer "):]) == "" {
			writeWorkbenchError(w, rid, 401, "AUTHENTICATION_REQUIRED")
			return
		}
		if err = s.Store.CheckLight(r.Context()); err != nil {
			writeWorkbenchError(w, rid, 503, "UNAVAILABLE")
			return
		}
		status, code := s.forwardWorkbench(w, r, &p, op, rid)
		s.auditWorkbench(r.Context(), p, op, rid, status, code)
	}
}

func (s *Server) forwardWorkbench(w http.ResponseWriter, r *http.Request, p *governance.Principal, op workbenchOperation, rid string) (int, string) {
	reject := func(status int, code string) (int, string) {
		writeWorkbenchError(w, rid, status, code)
		return status, code
	}
	key := ""
	if op.Write && !op.Keyless {
		var ok bool
		if key, ok = workbenchHeader(r, "Idempotency-Key", workbenchKeyMax); !ok || key == "" {
			return reject(400, "INVALID_REQUEST")
		}
	}
	body, err := io.ReadAll(io.LimitReader(r.Body, workbenchBodyLimit+1))
	if err != nil {
		return reject(400, "INVALID_REQUEST")
	}
	if len(body) > workbenchBodyLimit {
		return reject(413, "PAYLOAD_TOO_LARGE")
	}
	if !json.Valid(body) || (op.Professional && r.URL.RawQuery != "") {
		return reject(400, "INVALID_REQUEST")
	}
	if op.Delegated {
		if p.ApplicationID = s.workbenchApplication(); p.ApplicationID == "" {
			return reject(503, "UNAVAILABLE")
		}
	}
	delegation := governance.WorkbenchDelegation{Principal: *p, Operation: op.ID, RequestID: rid}
	required := workbenchRequired(op, body)
	if op.Action == "@execute" {
		if len(s.SigningKey) == 0 {
			return reject(503, "UNAVAILABLE")
		}
		forward, intent, consent, actions, ok := s.confirmWorkbenchIntent(*p, body)
		if !ok {
			return reject(400, "INVALID_REQUEST")
		}
		body, delegation.Intent, delegation.Consent = forward, intent, consent
		required = [][]string{actions}
	}
	subjects, allowed := s.workbenchSubjects(r.Context(), *p), false
	for _, actions := range required {
		allowed = allowed || holdsAll(subjects, actions...)
	}
	if !allowed {
		return reject(403, "ACTION_DENIED")
	}
	credential := governance.SignWorkbench(delegation, s.SigningKey)
	if credential == "" {
		return reject(503, "UNAVAILABLE")
	}
	unconfirmed := "UNAVAILABLE"
	if op.Write {
		unconfirmed = "COMMIT_UNKNOWN"
	}
	base := strings.TrimRight(s.abcBaseURL(), "/")
	if base == "" {
		return reject(503, "UNAVAILABLE")
	}
	request, err := http.NewRequestWithContext(r.Context(), http.MethodPost, base+op.ABCPath, bytes.NewReader(body))
	if err != nil {
		return reject(503, "UNAVAILABLE")
	}
	request.Header.Set("Authorization", "Bearer "+credential)
	request.Header.Set("Content-Type", "application/json")
	request.Header.Set("X-Request-ID", rid)
	request.Header.Set("X-Workbench-Profile", workbenchProfile)
	if key != "" {
		request.Header.Set("Idempotency-Key", key)
	}
	timeout := 20 * time.Second
	if op.Action == "@execute" {
		timeout = 2 * time.Minute
	}
	client := &http.Client{
		Timeout: timeout,
		CheckRedirect: func(*http.Request, []*http.Request) error {
			return http.ErrUseLastResponse
		},
	}
	response, err := client.Do(request)
	if err != nil {
		return reject(503, unconfirmed)
	}
	defer response.Body.Close()
	payload, err := io.ReadAll(io.LimitReader(response.Body, workbenchResultLimit+1))
	if err != nil || len(payload) > workbenchResultLimit || !(workbenchStatuses[response.StatusCode] || (op.Mapping && (response.StatusCode == 429 || response.StatusCode == 504))) {
		return reject(503, unconfirmed)
	}
	var envelope struct {
		Error *struct {
			Code string `json:"code"`
		} `json:"error"`
	}
	if response.StatusCode == 404 && workbenchUnmounted(payload) {
		// The host never mounted this route, so nothing was executed.
		return reject(503, "UNAVAILABLE")
	}
	if json.Unmarshal(payload, &envelope) != nil || (response.StatusCode != 200) != (envelope.Error != nil && envelope.Error.Code != "") {
		return reject(503, unconfirmed)
	}
	code := ""
	if envelope.Error != nil {
		code = envelope.Error.Code
	}
	if response.StatusCode == 200 {
		payload = formalWorkbenchActions(op, subjects, payload)
	}
	w.Header().Set("Content-Type", "application/json; charset=utf-8")
	w.WriteHeader(response.StatusCode)
	_, _ = w.Write(payload)
	return response.StatusCode, code
}

func workbenchUnmounted(payload []byte) bool {
	var body map[string]any
	return json.Unmarshal(payload, &body) == nil && len(body) == 1 && body["detail"] == "Not Found"
}

// workbenchHeader returns ok=false when the header is repeated, blank, too long or not printable.
func workbenchHeader(r *http.Request, name string, limit int) (string, bool) {
	values := r.Header.Values(name)
	if len(values) == 0 {
		return "", true
	}
	value := values[0]
	if len(values) != 1 || strings.TrimSpace(value) == "" || len(value) > limit {
		return "", false
	}
	for _, c := range value {
		if !unicode.IsPrint(c) {
			return "", false
		}
	}
	return value, true
}

func writeWorkbenchError(w http.ResponseWriter, rid string, status int, code string) {
	w.Header().Set("Content-Type", "application/json; charset=utf-8")
	w.WriteHeader(status)
	Write(w, map[string]any{"request_id": rid, "error": map[string]any{"code": code, "message": workbenchMessages[code]}})
}

// auditWorkbench records who called which operation and the outcome; request bodies,
// draft content and credentials are never written to G audit.
func (s *Server) auditWorkbench(ctx context.Context, p governance.Principal, op workbenchOperation, rid string, status int, code string) {
	outcome := "success"
	switch {
	case code == "COMMIT_UNKNOWN":
		outcome = "unknown"
	case status >= 500:
		outcome = "failed"
	case status >= 400:
		outcome = "denied"
	}
	if ctx.Err() != nil {
		outcome = "canceled"
	}
	events := app.State{}
	appendAudit(&events, p, "workbench."+op.ID, "", outcome, "", rid)
	var exception map[string]any
	if status >= 500 && ctx.Err() == nil {
		exception = map[string]any{"id": app.ID("exception"), "tenant_id": p.TenantID, "name": "工作台请求未完成", "module": "认知资产工作台", "request_id": rid, "code": code, "route": "POST " + workbenchPrefix + op.Path, "http_status": status, "status": "OPEN", "revision": app.ID("exception_revision"), "occurred_at": app.Now(), "updated_at": app.Now()}
	}
	if handled, _ := s.Store.AppendMySQLObservabilityContext(context.WithoutCancel(ctx), events.Audit, exception); handled {
		return
	}
	_ = s.Store.UpdateOperational(func(st *app.State) error {
		st.Audit = append(st.Audit, events.Audit...)
		if exception != nil {
			st.Exceptions = append(st.Exceptions, exception)
		}
		return nil
	})
}
