package api

import (
	"context"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	agentruntime "github.com/Tencent/WeKnora/internal/platform/adapters/runtime"
	app "github.com/Tencent/WeKnora/internal/platform/applications"
	"github.com/Tencent/WeKnora/internal/platform/authkit"
	"github.com/Tencent/WeKnora/internal/platform/connectors/cognitive"
	"github.com/Tencent/WeKnora/internal/platform/governance"
	"io"
	"net/http"
	"sort"
	"strconv"
	"strings"
	"sync"
	"time"
)

type principalKey struct{}
type Error struct {
	Status        int
	Code, Message string
}

func (e *Error) Error() string                { return e.Message }
func fail(status int, code, msg string) error { return &Error{status, code, msg} }
func Write(w http.ResponseWriter, v any) {
	w.Header().Set("Content-Type", "application/json; charset=utf-8")
	_ = json.NewEncoder(w).Encode(v)
}
func ErrorResponse(w http.ResponseWriter, err error) {
	id := w.Header().Get("X-Request-ID")
	if id == "" {
		id = app.ID("request")
		w.Header().Set("X-Request-ID", id)
	}
	status, code, message := publicError(err)
	w.Header().Set("Content-Type", "application/json; charset=utf-8")
	w.WriteHeader(status)
	Write(w, map[string]any{"request_id": id, "error": map[string]any{"code": code, "message": message, "retryable": false}})
}
func Decode(r *http.Request, v any) error {
	d := json.NewDecoder(io.LimitReader(r.Body, 1<<20))
	d.DisallowUnknownFields()
	if err := d.Decode(v); err != nil {
		return fail(400, "INVALID_REQUEST", "请求参数格式不正确")
	}
	var extra any
	if d.Decode(&extra) != io.EOF {
		return fail(400, "INVALID_REQUEST", "请求只能包含一个JSON对象")
	}
	return nil
}
func Principal(r *http.Request) governance.Principal {
	return r.Context().Value(principalKey{}).(governance.Principal)
}

type Handler func(http.ResponseWriter, *http.Request) error
type Server struct {
	hostMCP *hostMCP
	// AllowDemoIdentities must only be enabled by explicit development hosts or fixtures.
	// The zero value rejects browser credentials without a host identity resolver.
	AllowDemoIdentities bool
	// ResolveBrowserIdentity is provided by the host and verifies the current user and tenant membership.
	// If configured, it is authoritative even when it rejects a request.
	ResolveBrowserIdentity func(*http.Request) (governance.Principal, error)
	// AuthKit is an optional standalone OIDC/JWT provider with no dependency on
	// the hosting application's user or tenant services.
	AuthKit      *authkit.Kit
	Models       *agentruntime.Registry
	Store        *app.Store
	Client       *cognitive.Client
	ServiceToken string
	SigningKey   []byte
	// PreviousSigningKeys holds retired delegation signing keys accepted during key rotation.
	PreviousSigningKeys [][]byte
	// RevocationChecker optionally verifies that delegations have not been revoked before introspect/authorization.
	RevocationChecker governance.RevocationChecker
	HostAuth interface {
		Logout(context.Context, string) error
	}
	// IdentityDirectory optionally supplies tenant-scoped users, groups, and roles from a shared identity source.
	IdentityDirectory governance.IdentityDirectory
	// AuthProviderName and AuthLoginURL describe the shared SSO login entry for GET /api/v1/cognitive/auth-mode.
	AuthProviderName string
	AuthLoginURL     string
	// Now optionally overrides the wall clock for token revocation cutoffs in tests.
	Now func() time.Time
	// PlatformURL is the F/G base URL for outbox mirror HTTP delivery (e.g. same host in multi-instance setups).
	PlatformURL string
	// PeerDeliveryURL is an optional outbox reconcile probe target (defaults to PlatformURL).
	PeerDeliveryURL string
	// CatalogMode: bridge (D/E discover) or abc (BE-09 A4 HTTP).
	CatalogMode string
	ABCBaseURL  string
	// CatalogSource: FG_VALIDATION | DE_BRIDGE | ABC_A4 for runtime-status.
	CatalogSource    string
	mu               sync.Mutex
	running          map[string]context.CancelFunc
	reconcileState   reconcileState
	workerState      outboxWorkerState
	workerInstanceID string
}

func (s *Server) event(p governance.Principal, action, resource, outcome, execution string) {
	event := app.Event{TenantID: p.TenantID, ID: app.ID("event"), OccurredAt: app.Now(), ActorID: p.UserID, ClientID: p.ApplicationID, Action: action, ResourceID: resource, Outcome: outcome, RequestID: app.ID("request"), ExecutionID: execution}
	if handled, _ := s.Store.AppendMySQLAuditContext(context.Background(), []app.Event{event}); handled {
		return
	}
	_ = s.Store.UpdateOperational(func(st *app.State) error {
		st.Audit = append(st.Audit, event)
		return nil
	})
}
func (s *Server) verifyDelegation(ctx context.Context, token string) (governance.Principal, error) {
	keys := make([][]byte, 0, 1+len(s.PreviousSigningKeys))
	keys = append(keys, s.SigningKey)
	keys = append(keys, s.PreviousSigningKeys...)
	p, err := governance.VerifyWithKeys(token, keys...)
	if err != nil {
		return governance.Principal{}, err
	}
	if s.RevocationChecker != nil {
		var issuedAt time.Time
		if p.IssuedAt > 0 {
			issuedAt = time.Unix(p.IssuedAt, 0).UTC()
		}
		revoked, revErr := s.RevocationChecker.IsRevoked(ctx, governance.RevocationCheckInput{
			TenantID: p.TenantID,
			UserID:   p.UserID,
			IssuedAt: issuedAt,
		})
		if revErr != nil || revoked {
			return governance.Principal{}, errors.New("delegation revoked")
		}
	}
	return p, nil
}

func (s *Server) browserPrincipal(r *http.Request) (governance.Principal, error) {
	if s.ResolveBrowserIdentity != nil {
		p, err := s.ResolveBrowserIdentity(r)
		if err != nil || strings.TrimSpace(p.UserID) == "" || strings.TrimSpace(p.TenantID) == "" ||
			(p.Role != "user" && p.Role != "engineer" && p.Role != "admin") {
			return governance.Principal{}, fail(401, "AUTHENTICATION_REQUIRED", "请先登录")
		}
		groups := append([]string(nil), p.Groups...)
		name := p.Name
		scope := p.Scope
		if s.IdentityDirectory != nil {
			dirUser, ok, dirErr := s.IdentityDirectory.GetUser(r.Context(), p.TenantID, p.UserID)
			if dirErr != nil {
				return governance.Principal{}, fail(503, "CAPABILITY_UNAVAILABLE", "身份目录服务暂不可用")
			}
			if !ok || dirUser.Status != governance.DirectoryStatusActive {
				return governance.Principal{}, fail(401, "AUTHENTICATION_REQUIRED", "当前身份已停用或不存在")
			}
			groups = append([]string(nil), dirUser.Groups...)
			if strings.TrimSpace(name) == "" {
				name = dirUser.Name
			}
			if strings.TrimSpace(scope) == "" {
				scope = dirUser.Scope
			}
		}
		return governance.Principal{
			UserID: p.UserID, TenantID: p.TenantID, Name: name, Role: p.Role,
			Scope: scope, Groups: groups, Audience: "cognitive-business",
			IssuedAt: p.IssuedAt, Expires: p.Expires, TokenID: p.TokenID,
		}, nil
	}

	values := r.Header.Values("Authorization")
	if !s.AllowDemoIdentities || len(values) != 1 || !strings.HasPrefix(values[0], "Bearer ") {
		return governance.Principal{}, fail(401, "AUTHENTICATION_REQUIRED", "请先登录")
	}
	p, err := governance.DemoIdentity(strings.TrimPrefix(values[0], "Bearer "))
	if err != nil {
		return governance.Principal{}, fail(401, "AUTHENTICATION_REQUIRED", "请先选择验证账户登录")
	}
	return p, nil
}

