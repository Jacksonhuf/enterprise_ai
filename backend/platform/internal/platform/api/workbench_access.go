package api

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"net/http"
	"os"
	"regexp"
	"strings"
	"time"

	app "github.com/Tencent/WeKnora/internal/platform/applications"
	"github.com/Tencent/WeKnora/internal/platform/governance"
)

const demoWorkbenchApplication = "cognara-workbench"

func (s *Server) workbenchDemo() bool {
	return s.AllowDemoIdentities && s.ResolveBrowserIdentity == nil
}

func (s *Server) workbenchApplication() string {
	id := strings.TrimSpace(s.WorkbenchApplicationID)
	if id == "" {
		id = strings.TrimSpace(os.Getenv("FG_WORKBENCH_APPLICATION_ID"))
	}
	if id == "" && s.workbenchDemo() {
		return demoWorkbenchApplication
	}
	return id
}

func (s *Server) validWorkbenchGrant(subjectType, subjectID, action, selector string) bool {
	if subjectType == "APPLICATION" && (subjectID == "" || subjectID != s.workbenchApplication()) {
		return false
	}
	return governance.ValidWorkbenchGrant(action, selector)
}

type workbenchSubject struct {
	p           governance.Principal
	grants      []app.Grant
	application bool
	demo        bool
	active      bool
}

func (s *Server) workbenchSubject(ctx context.Context, st app.State, p governance.Principal, application bool) workbenchSubject {
	subject := workbenchSubject{p: p, application: application, demo: s.workbenchDemo()}
	groups, active := s.effectiveGroups(ctx, p)
	subject.active = active && p.TenantID != "" && p.UserID != ""
	if application && (p.ApplicationID == "" || p.ApplicationID != s.workbenchApplication()) {
		subject.active = false
	}
	for _, g := range st.Grants {
		if g.TenantID != p.TenantID || g.ResourceType != governance.WorkbenchResourceType || g.Scope != p.Scope {
			continue
		}
		match := false
		switch {
		case application:
			match = g.SubjectType == "APPLICATION" && g.SubjectID == p.ApplicationID
		case g.SubjectType == "USER":
			match = g.SubjectID == p.UserID
		case g.SubjectType == "GROUP":
			match = governance.HasGroup(groups, g.SubjectID)
		}
		if match {
			subject.grants = append(subject.grants, g)
		}
	}
	return subject
}

// selectors returns granted selectors and whether the development fallback applies.
func (w workbenchSubject) selectors(action string) ([]string, bool) {
	if !w.active {
		return nil, false
	}
	out, explicit := []string{}, false
	for _, g := range w.grants {
		if governance.WorkbenchCovers(g.Action, action) {
			explicit = true
			if g.Active {
				out = append(out, g.ResourceID)
			}
		}
	}
	if explicit || !w.demo {
		return out, false
	}
	// Development hosts only: builders hold every action; plain demo users may author.
	return out, w.application || w.p.CanBuild() || governance.WorkbenchCovers("workbench.author", action) || governance.WorkbenchCovers("workbench.source_picker", action)
}

func (w workbenchSubject) holds(action string) bool {
	if !w.active {
		return false
	}
	if governance.WorkbenchShared(action) {
		return true
	}
	granted, fallback := w.selectors(action)
	return fallback || len(granted) > 0
}

func (w workbenchSubject) permits(action, resource string, scopes []string) bool {
	if !w.active || !governance.WorkbenchKnown(action, resource) || !governance.WorkbenchTenantMatches(w.p.TenantID, scopes) {
		return false
	}
	granted, fallback := w.selectors(action)
	return fallback || governance.WorkbenchPermits(action, granted, scopes)
}

func (s *Server) workbenchSubjects(ctx context.Context, p governance.Principal) []workbenchSubject {
	st := s.Store.ReadOperational()
	subjects := []workbenchSubject{s.workbenchSubject(ctx, st, p, false)}
	if p.ApplicationID != "" {
		subjects = append(subjects, s.workbenchSubject(ctx, st, p, true))
	}
	return subjects
}

func holdsAll(subjects []workbenchSubject, actions ...string) bool {
	for _, subject := range subjects {
		for _, action := range actions {
			if !subject.holds(action) {
				return false
			}
		}
	}
	return true
}