func (s *Server) authenticated(h Handler) http.HandlerFunc {
	return func(w http.ResponseWriter, r *http.Request) {
		p, err := s.browserPrincipal(r)
		if err != nil {
			ErrorResponse(w, err)
			return
		}
		if err = s.Store.CheckLight(r.Context()); err != nil {
			ErrorResponse(w, fail(503, "CAPABILITY_UNAVAILABLE", "持久化服务不可用"))
			return
		}
		r = r.WithContext(context.WithValue(r.Context(), principalKey{}, p))
		if err = h(w, r); err != nil {
			s.recordFailure(r, p, err)
			ErrorResponse(w, err)
		}
	}
}

func (s *Server) requireBuild(p governance.Principal) error {
	if !p.CanBuild() {
		return fail(403, "AUTHORIZATION_DENIED", "当前账户没有应用构建权限")
	}
	return nil
}
func (s *Server) requireAdmin(p governance.Principal) error {
	if p.Role != "admin" {
		return fail(403, "AUTHORIZATION_DENIED", "当前账户没有治理管理权限")
	}
	return nil
}
func (s *Server) effectiveGroups(ctx context.Context, p governance.Principal) ([]string, bool) {
	if s.IdentityDirectory != nil {
		if ctx == nil {
			ctx = context.Background()
		}
		user, ok, err := s.IdentityDirectory.GetUser(ctx, p.TenantID, p.UserID)
		if err != nil || !ok || user.Status != governance.DirectoryStatusActive {
			return nil, false
		}
		return user.Groups, true
	}
	return p.Groups, true
}

func (s *Server) canUse(st app.State, p governance.Principal, a app.App) bool {
	return s.canUseContext(context.Background(), st, p, a)
}

func (s *Server) canUseContext(ctx context.Context, st app.State, p governance.Principal, a app.App) bool {
	if a.TenantID != p.TenantID || a.CurrentReleaseID == nil {
		return false
	}
	groups, active := s.effectiveGroups(ctx, p)
	if !active {
		return false
	}
	for _, g := range st.Grants {
		if !g.Active || g.TenantID != p.TenantID || g.ResourceID != a.ID || g.Action != "application.use" || g.Scope != p.Scope {
			continue
		}
		if g.SubjectType == "USER" && g.SubjectID == p.UserID {
			return true
		}
		if g.SubjectType == "GROUP" && governance.HasGroup(groups, g.SubjectID) {
			return true
		}
	}
	return false
}
func (s *Server) CanResource(p governance.Principal, kind, id, action string) bool {
	return s.canResource(s.Store.ReadOperational(), p, kind, id, action)
}

func isA4AssetID(id string) bool {
	if len(id) != 32 {
		return false
	}
	for _, char := range id {
		if (char < '0' || char > '9') && (char < 'a' || char > 'f') {
			return false
		}
	}
	return true
}

func (s *Server) canResource(st app.State, p governance.Principal, kind, id, action string) bool {
	if kind == "APPLICATION" {
		a, ok := st.Apps[id]
		if !ok || a.TenantID != p.TenantID {
			return false
		}
		switch action {
		case applicationActionUse:
			return s.canUse(st, p, a)
		case applicationActionEdit, applicationActionPublish:
			return s.canApplicationAction(context.Background(), st, p, a, action)
		default:
			return false
		}
	}
	if p.Purpose == "application_configuration" && p.ApplicationID != "" {
		a, ok := st.Apps[p.ApplicationID]
		if !ok {
			return false
		}
		return s.canApplicationConfigurationResource(st, p, a, kind, id, action)
	}
	if p.TenantID == "" || p.Scope == "" {
		return false
	}
	if p.ApplicationID == "" {
		if !p.CanBuild() {
			return false
		}
		// These two F/G validation assets are global synthetic fixtures, not
		// tenant-owned records. Any authenticated builder may discover them;
		// application execution and all tenant-owned resources still require
		// explicit tenant-scoped grants below.
		switch kind {
		case "ASSET":
			allowedAction := action == "asset.discover" || action == "asset.context.read" || action == "reference.validate"
			// A4 owns the stable asset identity and tenant/scope decision. G1
			// permits the builder action; the A4 response still has to authorize
			// the exact asset and return it for the caller's tenant.
			return allowedAction && (id == "inventory-policy" || id == "chip-gap-metric" || isA4AssetID(id))
		case "SERVICE":
			return id == "replenishment-gap" && (action == "service.discover" || action == "reference.validate")
		}
		return false
	}
	a, ok := st.Apps[p.ApplicationID]
	if !ok || !s.canUse(st, p, a) {
		return false
	}
	if kind == "EXECUTION" {
		reqExecutionID := id
		if action != "evidence.read" {
			return false
		}
		kind = "SERVICE"
		id = "replenishment-gap"
		action = "service.invoke"
		for _, session := range st.Sessions {
			if session.AppID != p.ApplicationID || session.OwnerID != p.UserID || session.TenantID != p.TenantID {
				continue
			}
			for _, m := range session.Messages {
				if m.ExecutionID == reqExecutionID && m.ReleaseID == p.ReleaseID && m.TurnID == p.TurnID {
					var meta struct {
						Asset string `json:"target_asset_id"`
					}
					if json.Unmarshal(m.Result, &meta) == nil && meta.Asset != "" {
						kind = "ASSET"
						id = meta.Asset
						action = "execution.invoke"
						if !s.canResource(st, p, "ASSET", meta.Asset, "asset.context.read") {
							return false
						}
					}
				}
			}
		}
	}
	for _, g := range st.Grants {
		if g.Active && g.TenantID == p.TenantID && g.SubjectType == "APPLICATION" && g.SubjectID == p.ApplicationID && g.ResourceType == kind && g.ResourceID == id && (g.Action == action || (kind == "ASSET" && action == "asset.discover" && (g.Action == "asset.context.read" || g.Action == "execution.invoke"))) && g.Scope == p.Scope {
			return true
		}
	}
	return false
}
func (s *Server) getApp(p governance.Principal, id string, build bool) (app.App, error) {
	return s.getAppFromState(s.Store.ReadOperational(), p, id, build)
}

func (s *Server) getAppFromState(st app.State, p governance.Principal, id string, build bool) (app.App, error) {
	a, ok := st.Apps[id]
	if !ok || a.TenantID != p.TenantID {
		return a, fail(404, "ASSET_UNAVAILABLE", "应用不存在或不可访问")
	}
	if build {
		if !s.canManageApplication(st, p, a) {
			return a, fail(403, "AUTHORIZATION_DENIED", "当前账户没有应用管理权限")
		}
	} else if !s.canUse(st, p, a) {
		return a, fail(403, "AUTHORIZATION_DENIED", "当前账户没有应用使用权")
	}
	return a, nil
}
func (s *Server) Handler() http.Handler {
	s.running = map[string]context.CancelFunc{}
	m := http.NewServeMux()
	add := func(p string, h Handler) { m.HandleFunc(p, s.authenticated(h)) }
	m.HandleFunc("GET /ready", func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		if s.Store.CheckLight(r.Context()) != nil {
			w.WriteHeader(503)
			Write(w, map[string]any{"status": "DOWN", "persistence": "DOWN", "mode": "validation"})
			return
		}
		pending, err := s.Store.CountPendingOutboxContext(r.Context())
		if err != nil {
			w.WriteHeader(503)
			Write(w, map[string]any{"status": "DOWN", "persistence": "DOWN", "mode": "validation"})
			return
		}
		status := "UP"
		max, alert := s.outboxPendingLimit()
		if alert && pending > max {
			status = "DEGRADED"
		}
		reconcile := s.reconcileState.get()
		if s.reconcileFailReadyEnabled() && !reconcile.stale(time.Now(), 5*time.Minute) && reconcile.alert() {
			status = "DEGRADED"
		}
		payload := map[string]any{"status": status, "persistence": "UP", "mode": "validation", "outbox_pending": pending}
		if alert {
			payload["outbox_pending_max"] = max
		}
		if !reconcile.At.IsZero() {
			payload["delivery_reconcile"] = map[string]any{
				"matched": reconcile.Matched, "missing": reconcile.Missing,
				"unreachable": reconcile.Unreachable, "alert": reconcile.alert(),
				"sampled_at": reconcile.SampledAt,
			}
		}
		Write(w, payload)
	})
	m.HandleFunc("GET /health", func(w http.ResponseWriter, r *http.Request) {
		Write(w, map[string]any{"status": "UP", "mode": "validation", "model_execution": s.configuredModels()})
	})
	m.HandleFunc("GET /api/v1/cognitive/auth-mode", s.authMode)
	if s.AuthKit != nil {
		m.Handle("/api/v1/authkit/", s.AuthKit.Handler())
	}
	add("POST /api/v1/cognitive/logout", s.logout)
	add("GET /api/v1/cognitive/models", s.models)
	add("GET /api/v1/cognitive/apps/{app_id}/mcp-tools", s.publishedMCPTools)
	add("POST /api/v1/cognitive/apps/{app_id}/mcp-tools/call", s.callPublishedMCPTool)
	add("POST /api/v1/cognitive/models/{id}/test", s.testModel)
	add("GET /api/v1/cognitive/runtime-status", s.runtimeStatus)
	add("GET /api/v1/cognitive/me", s.me)
	add("GET /api/v1/cognitive/apps", s.listApps)
	add("POST /api/v1/cognitive/apps", s.createApp)
	add("GET /api/v1/cognitive/apps/{app_id}", s.detail)
	add("PUT /api/v1/cognitive/apps/{app_id}", s.saveDraft)
	add("POST /api/v1/cognitive/apps/{app_id}/release-checks", s.checkRelease)
	add("POST /api/v1/cognitive/apps/{app_id}/releases", s.release)
	add("GET /api/v1/cognitive/apps/{app_id}/releases", s.releases)
	add("POST /api/v1/cognitive/apps/{app_id}/sessions", s.createSession)
	add("GET /api/v1/cognitive/selectors/assets", s.assets)
	add("POST /api/v1/cognitive/authoring/assets", s.registerABCAsset)
	add("POST /api/v1/cognitive/authoring/model-imports", s.importABCModel)
	add("POST /api/v1/cognitive/authoring/version-browser", s.browseABCVersion)
	add("POST /api/v1/cognitive/authoring/model-versions", s.listABCModelVersions)
	add("POST /api/v1/cognitive/authoring/version-references", s.browseABCReferences)
	add("POST /api/v1/cognitive/authoring/version-graph", s.browseABCGraph)
	add("POST /api/v1/cognitive/authoring/model-discovery", s.discoverABCModels)
	add("POST /api/v1/cognitive/authoring/version-comparison", s.compareABCVersions)
	add("GET /api/v1/cognitive/selectors/assets/{asset_id}/context", s.assetSelectorContext)
	add("GET /api/v1/cognitive/selectors/services", s.services)
	add("GET /api/v1/cognitive/evidence/{execution_id}", s.evidence)
	add("GET /api/v1/cognitive/evidence/{execution_id}/graph", s.evidenceGraph)
	add("GET /api/v1/sessions", s.sessions)
	add("GET /api/v1/sessions/{id}", s.session)
	add("PUT /api/v1/sessions/{id}", s.renameSession)
	add("GET /api/v1/sessions/{session_id}/plans/{plan_id}", s.plan)
	add("GET /api/v1/sessions/{session_id}/plans/{plan_id}/evidence", s.planEvidence)
	add("GET /api/v1/messages/{session_id}/load", s.messages)
	add("POST /api/v1/agent-chat/{session_id}", s.chat)
	add("POST /api/v1/sessions/{session_id}/stop", s.stop)
	add("POST /api/v1/sessions/{session_id}/recover", s.recoverServiceTurn)
	add("POST /api/v1/sessions/{session_id}/tool-executions/lookup", s.lookupToolExecutions)
	add("GET /api/v1/sessions/continue-stream/{session_id}", s.continueStream)
	add("GET /api/v1/cognitive/governance/{section}", s.governanceList)
	add("POST /api/v1/cognitive/governance/exceptions/{id}/status", s.updateException)
	add("POST /api/v1/cognitive/governance/outbox/flush", s.flushOutbox)
	add("POST /api/v1/cognitive/governance/outbox/reconcile", s.reconcileOutbox)
	add("POST /api/v1/cognitive/governance/grants", s.createGrant)
	add("DELETE /api/v1/cognitive/governance/grants/{id}", s.revokeGrant)
	add("GET /api/v1/cognitive/settings/{section}", s.settings)
	add("PUT /api/v1/cognitive/settings/{section}", s.saveSettings)
	m.Handle("/internal/v1/", s.InternalHandler())
	return s.trace(m)
}
func page[T any](items []T, r *http.Request) (map[string]any, error) {
	limit := 20
	if q := r.URL.Query().Get("limit"); q != "" {
		v, e := strconv.Atoi(q)
		if e != nil || v < 1 || v > 100 {
			return nil, fail(400, "INVALID_REQUEST", "每页数量应为1到100")
		}
		limit = v
	}
	start := 0
	if q := r.URL.Query().Get("cursor"); q != "" {
		v, e := strconv.Atoi(q)
		if e != nil || v < 0 {
			return nil, fail(400, "INVALID_REQUEST", "分页游标无效")
		}
		start = v
	}
	if start > len(items) {
		start = len(items)
	}
	end := min(start+limit, len(items))
	var cursor any
	if end < len(items) {
		cursor = strconv.Itoa(end)
	}
	return map[string]any{"items": items[start:end], "next_cursor": cursor}, nil
}
func (s *Server) listApps(w http.ResponseWriter, r *http.Request) error {
	p := Principal(r)
	manage := r.URL.Query().Get("purpose") == "MANAGE"
	st := s.Store.ReadOperational()
	if manage && p.Role != "admin" {
		authorized := false
		for _, a := range st.Apps {
			if a.TenantID == p.TenantID && s.canManageApplication(st, p, a) {
				authorized = true
				break
			}
		}
		if !authorized {
			return fail(403, "AUTHORIZATION_DENIED", "当前账户没有应用管理权限")
		}
	}
	items := []app.App{}
	for _, a := range st.Apps {
		if a.TenantID != p.TenantID {
			continue
		}
		if manage {
			canManage := s.canManageApplication(st, p, a)
			if !canManage && p.Role != "admin" {
				continue
			}
			if !canManage {
				a.Draft = app.Config{Basic: a.Draft.Basic}
				a.Revision = ""
				a.Releases = nil
			}
		} else {
			if !s.canUse(st, p, a) {
				continue
			}
		}
		if !manage {
			rel, _ := app.Current(a)
			a.Draft = app.Config{Basic: rel.Config.Basic, ConversationDefaults: rel.Config.ConversationDefaults}
			a.Revision = ""
			a.Releases = nil
		}
		if q := strings.ToLower(r.URL.Query().Get("query")); q != "" && !strings.Contains(strings.ToLower(a.Draft.Basic.Name+a.Draft.Basic.Description), q) {
			continue
		}
		items = append(items, a)
	}
	sort.Slice(items, func(i, j int) bool { return items[i].ID < items[j].ID })
	out, e := page(items, r)
	if e != nil {
		return e
	}
	Write(w, out)
	return nil
}
func blankApplicationConfig(name, description string) app.Config {
	return app.Config{
		Basic:                app.Basic{Name: name, Description: description},
		ModelPrompt:          app.ModelPrompt{ModelID: "validation-only", Prompt: "仅使用已授权能力，明确来源与限制。"},
		CapabilityRefs:       app.CapabilityRefs{AssetRefs: []app.AssetRef{}, ServiceRefs: []app.ServiceRef{}, ToolNames: []string{}},
		ConversationDefaults: app.ConversationDefaults{SuggestedQuestions: []string{}},
	}
}