// workbenchRequired derives the route-level actions; the trusted host still checks each object.
func workbenchRequired(op workbenchOperation, body []byte) [][]string {
	var in map[string]json.RawMessage
	_ = json.Unmarshal(body, &in)
	has := func(k string) bool {
		v, ok := in[k]
		return ok && string(bytes.TrimSpace(v)) != "null"
	}
	one := func(a ...string) [][]string { return [][]string{a} }
	switch op.Action {
	case "@read":
		if has("asset_id") {
			return one("draft.formal.read")
		}
		return one("draft.read")
	case "@create":
		if has("base") {
			return one("draft.revise")
		}
		return one("draft.create")
	case "@save":
		switch {
		case has("draft_id"):
			return one("draft.save")
		case has("base") || has("asset_id"):
			return one("draft.revise")
		}
		return one("draft.create")
	case "@state":
		if string(bytes.TrimSpace(in["enabled"])) == "true" {
			return one("c1.enable")
		}
		return one("c1.disable")
	case "@mapping":
		if has("expected_revision") {
			return one("a5.revise")
		}
		return one("a5.create")
	case "@operation":
		return [][]string{{"a5.publish"}, {"c2.activate"}}
	}
	return one(op.Action)
}

type workbenchKey struct {
	AssetID   string `json:"asset_id"`
	MappingID string `json:"mapping_id"`
}

type workbenchPointer struct {
	Current *struct {
		Key      workbenchKey `json:"key"`
		Revision int64        `json:"revision"`
		Digest   string       `json:"digest"`
	} `json:"current"`
	LastRevision int64 `json:"last_revision"`
}

type workbenchIntent struct {
	Action             string            `json:"action"`
	OperationID        string            `json:"operation_id"`
	Key                workbenchKey      `json:"key"`
	Revision           int64             `json:"revision"`
	MappingDigest      string            `json:"mapping_digest"`
	ExpectedGeneration int64             `json:"expected_generation"`
	Before             *workbenchPointer `json:"before,omitempty"`
	ExpiresAt          string            `json:"expires_at"`
}

var (
	workbenchHex32  = regexp.MustCompile(`^[0-9a-f]{32}$`)
	workbenchDigest = regexp.MustCompile(`^[0-9a-f]{64}$`)
	workbenchToken  = regexp.MustCompile(`^[A-Za-z0-9][A-Za-z0-9._+-]{0,63}$`)
)

var workbenchExecuteActions = map[string][]string{
	"PUBLISH":        {"a5.publish"},
	"PUBLISH_GRAPH":  {"a5.publish"},
	"ENABLE":         {"c2.activate"},
	"PUBLISH_ENABLE": {"a5.publish", "c2.activate"},
}

func (k workbenchKey) valid() bool {
	return workbenchHex32.MatchString(k.AssetID) && workbenchToken.MatchString(k.MappingID)
}

// confirmWorkbenchIntent turns the caller's explicit confirmation into a consent the host resolves at G.
func (s *Server) confirmWorkbenchIntent(p governance.Principal, body []byte) (forward, intent []byte, consent string, actions []string, ok bool) {
	var req struct {
		Intent     workbenchIntent   `json:"intent"`
		Selections map[string]string `json:"selections"`
	}
	d := json.NewDecoder(bytes.NewReader(body))
	d.DisallowUnknownFields()
	if d.Decode(&req) != nil {
		return
	}
	in := req.Intent
	actions = workbenchExecuteActions[in.Action]
	expires, err := time.Parse(time.RFC3339Nano, in.ExpiresAt)
	if actions == nil || err != nil || expires.After(time.Now().Add(15*time.Minute)) ||
		!workbenchHex32.MatchString(in.OperationID) || !in.Key.valid() || in.Revision < 1 ||
		!workbenchDigest.MatchString(in.MappingDigest) || in.ExpectedGeneration < 0 ||
		(in.Action == "PUBLISH_GRAPH") != (in.Before == nil) || len(req.Selections) == 0 || len(req.Selections) > 32 {
		return
	}
	if b := in.Before; b != nil {
		if b.LastRevision < 0 {
			return
		}
		if c := b.Current; c != nil && (!c.Key.valid() || c.Revision < 1 || !workbenchDigest.MatchString(c.Digest)) {
			return
		}
	}
	for id, digest := range req.Selections {
		if !workbenchToken.MatchString(id) || !workbenchDigest.MatchString(digest) {
			return
		}
	}
	intent, _ = json.Marshal(in)
	consent = governance.WorkbenchConsent(s.SigningKey, p, intent)
	forward, _ = json.Marshal(map[string]any{"intent": json.RawMessage(intent), "consent": consent, "selections": req.Selections})
	return forward, intent, consent, actions, true
}