func applicationStoreError(err error, draftConflict, unavailable string) error {
	if err == nil {
		return nil
	}
	if errors.Is(err, app.ErrRelationalAppUnavailable) {
		return fail(404, "ASSET_UNAVAILABLE", unavailable)
	}
	if errors.Is(err, app.ErrRelationalDraftConflict) {
		return fail(409, "VERSION_INCOMPATIBLE", draftConflict)
	}
	if errors.Is(err, app.ErrRelationalReleaseConflict) {
		return fail(409, "VERSION_INCOMPATIBLE", "当前发布已变化，请刷新")
	}
	if errors.Is(err, app.ErrRelationalCheckInvalid) {
		return fail(409, "VERSION_INCOMPATIBLE", "检查已失效，请重新检查当前草稿")
	}
	return err
}

func (s *Server) createApp(w http.ResponseWriter, r *http.Request) error {
	p := Principal(r)
	if e := s.requireBuild(p); e != nil {
		return e
	}
	var req struct {
		Mode                     string  `json:"creation_mode"`
		Name                     string  `json:"name"`
		Description              string  `json:"description"`
		TemplateID               string  `json:"template_id"`
		ExpectedTemplateRevision *string `json:"expected_template_revision"`
	}
	if e := Decode(r, &req); e != nil {
		return e
	}
	if len([]rune(strings.TrimSpace(req.Name))) < 1 || len([]rune(req.Name)) > 80 {
		return fail(400, "INVALID_REQUEST", "请输入1到80字的应用名称")
	}
	if req.Mode != "BLANK" && req.Mode != "TEMPLATE" {
		return fail(400, "INVALID_REQUEST", "创建方式无效")
	}
	if req.ExpectedTemplateRevision != nil && (req.Mode != "TEMPLATE" || strings.TrimSpace(*req.ExpectedTemplateRevision) == "") {
		return fail(400, "INVALID_REQUEST", "模板版本仅用于从已有应用复制，且不能为空")
	}
	if req.Mode == "TEMPLATE" {
		source, e := s.getApp(p, req.TemplateID, true)
		if e != nil {
			return e
		}
		if e = s.requireApplicationAction(p, source, applicationActionEdit); e != nil {
			return e
		}
	}
	cfg := blankApplicationConfig(req.Name, req.Description)
	template := ""
	var expected *string
	if req.Mode == "TEMPLATE" {
		template = req.TemplateID
		expected = req.ExpectedTemplateRevision
	}
	if a, ok, e := s.Store.TryCreateApplicationV3(r.Context(), p.TenantID, p.UserID, cfg, template, expected); ok {
		if e = applicationStoreError(e, "模板草稿已更新，请刷新预览后核对", "应用不存在或不可访问"); e != nil {
			return e
		}
		Write(w, a)
		return nil
	}
	var a app.App
	if e := s.Store.UpdateOperationalContext(r.Context(), func(st *app.State) error {
		cfg := blankApplicationConfig(req.Name, req.Description)
		if req.Mode == "TEMPLATE" {
			source, ok := st.Apps[req.TemplateID]
			if !ok || source.TenantID != p.TenantID {
				return fail(404, "ASSET_UNAVAILABLE", "应用不存在或不可访问")
			}
			if req.ExpectedTemplateRevision != nil && source.Revision != *req.ExpectedTemplateRevision {
				return fail(409, "VERSION_INCOMPATIBLE", "模板草稿已更新，请刷新预览后核对")
			}
			cfg = source.Draft
			cfg.Basic = app.Basic{req.Name, req.Description}
		}
		a = app.App{ID: app.ID("app"), AgentID: app.ID("agent"), TenantID: p.TenantID, OwnerID: p.UserID, Draft: cfg, Revision: app.ID("draft"), Releases: []app.Release{}, UpdatedAt: app.Now()}
		st.Apps[a.ID] = a
		return nil
	}); e != nil {
		return e
	}
	s.event(p, "application.create", a.ID, "success", "")
	Write(w, a)
	return nil
}
func (s *Server) detail(w http.ResponseWriter, r *http.Request) error {
	a, e := s.getApp(Principal(r), r.PathValue("app_id"), true)
	if e != nil {
		return e
	}
	Write(w, a)
	return nil
}
func validateConfig(c app.Config) error {
	if strings.TrimSpace(c.Basic.Name) == "" || len([]rune(c.Basic.Name)) > 80 || strings.TrimSpace(c.ModelPrompt.ModelID) == "" || strings.TrimSpace(c.ModelPrompt.Prompt) == "" || len(c.ModelPrompt.Prompt) > 16000 {
		return fail(400, "INVALID_REQUEST", "请填写名称、一个主模型及有效提示词")
	}
	services := map[string]bool{}
	for _, ref := range c.CapabilityRefs.ServiceRefs {
		if services[ref.ServiceID] {
			return fail(400, "INVALID_REQUEST", "同一服务只能引用一个版本")
		}
		services[ref.ServiceID] = true
	}
	if len(c.CapabilityRefs.MCPTools) > 8 {
		return fail(400, "INVALID_REQUEST", "单个应用最多可配置八个 MCP 工具")
	}
	seenMCP := map[app.MCPToolRef]bool{}
	for _, ref := range c.CapabilityRefs.MCPTools {
		if !ref.Valid() || seenMCP[ref] {
			return fail(400, "INVALID_REQUEST", "MCP 工具引用无效或重复")
		}
		seenMCP[ref] = true
	}
	allowed := map[string]bool{"cognitive_discover_assets": true, "cognitive_get_asset_context": true, "cognitive_execute": true, "cognitive_execute_relational": true, "cognitive_execute_task": true, "cognitive_call_service": true, "cognitive_update_plan": true}
	for _, n := range c.CapabilityRefs.ToolNames {
		if !allowed[n] {
			return fail(400, "INVALID_REQUEST", "应用只能使用已登记的受控工具")
		}
	}
	return nil
}
func (s *Server) saveDraft(w http.ResponseWriter, r *http.Request) error {
	p := Principal(r)
	a, e := s.getApp(p, r.PathValue("app_id"), true)
	if e != nil {
		return e
	}
	if e = s.requireApplicationAction(p, a, applicationActionEdit); e != nil {
		return e
	}
	var req struct {
		Expected string `json:"expected_draft_revision"`
		app.Config
	}
	if e := Decode(r, &req); e != nil {
		return e
	}
	if e := validateConfig(req.Config); e != nil {
		return e
	}
	if out, ok, e := s.Store.TrySaveApplicationDraftV3(r.Context(), p.TenantID, r.PathValue("app_id"), p.UserID, p.ApplicationID, requestID(r), req.Expected, req.Config); ok {
		if e = applicationStoreError(e, "草稿已被更新，请刷新后比较", "应用不存在或不可访问"); e != nil {
			return e
		}
		Write(w, out)
		return nil
	}
	var out app.App
	e = s.Store.UpdateOperationalContext(r.Context(), func(st *app.State) error {
		a := st.Apps[r.PathValue("app_id")]
		if a.Revision != req.Expected {
			return fail(409, "VERSION_INCOMPATIBLE", "草稿已被更新，请刷新后比较")
		}
		a.Draft = req.Config
		a.Revision = app.ID("draft")
		a.UpdatedAt = app.Now()
		st.Apps[a.ID] = a
		appendAudit(st, p, "application.draft.save", a.ID, "success", "", requestID(r))
		out = a
		return nil
	})
	if e != nil {
		return e
	}
	Write(w, out)
	return nil
}
func (s *Server) checkRelease(w http.ResponseWriter, r *http.Request) error {
	p := Principal(r)
	a, e := s.getApp(p, r.PathValue("app_id"), true)
	if e != nil {
		return e
	}
	if e = s.requireApplicationAction(p, a, applicationActionPublish); e != nil {
		return e
	}
	configurationPrincipal := p
	configurationPrincipal.ApplicationID = a.ID
	configurationPrincipal.ReleaseID = ""
	configurationPrincipal.TurnID = ""
	configurationPrincipal.Purpose = "application_configuration"
	var req struct {
		Revision string `json:"expected_draft_revision"`
	}
	if e := Decode(r, &req); e != nil {
		return e
	}
	if req.Revision != a.Revision {
		return fail(409, "VERSION_INCOMPATIBLE", "草稿已更新")
	}
	if e = validateConfig(a.Draft); e != nil {
		return e
	}
	if a.Draft.ModelPrompt.ModelID != "validation-only" {
		if _, err := s.modelClient(r.Context(), p, a.Draft.ModelPrompt.ModelID); err != nil {
			return fail(409, "REFERENCE_NOT_READY", "模型配置或凭据不可用")
		}
	}
	if len(a.Draft.CapabilityRefs.MCPTools) > 0 {
		ctx, cancel := context.WithTimeout(r.Context(), 15*time.Second)
		defer cancel()
		for _, tool := range a.Draft.CapabilityRefs.MCPTools {
			if _, _, err := s.openMCPTool(ctx, p, tool); err != nil {
				return err
			}
		}
	}
	refs := []map[string]any{}
	if len(a.Draft.CapabilityRefs.AssetRefs) > 0 {
		raw, err := s.Client.Do(r.Context(), configurationPrincipal, "POST", "/internal/v1/assets/context", map[string]any{"asset_refs": a.Draft.CapabilityRefs.AssetRefs, "level": "SUMMARY"}, "")
		if err != nil {
			return err
		}
		var context struct {
			Items []struct {
				ID      string `json:"asset_id"`
				Version string `json:"resolved_version"`
			} `json:"items"`
		}
		if json.Unmarshal(raw, &context) != nil {
			return fail(503, "CAPABILITY_UNAVAILABLE", "资产上下文无效")
		}
		for _, item := range context.Items {
			if item.Version == "" {
				return fail(409, "REFERENCE_NOT_READY", "资产版本未确定")
			}
			refs = append(refs, map[string]any{"kind": "ASSET", "id": item.ID, "version": item.Version})
		}
		if len(context.Items) != len(a.Draft.CapabilityRefs.AssetRefs) {
			return fail(409, "REFERENCE_NOT_READY", "资产引用未全部解析")
		}
	}
	for _, x := range a.Draft.CapabilityRefs.ServiceRefs {
		refs = append(refs, map[string]any{"kind": "SERVICE", "id": x.ServiceID, "version": x.Version})
	}
	if len(refs) == 0 && len(a.Draft.CapabilityRefs.MCPTools) == 0 && len(a.Draft.CapabilityRefs.ToolNames) == 0 {
		return fail(400, "REFERENCE_NOT_READY", "至少选择一个资产、服务或工具")
	}
	validationID := app.ID("mcp_validation")
	if len(refs) > 0 {
		b, e := s.Client.Do(r.Context(), configurationPrincipal, "POST", "/internal/v1/references/validate", map[string]any{"references": refs, "draft_revision": a.Revision, "purpose": "APPLICATION_RELEASE"}, "")
		if e != nil {
			return e
		}
		var v struct {
			Status string `json:"status"`
			ID     string `json:"validation_id"`
		}
		if json.Unmarshal(b, &v) != nil || v.Status != "PASS" {
			Write(w, map[string]any{"status": "BLOCKED", "issues": []string{"引用版本或权限检查未通过"}})
			return nil
		}
		validationID = v.ID
	}
	until := time.Now().Add(5 * time.Minute)
	if check, ok, e := s.Store.TryRecordReleaseCheckV3(r.Context(), p.TenantID, a.ID, p.UserID, a.Revision, validationID, until); ok {
		if e = applicationStoreError(e, "草稿已更新", "应用不存在或不可访问"); e != nil {
			return e
		}
		Write(w, map[string]any{"check_id": check.ID, "draft_revision": check.Revision, "valid_until": check.ExpiresAt, "status": "PASS", "issues": []string{}})
		return nil
	}
	check := app.Check{ID: app.ID("check"), AppID: a.ID, Revision: a.Revision, UserID: p.UserID, ExpiresAt: until, ValidationID: validationID}
	if e = s.Store.UpdateOperationalContext(r.Context(), func(st *app.State) error { st.Checks[check.ID] = check; return nil }); e != nil {
		return e
	}
	Write(w, map[string]any{"check_id": check.ID, "draft_revision": check.Revision, "valid_until": check.ExpiresAt, "status": "PASS", "issues": []string{}})
	return nil
}
func (s *Server) release(w http.ResponseWriter, r *http.Request) error {
	p := Principal(r)
	a, e := s.getApp(p, r.PathValue("app_id"), true)
	if e != nil {
		return e
	}
	if e = s.requireApplicationAction(p, a, applicationActionPublish); e != nil {
		return e
	}
	var req struct {
		CheckID  string  `json:"check_id"`
		Revision string  `json:"expected_draft_revision"`
		Current  *string `json:"expected_current_release_id"`
		Note     string  `json:"release_note"`
	}
	if e := Decode(r, &req); e != nil {
		return e
	}
	if out, ok, e := s.Store.TryPublishReleaseV3(r.Context(), p.TenantID, r.PathValue("app_id"), p.UserID, p.ApplicationID, requestID(r), req.CheckID, req.Revision, req.Current, req.Note); ok {
		if e = applicationStoreError(e, "草稿已被更新，请刷新后比较", "应用不存在或不可访问"); e != nil {
			return e
		}
		Write(w, out)
		return nil
	}
	var out app.Release
	e = s.Store.UpdateOperationalContext(r.Context(), func(st *app.State) error {
		a := st.Apps[r.PathValue("app_id")]
		c, ok := st.Checks[req.CheckID]
		if !ok || c.AppID != a.ID || c.UserID != p.UserID || c.Revision != a.Revision || req.Revision != a.Revision || time.Now().After(c.ExpiresAt) {
			return fail(409, "VERSION_INCOMPATIBLE", "检查已失效，请重新检查当前草稿")
		}
		if (a.CurrentReleaseID == nil) != (req.Current == nil) || (a.CurrentReleaseID != nil && *a.CurrentReleaseID != *req.Current) {
			return fail(409, "VERSION_INCOMPATIBLE", "当前发布已变化，请刷新")
		}
		out = app.Release{ID: app.ID("release"), AppID: a.ID, Config: a.Draft, Note: req.Note, PublishedAt: app.Now(), PublishedBy: p.UserID}
		a.Releases = append(a.Releases, out)
		a.CurrentReleaseID = &out.ID
		st.Apps[a.ID] = a
		delete(st.Checks, req.CheckID)
		appendAudit(st, p, "application.publish", out.AppID, "success", "", requestID(r))
		return nil
	})
	if e != nil {
		return e
	}
	Write(w, out)
	return nil
}
func (s *Server) releases(w http.ResponseWriter, r *http.Request) error {
	a, e := s.getApp(Principal(r), r.PathValue("app_id"), true)
	if e != nil {
		return e
	}
	items := append([]app.Release{}, a.Releases...)
	sort.Slice(items, func(i, j int) bool {
		if items[i].PublishedAt == items[j].PublishedAt {
			return items[i].ID > items[j].ID
		}
		return items[i].PublishedAt > items[j].PublishedAt
	})
	out, e := page(items, r)
	if e != nil {
		return e
	}
	Write(w, out)
	return nil
}
func (s *Server) createSession(w http.ResponseWriter, r *http.Request) error {
	p := Principal(r)
	a, e := s.getApp(p, r.PathValue("app_id"), false)
	if e != nil {
		return e
	}
	var req struct {
		Title string `json:"title"`
	}
	if e = Decode(r, &req); e != nil {
		return e
	}
	req.Title = strings.TrimSpace(req.Title)
	customized := req.Title != ""
	if len([]rune(req.Title)) > 80 {
		return fail(400, "INVALID_REQUEST", "标题不能超过80个字符")
	}
	if req.Title == "" {
		req.Title = "新对话"
	}
	sess := app.Session{ID: app.ID("session"), AppID: a.ID, TenantID: p.TenantID, OwnerID: p.UserID, Title: req.Title, TitleCustomized: customized, CreatedAt: app.Now(), UpdatedAt: app.Now(), Revision: app.ID("revision"), Messages: []app.Message{}}
	mutate := func(st *app.State) error {
		current, ok := st.Apps[a.ID]
		if !ok || !s.canUse(*st, p, current) {
			return fail(403, "AUTHORIZATION_DENIED", "应用使用授权已撤销")
		}
		st.Sessions[sess.ID] = sess
		return nil
	}
	if e = s.applySessionMutation(r.Context(), mutate); e != nil {
		return e
	}
	Write(w, sess)
	return nil
}
func (s *Server) owned(p governance.Principal, id string) (app.Session, error) {
	v, _, err := s.ownedWithState(context.Background(), p, id)
	return v, err
}

func (s *Server) ownedWithState(ctx context.Context, p governance.Principal, id string) (app.Session, app.State, error) {
	v, st, err := s.Store.ReadSessionAccessContext(ctx, p.TenantID, id)
	if errors.Is(err, app.ErrSessionUnavailable) {
		return v, st, fail(404, "ASSET_UNAVAILABLE", "会话不存在或不可访问")
	}
	if err != nil {
		return v, st, fail(503, "CAPABILITY_UNAVAILABLE", "持久化服务不可用")
	}
	if v.OwnerID != p.UserID {
		return v, st, fail(404, "ASSET_UNAVAILABLE", "会话不存在或不可访问")
	}
	if _, e := s.getAppFromState(st, p, v.AppID, false); e != nil {
		return v, st, e
	}
	return v, st, nil
}
func (s *Server) session(w http.ResponseWriter, r *http.Request) error {
	p := Principal(r)
	v, st, e := s.ownedWithState(r.Context(), p, r.PathValue("id"))
	if e != nil {
		return e
	}
	v = sessionMetadata(v)
	v.PendingServiceTurn = nil
	v.PendingToolTurn = nil // recovery receipts remain server-side
	v.RunLeaseID = ""
	v.RunLeaseUntil = 0
	a := st.Apps[v.AppID]
	rel, _ := app.Current(a)
	if r.URL.Query().Get("include_messages") == "false" {
		v.Messages = nil
	} else {
		v.Messages = s.visibleMessagesFromState(st, p, v)
	}
	Write(w, map[string]any{"session": v, "application": map[string]any{"app_id": a.ID, "name": rel.Config.Basic.Name, "welcome": rel.Config.ConversationDefaults.Welcome, "suggested_questions": rel.Config.ConversationDefaults.SuggestedQuestions}})
	return nil
}
func (s *Server) messages(w http.ResponseWriter, r *http.Request) error {
	p := Principal(r)
	v, st, e := s.ownedWithState(r.Context(), p, r.PathValue("session_id"))
	if e != nil {
		return e
	}
	n := 20
	if q := r.URL.Query().Get("limit"); q != "" {
		x, err := strconv.Atoi(q)
		if err != nil || x < 1 || x > 200 {
			return fail(400, "INVALID_REQUEST", "每页数量应为1到200")
		}
		n = x
	}
	before := r.URL.Query().Get("before_time")
	beforeID := r.URL.Query().Get("before_message_id")
	if before != "" && beforeID != "" {
		return fail(400, "INVALID_REQUEST", "请选择一种消息游标")
	}
	end := len(v.Messages)
	if beforeID != "" {
		end = -1
		for i, m := range v.Messages {
			if m.ID == beforeID {
				end = i
				break
			}
		}
		if end < 0 {
			return fail(400, "INVALID_REQUEST", "消息游标不属于当前会话")
		}
	}
	visible := s.visibleMessagesFromState(st, p, v)
	items := append([]app.Message{}, visible[:end]...)
	if before != "" {
		boundary, err := time.Parse(time.RFC3339Nano, before)
		if err != nil {
			return fail(400, "INVALID_REQUEST", "时间格式无效")
		}
		items = []app.Message{}
		for _, m := range visible {
			created, err := time.Parse(time.RFC3339Nano, m.CreatedAt)
			if err == nil && created.Before(boundary) {
				items = append(items, m)
			}
		}
	}
	more := len(items) > n
	if more {
		items = items[len(items)-n:]
	}
	var next any
	if more && len(items) > 0 {
		next = items[0].ID
	}
	Write(w, map[string]any{"success": true, "data": items, "has_more": more, "next_before_message_id": next})
	return nil
}
func (s *Server) assets(w http.ResponseWriter, r *http.Request) error {
	p := Principal(r)
	if e := s.requireBuild(p); e != nil {
		return e
	}
	body := map[string]any{}
	for _, k := range []string{"query", "cursor", "domain_ref"} {
		if v := r.URL.Query().Get(k); v != "" {
			body[k] = v
		}
	}
	if e := selectorPaging(r, body); e != nil {
		return e
	}
	if t := r.URL.Query()["asset_types"]; len(t) > 0 {
		body["asset_types"] = t
	}
	limit := 20
	if raw, ok := body["limit"].(int); ok {
		limit = raw
	}
	cursor, _ := body["cursor"].(string)
	query, _ := body["query"].(string)
	domain, _ := body["domain_ref"].(string)
	const a4CursorPrefix, deCursorPrefix = "a4:", "de:"
	a4Cursor, fromA4 := strings.CutPrefix(cursor, a4CursorPrefix)
	deCursor, fromDE := strings.CutPrefix(cursor, deCursorPrefix)
	if (fromA4 && a4Cursor == "") || (fromDE && deCursor == "") {
		return fail(400, "INVALID_REQUEST", "分页游标无效")
	}
	switch s.catalogMode() {
	case catalogModeABC:
		if cursor != "" && !fromA4 {
			return fail(400, "INVALID_REQUEST", "分页游标不属于 A4 目录")
		}
		return s.discoverA4(w, r, query, domain, a4Cursor, limit, body["asset_types"])
	case catalogModeBridge:
		if fromA4 {
			return fail(400, "INVALID_REQUEST", "分页游标不属于当前资产目录")
		}
		if fromDE {
			body["cursor"] = deCursor
		}
		if s.Client == nil {
			return fail(503, "CAPABILITY_UNAVAILABLE", "D/E 兼容目录未连接")
		}
		p.Purpose = "application_configuration"
		b, e := s.Client.Do(r.Context(), p, "POST", "/internal/v1/assets/discover", body, "")
		if e != nil {
			return e
		}
		payload, err := mergeCatalogSource(b, s.deCatalogSource())
		if err != nil {
			return err
		}
		if next, ok := payload["next_cursor"].(string); ok && next != "" && fromDE {
			payload["next_cursor"] = deCursorPrefix + next
		}
		Write(w, payload)
		return nil
	default:
		return fail(503, "CAPABILITY_UNAVAILABLE", "资产目录模式配置无效")
	}
}