func (s *Server) verifyWorkbench(ctx context.Context, token string) (governance.WorkbenchDelegation, error) {
	d, err := governance.VerifyWorkbench(token, append([][]byte{s.SigningKey}, s.PreviousSigningKeys...)...)
	if err != nil {
		return d, err
	}
	if s.RevocationChecker != nil {
		revoked, err := s.RevocationChecker.IsRevoked(ctx, governance.RevocationCheckInput{
			TenantID: d.Principal.TenantID, UserID: d.Principal.UserID, IssuedAt: time.Unix(d.IssuedAt, 0).UTC(),
		})
		if err != nil || revoked {
			return d, errors.New("delegation revoked")
		}
	}
	if _, active := s.effectiveGroups(ctx, d.Principal); !active {
		return d, errors.New("identity inactive")
	}
	if d.Principal.ApplicationID != "" && d.Principal.ApplicationID != s.workbenchApplication() {
		return d, errors.New("workbench application changed")
	}
	return d, nil
}

func (s *Server) registerWorkbenchInternal(m *http.ServeMux, wrap func(http.HandlerFunc) http.HandlerFunc) {
	m.HandleFunc("POST /internal/v1/workbench/introspect", wrap(func(w http.ResponseWriter, r *http.Request) {
		d, err := s.verifyWorkbench(r.Context(), r.Header.Get("X-Delegation-Token"))
		if err != nil {
			Write(w, map[string]any{"active": false})
			return
		}
		p := d.Principal
		out := map[string]any{"active": true, "tenant_id": p.TenantID, "actor_user_id": p.UserID, "display_name": p.Name,
			"mode": "DIRECT", "operation": d.Operation, "request_id": d.RequestID,
			"expires_at": time.Unix(d.Expires, 0).UTC().Format(time.RFC3339)}
		if p.ApplicationID != "" {
			out["mode"], out["application_id"] = "DELEGATED", p.ApplicationID
		}
		Write(w, out)
	}))
	m.HandleFunc("POST /internal/v1/workbench/authorize", wrap(func(w http.ResponseWriter, r *http.Request) {
		var req struct {
			Subject  string   `json:"subject"`
			Action   string   `json:"action"`
			Resource string   `json:"resource"`
			Scopes   []string `json:"scopes"`
		}
		if err := Decode(r, &req); err != nil {
			ErrorResponse(w, err)
			return
		}
		if (req.Subject != "USER" && req.Subject != "APPLICATION") || len(req.Scopes) == 0 || len(req.Scopes) > 4096 {
			ErrorResponse(w, fail(400, "INVALID_REQUEST", "授权请求参数不正确"))
			return
		}
		d, err := s.verifyWorkbench(r.Context(), r.Header.Get("X-Delegation-Token"))
		if err != nil {
			ErrorResponse(w, fail(401, "AUTHENTICATION_REQUIRED", "委托无效"))
			return
		}
		subject := s.workbenchSubject(r.Context(), s.Store.ReadOperational(), d.Principal, req.Subject == "APPLICATION")
		decision := "DENY"
		if subject.permits(req.Action, req.Resource, req.Scopes) {
			decision = "ALLOW"
			if req.Subject == "USER" && governance.WorkbenchAudited(req.Action) && workbenchAuditedOps[d.Operation] {
				s.auditWorkbenchDecision(r.Context(), d, req.Action, req.Resource)
			}
		}
		Write(w, map[string]any{"decision": decision, "decision_id": app.ID("decision"), "policy_revision": "workbench-policy-v1"})
	}))
	m.HandleFunc("POST /internal/v1/workbench/consent", wrap(func(w http.ResponseWriter, r *http.Request) {
		var req struct {
			Consent string `json:"consent"`
		}
		if err := Decode(r, &req); err != nil {
			ErrorResponse(w, err)
			return
		}
		d, err := s.verifyWorkbench(r.Context(), r.Header.Get("X-Delegation-Token"))
		if err != nil {
			ErrorResponse(w, fail(401, "AUTHENTICATION_REQUIRED", "委托无效"))
			return
		}
		var intent workbenchIntent
		if d.Consent == "" || req.Consent != d.Consent || json.Unmarshal(d.Intent, &intent) != nil ||
			!holdsAll(s.workbenchSubjects(r.Context(), d.Principal), workbenchExecuteActions[intent.Action]...) {
			Write(w, map[string]any{"valid": false})
			return
		}
		Write(w, map[string]any{"valid": true, "intent": d.Intent})
	}))
}