func (s *Server) assetSelectorContext(w http.ResponseWriter, r *http.Request) error {
	p := Principal(r)
	if e := s.requireBuild(p); e != nil {
		return e
	}
	assetID := strings.TrimSpace(r.PathValue("asset_id"))
	if assetID == "" {
		return fail(400, "INVALID_REQUEST", "资产标识不能为空")
	}
	level := strings.TrimSpace(r.URL.Query().Get("level"))
	if level == "" {
		level = "STANDARD"
	}
	switch level {
	case "SUMMARY", "STANDARD", "EXECUTION_CONTEXT":
	default:
		return fail(400, "INVALID_REQUEST", "不支持的上下文级别")
	}
	switch s.catalogMode() {
	case catalogModeABC:
		return s.readA4Context(w, r, assetID, level)
	case catalogModeBridge:
	default:
		return fail(503, "CAPABILITY_UNAVAILABLE", "资产目录模式配置无效")
	}
	if s.Client == nil {
		return fail(503, "CAPABILITY_UNAVAILABLE", "D/E 兼容目录未连接")
	}
	p.Purpose = "application_configuration"
	raw, e := s.Client.Do(r.Context(), p, "POST", "/internal/v1/assets/context", map[string]any{
		"asset_refs": []map[string]string{{"asset_id": assetID}},
		"level":      level,
	}, "")
	if e != nil {
		return e
	}
	var de map[string]any
	if err := json.Unmarshal(raw, &de); err != nil {
		return fail(503, "CAPABILITY_UNAVAILABLE", "认知服务响应格式错误")
	}
	de["catalog_source"] = s.deCatalogSource()
	if items, ok := de["items"].([]any); ok {
		for _, row := range items {
			item, ok := row.(map[string]any)
			if !ok {
				continue
			}
			if _, ok := item["data_source"]; !ok {
				item["data_source"] = s.deCatalogSource()
			}
		}
	}
	Write(w, de)
	return nil
}