func (s *Server) auditWorkbenchDecision(ctx context.Context, d governance.WorkbenchDelegation, action, resource string) {
	events := app.State{}
	appendAudit(&events, d.Principal, "workbench.allow."+action, resource, "success", "", d.RequestID)
	if handled, _ := s.Store.AppendMySQLAuditContext(context.WithoutCancel(ctx), events.Audit); handled {
		return
	}
	_ = s.Store.UpdateOperational(func(st *app.State) error {
		st.Audit = append(st.Audit, events.Audit...)
		return nil
	})
}

// workbenchAccess tells the page which actions the caller holds somewhere in the tenant.
// It only guides rendering; every call is authorized again.
func (s *Server) workbenchAccess(w http.ResponseWriter, r *http.Request) error {
	p := Principal(r)
	catalog, bundles := governance.WorkbenchCatalog()
	st := s.Store.ReadOperational()
	user := s.workbenchSubject(r.Context(), st, p, false)
	delegated := []workbenchSubject{user}
	application := s.workbenchApplication()
	if application != "" {
		q := p
		q.ApplicationID = application
		delegated = append(delegated, s.workbenchSubject(r.Context(), st, q, true))
	}
	direct, both := []string{}, []string{}
	for _, a := range append([]string{"draft.read", "draft.save"}, catalog...) {
		if user.holds(a) {
			direct = append(direct, a)
		}
		if application != "" && holdsAll(delegated, a) {
			both = append(both, a)
		}
	}
	out := map[string]any{"profile": workbenchProfile, "connected": s.abcBaseURL() != "" && len(s.SigningKey) > 0,
		"direct": direct, "delegated": both}
	if p.Role == "admin" {
		out["catalog"] = map[string]any{"actions": catalog, "bundles": bundles, "application_id": application,
			"resource_type": governance.WorkbenchResourceType}
	}
	w.Header().Set("Cache-Control", "no-store")
	Write(w, out)
	return nil
}

// formalWorkbenchActions fills allowed_actions for formal metric and rule reads, which ABC omits.
func formalWorkbenchActions(op workbenchOperation, subjects []workbenchSubject, payload []byte) []byte {
	if op.ID != "metricRead" && op.ID != "ruleRead" {
		return payload
	}
	var out map[string]json.RawMessage
	if json.Unmarshal(payload, &out) != nil || out["allowed_actions"] != nil || string(out["display_status"]) != `"EFFECTIVE"` {
		return payload
	}
	var base struct {
		AssetID string `json:"asset_id"`
	}
	var form struct{ Domain, Kind string }
	if json.Unmarshal(out["base"], &base) != nil || json.Unmarshal(out["form"], &form) != nil {
		return payload
	}
	actions := []string{"read"}
	editable := out["binding"] != nil || out["review_ref"] != nil
	for _, subject := range subjects {
		editable = editable && subject.permits("draft.revise", "b.workbench", []string{"tenant/" + subject.p.TenantID,
			"domain/" + form.Domain, "kind/" + form.Kind, "asset/" + base.AssetID})
	}
	if editable {
		actions = append(actions, "revise")
	}
	out["allowed_actions"], _ = json.Marshal(actions)
	merged, err := json.Marshal(out)
	if err != nil {
		return payload
	}
	return merged
}