func nullableCursor(c string) any {
	if c == "" {
		return nil
	}
	return c
}

func filterAssetTypes(items []map[string]any, types any) []map[string]any {
	list, ok := types.([]string)
	if !ok || len(list) == 0 {
		return items
	}
	allowed := map[string]bool{}
	for _, t := range list {
		allowed[t] = true
	}
	out := make([]map[string]any, 0, len(items))
	for _, item := range items {
		at, _ := item["asset_type"].(string)
		if allowed[at] {
			out = append(out, item)
		}
	}
	return out
}

func mergeCatalogSource(raw json.RawMessage, source string) (map[string]any, error) {
	payload := map[string]any{}
	if err := json.Unmarshal(raw, &payload); err != nil {
		return nil, fail(503, "CAPABILITY_UNAVAILABLE", "认知服务响应格式错误")
	}
	if items, ok := payload["items"].([]any); ok {
		for _, item := range items {
			row, ok := item.(map[string]any)
			if !ok {
				continue
			}
			if _, ok := row["data_source"]; !ok {
				row["data_source"] = source
			}
		}
	}
	payload["catalog_source"] = source
	return payload, nil
}
func (s *Server) services(w http.ResponseWriter, r *http.Request) error {
	p := Principal(r)
	if e := s.requireBuild(p); e != nil {
		return e
	}
	p.Purpose = "application_configuration"
	body := map[string]any{"channel": "INTERNAL_APPLICATION", "query": r.URL.Query().Get("query")}
	if e := selectorPaging(r, body); e != nil {
		return e
	}
	b, e := s.Client.Do(r.Context(), p, "POST", "/internal/v1/services/discover", body, "")
	if e != nil {
		return e
	}
	Write(w, b)
	return nil
}

func (s *Server) evidenceGraph(w http.ResponseWriter, r *http.Request) error {
	p := Principal(r)
	v, e := s.owned(p, r.URL.Query().Get("session_id"))
	if e != nil {
		return e
	}
	var found *app.Message
	requestedExecutionID := r.PathValue("execution_id")
	for _, m := range v.Messages {
		allowed := m.ExecutionID == requestedExecutionID
		for _, executionID := range m.ExecutionIDs {
			if executionID == requestedExecutionID {
				allowed = true
				break
			}
		}
		if m.ID == r.URL.Query().Get("message_id") && allowed {
			x := m
			found = &x
		}
	}
	if found == nil {
		return fail(404, "ASSET_UNAVAILABLE", "证据与消息关联不存在")
	}
	p.ApplicationID = v.AppID
	p.ReleaseID = found.ReleaseID
	p.TurnID = found.TurnID
	p.Purpose = "evidence_read"
	b, e := s.Client.Do(r.Context(), p, "GET", "/internal/v1/executions/"+requestedExecutionID+"/evidence/graph", nil, "")
	if e != nil {
		return e
	}
	Write(w, b)
	return nil
}

func (s *Server) evidence(w http.ResponseWriter, r *http.Request) error {
	p := Principal(r)
	v, e := s.owned(p, r.URL.Query().Get("session_id"))
	if e != nil {
		return e
	}
	var found *app.Message
	requestedExecutionID := r.PathValue("execution_id")
	for _, m := range v.Messages {
		allowed := m.ExecutionID == requestedExecutionID
		for _, executionID := range m.ExecutionIDs {
			if executionID == requestedExecutionID {
				allowed = true
				break
			}
		}
		if m.ID == r.URL.Query().Get("message_id") && allowed {
			x := m
			found = &x
		}
	}
	if found == nil {
		return fail(404, "ASSET_UNAVAILABLE", "证据与消息关联不存在")
	}
	p.ApplicationID = v.AppID
	p.ReleaseID = found.ReleaseID
	p.TurnID = found.TurnID
	p.Purpose = "evidence_read"
	b, e := s.Client.Do(r.Context(), p, "GET", "/internal/v1/executions/"+requestedExecutionID+"/evidence", nil, "")
	if e != nil {
		return e
	}
	Write(w, b)
	return nil
}

// Internal endpoints authenticate the calling service independently of browser identities.
func (s *Server) InternalHandler() http.Handler {
	m := http.NewServeMux()
	wrap := func(h http.HandlerFunc) http.HandlerFunc {
		return func(w http.ResponseWriter, r *http.Request) {
			if !s.serviceAuthenticated(r) {
				ErrorResponse(w, fail(401, "AUTHENTICATION_REQUIRED", "服务凭据无效"))
				return
			}
			if s.Store.CheckLight(r.Context()) != nil {
				ErrorResponse(w, fail(503, "CAPABILITY_UNAVAILABLE", "持久化服务不可用"))
				return
			}
			h(w, r)
		}
	}
	m.HandleFunc("POST /internal/v1/identity/introspect", wrap(func(w http.ResponseWriter, r *http.Request) {
		var req struct {
			Audience string `json:"audience"`
			Purpose  string `json:"purpose"`
		}
		if e := Decode(r, &req); e != nil {
			ErrorResponse(w, e)
			return
		}
		p, e := s.verifyDelegation(r.Context(), r.Header.Get("X-Delegation-Token"))
		if e != nil || req.Audience != p.Audience || req.Purpose != p.Purpose {
			Write(w, map[string]any{"active": false})
			return
		}
		var client any
		if p.ApplicationID != "" {
			client = map[string]any{"type": "APPLICATION", "id": p.ApplicationID}
		}
		mode := "DIRECT_USER"
		if client != nil {
			mode = "ON_BEHALF_OF_USER"
		}
		ctx := map[string]any{"tenant_id": p.TenantID, "actor_user_id": p.UserID, "client": client, "mode": mode, "delegation_id": app.ID("delegation"), "audience": p.Audience, "expires_at": time.Unix(p.Expires, 0).UTC().Format(time.RFC3339)}
		if p.ApplicationID != "" {
			ctx["application_id"] = p.ApplicationID
			if p.ReleaseID != "" {
				ctx["application_release_id"] = p.ReleaseID
			}
			if p.TurnID != "" {
				ctx["turn_id"] = p.TurnID
			}
		}
		Write(w, map[string]any{"active": true, "principal_context": ctx})
	}))
	m.HandleFunc("POST /internal/v1/authorization/check", wrap(func(w http.ResponseWriter, r *http.Request) {
		var req struct {
			Action   string                    `json:"action"`
			Resource struct{ Type, ID string } `json:"resource"`
			Context  map[string]any            `json:"context"`
		}
		if e := Decode(r, &req); e != nil {
			ErrorResponse(w, e)
			return
		}
		p, e := s.verifyDelegation(r.Context(), r.Header.Get("X-Delegation-Token"))
		if e != nil {
			ErrorResponse(w, fail(401, "AUTHENTICATION_REQUIRED", "委托无效"))
			return
		}
		allow := s.CanResource(p, req.Resource.Type, req.Resource.ID, req.Action)
		decision := "DENY"
		scopes := []map[string]string{}
		if allow {
			decision = "ALLOW"
			scopes = append(scopes, map[string]string{"resource_id": req.Resource.ID, "scope_ref": applicationScopeRef(p.TenantID, p.Scope)})
		}
		Write(w, map[string]any{"decision": decision, "decision_id": app.ID("decision"), "policy_revision": "demo-policy-v1", "scope_constraints": scopes})
	}))
	m.HandleFunc("GET /internal/v1/outbox-metrics", wrap(func(w http.ResponseWriter, r *http.Request) {
		if e := s.outboxMetrics(w, r); e != nil {
			ErrorResponse(w, e)
		}
	}))
	m.HandleFunc("GET /internal/v1/delivery-receipts/{event_id}", wrap(func(w http.ResponseWriter, r *http.Request) {
		if e := s.deliveryReceipt(w, r); e != nil {
			ErrorResponse(w, e)
		}
	}))
	for _, kind := range []string{"audit-events", "usage-events"} {
		kind := kind
		m.HandleFunc("POST /internal/v1/"+kind, wrap(func(w http.ResponseWriter, r *http.Request) {
			var event map[string]any
			if e := Decode(r, &event); e != nil {
				ErrorResponse(w, e)
				return
			}
			if !validEvent(kind, event) {
				ErrorResponse(w, fail(400, "INVALID_REQUEST", "事件不符合接口契约"))
				return
			}
			id, _ := event["event_id"].(string)
			producer, _ := event["producer"].(string)
			if id == "" || r.Header.Get("Idempotency-Key") != id {
				ErrorResponse(w, fail(400, "INVALID_REQUEST", "事件来源或标识无效"))
				return
			}
			switch producer {
			case "E":
			case "G":
				eventType, _ := event["event_type"].(string)
				if kind != "audit-events" || !strings.HasPrefix(eventType, "application.") {
					ErrorResponse(w, fail(400, "INVALID_REQUEST", "事件来源或标识无效"))
					return
				}
				if !s.serviceAuthenticated(r) {
					ErrorResponse(w, fail(401, "AUTHENTICATION_REQUIRED", "服务凭据无效"))
					return
				}
			default:
				ErrorResponse(w, fail(400, "INVALID_REQUEST", "事件来源或标识无效"))
				return
			}
			b, _ := json.Marshal(event)
			sum := sha256.Sum256(b)
			digest := hex.EncodeToString(sum[:])
			receipt := "ACCEPTED"
			e := s.Store.UpdateOperationalContext(r.Context(), func(st *app.State) error {
				k := "42:" + kind + ":" + producer + ":" + id
				if old, ok := st.Receipts[k]; ok {
					if old != digest {
						return fail(409, "IDEMPOTENCY_CONFLICT", "同一事件标识对应不同内容")
					}
					receipt = "DUPLICATE"
					return nil
				}
				st.Receipts[k] = digest
				subject, _ := event["subject"].(map[string]any)
				eventTenant := subject["tenant_id"]
				if kind == "usage-events" {
					eventTenant = event["tenant_id"]
				}
				if eventTenant != "42" {
					return fail(403, "AUTHORIZATION_DENIED", "事件主体不在服务授权企业内")
				}
				if kind == "audit-events" {
					actor, _ := subject["actor_user_id"].(string)
					action, _ := event["action"].(string)
					outcome, _ := event["outcome"].(string)
					when, _ := event["occurred_at"].(string)
					client, _ := subject["client_id"].(string)
					resource, _ := event["resource"].(map[string]any)
					resourceID, _ := resource["id"].(string)
					correlation, _ := event["correlation"].(map[string]any)
					execution, _ := correlation["execution_id"].(string)
					turn, _ := correlation["turn_id"].(string)
					duplicateAudit := false
					for _, existing := range st.Audit {
						if existing.ID == id {
							duplicateAudit = true
							break
						}
					}
					if !duplicateAudit {
						st.Audit = append(st.Audit, app.Event{TenantID: "42", ID: id, OccurredAt: when, ActorID: actor, ClientID: client, Action: action, Outcome: outcome, ResourceID: resourceID, ExecutionID: execution, RequestID: turn})
					} else if producer == "G" {
						receipt = "DUPLICATE"
					}
				}
				if kind == "usage-events" {
					st.Usage = append(st.Usage, event)
				}
				return nil
			})
			if e != nil {
				ErrorResponse(w, e)
				return
			}
			Write(w, map[string]any{"event_id": id, "receipt_status": receipt})
		}))
	}
	m.HandleFunc("POST /internal/v1/config/resolve", wrap(func(w http.ResponseWriter, r *http.Request) {
		var req struct {
			Keys  []string `json:"keys"`
			Known *string  `json:"known_revision"`
		}
		if e := Decode(r, &req); e != nil {
			ErrorResponse(w, e)
			return
		}
		values := map[string]any{}
		allowed := map[string]any{"default_locale": "zh-CN", "default_timezone": "Asia/Shanghai", "max_result_rows": 100}
		for _, k := range req.Keys {
			v, ok := allowed[k]
			if !ok {
				ErrorResponse(w, fail(403, "AUTHORIZATION_DENIED", "配置键未在公共白名单内"))
				return
			}
			values[k] = v
		}
		Write(w, map[string]any{"revision": "public-config-v1", "values": values})
	}))
	return m
}
