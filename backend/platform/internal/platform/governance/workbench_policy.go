package governance

import (
	"crypto/hmac"
	"crypto/sha256"
	"encoding/base64"
	"encoding/json"
	"errors"
	"sort"
	"strings"
	"time"
	"unicode"
)

// WorkbenchResourceType is the G grant resource type for ABC workbench actions.
const WorkbenchResourceType = "WORKBENCH"

// WorkbenchTenantWide grants an action for every object of the caller's tenant.
const WorkbenchTenantWide = "*"

type workbenchAction struct {
	resources []string
	// exact lists selector prefixes that each need an exact grant; "*" means every selector.
	exact   []string
	shared  bool
	audited bool
}

var workbenchActions = map[string]workbenchAction{}

var workbenchBundles = map[string][]string{}

func defineWorkbench(resource string, audited bool, actions ...string) {
	for _, action := range actions {
		a := workbenchActions[action]
		a.resources = append(a.resources, resource)
		a.audited = a.audited || audited
		workbenchActions[action] = a
	}
}

func defineExact(resource, action string, prefixes ...string) {
	workbenchActions[action] = workbenchAction{resources: []string{resource}, exact: prefixes, audited: true}
}

func prefixed(prefix string, names ...string) []string {
	out := make([]string, len(names))
	for i, n := range names {
		out[i] = prefix + n
	}
	return out
}

func join(groups ...[]string) []string {
	out := []string{}
	for _, g := range groups {
		out = append(out, g...)
	}
	return out
}

func init() {
	for _, a := range []string{"draft.read", "draft.save"} {
		workbenchActions[a] = workbenchAction{resources: []string{"b.workbench"}, shared: true}
	}
	defineWorkbench("b.workbench", false, prefixed("draft.", "create", "revise", "formal.read", "reference", "audit")...)
	defineWorkbench("b.workbench", true, "draft.publish")
	defineWorkbench("b1.model", false, prefixed("b1.", "read", "list_versions")...)
	defineWorkbench("b1.model", true, "b1.register")
	defineWorkbench("b1.version", false, "b1.read")
	defineWorkbench("b1.version", true, prefixed("b1.", "import", "rebuild", "annotate", "review")...)
	defineWorkbench("b2.definition", false, prefixed("b2.", "read", "list", "check_conflicts", "source.read")...)
	defineWorkbench("b2.definition", true, prefixed("b2.", "create", "edit", "confirm_conflicts", "review", "source.review", "withdraw_review")...)
	for prefix, resource := range map[string]string{"b3.": "b3.knowledge", "b32.": "b32.method"} {
		defineWorkbench(resource, false, prefixed(prefix, "read", "list", "history")...)
		defineWorkbench(resource, true, prefixed(prefix, "create", "edit", "review")...)
	}
	defineWorkbench("a1.binding", false, "a1.read")
	defineWorkbench("a1.binding", true, "a1.register", "a3.assign")
	defineWorkbench("a123.asset", false, "a123.read", "a3.history")
	defineWorkbench("a123.asset", true, "a1.refresh", "a2.update", "a3.update", "a3.assign")
	defineWorkbench("a6.lifecycle", false, prefixed("a6.", "read", "history", "resolve")...)
	defineWorkbench("a6.lifecycle", true, prefixed("a6.", "activate", "deactivate")...)
	defineWorkbench("c1.metadata", false, prefixed("c1.", "catalog", "read", "structure.read", "physical", "graph.manifest", "readiness")...)
	defineWorkbench("c1.metadata", true, prefixed("c1.", "register", "update", "configure", "enable", "disable")...)
	defineExact("c1.metadata", "c1.credential.read", "c1/credential/")
	defineExact("c1.metadata", "c1.credential.use", "c1/credential/", "c1/endpoint/")
	defineExact("c1.metadata", "c1.bind", "c1/location/")
	defineExact("c1.metadata", "c1.tables", "c1/database/")
	defineWorkbench("c1.graph", false, "c1.graph.inspect")
	defineWorkbench("c1.graph", true, "c1.graph.read")
	defineWorkbench("a5.mapping", false, prefixed("a5.", "catalog", "read", "validate", "derive")...)
	defineWorkbench("a5.mapping", true, prefixed("a5.", "create", "revise", "publish", "revoke")...)
	defineWorkbench("a5.association", false, "a5.association.read")
	defineWorkbench("a5.association", true, "a5.association.write")
	defineWorkbench("c2.runtime", false, "c2.read")
	defineWorkbench("c2.runtime", true, append(prefixed("c2.", "prepare", "provision", "validate", "activate", "query"), "be08.query")...)
	defineWorkbench("be08.evidence", false, "be08.evidence.read")
	defineExact("c2.fact", "c2.fact.read", "*")
	defineExact("c2.result", "c2.result.read", "*")

	// Formal terms, rules and knowledge resolve their references on read.
	reader := []string{"draft.formal.read", "draft.reference", "b1.read", "b1.list_versions", "b2.read", "b2.list",
		"b3.read", "b3.list", "b3.history", "b32.read", "b32.list", "b32.history",
		"a1.read", "a123.read", "a6.read", "a6.history", "a6.resolve", "a5.association.read"}
	author := join(reader, []string{"draft.create", "draft.revise", "b2.check_conflicts"})
	picker := []string{"a5.catalog", "a5.read", "c1.catalog", "c1.read", "c1.physical", "c1.structure.read",
		"a5.derive", "c2.read", "c2.query", "b2.source.read"}
	publisher := join(author, picker, []string{"draft.publish", "b1.review", "b2.create", "b2.edit", "b2.confirm_conflicts",
		"b2.review", "b2.source.review", "b3.create", "b3.edit", "b3.review",
		"b32.create", "b32.edit", "b32.review", "a1.register", "a3.assign", "a1.refresh", "a2.update",
		"a6.activate", "a5.association.write"})
	dataReader := join(reader, []string{"c1.catalog", "c1.read", "c1.physical", "c1.structure.read", "c1.graph.manifest",
		"c1.readiness", "c1.graph.inspect", "a5.catalog", "a5.read", "c2.read"})
	dataAdmin := join(dataReader, []string{"c1.register", "c1.update", "c1.configure", "c1.enable", "c1.disable",
		"a5.validate", "a5.create", "a5.revise"})
	dataPublisher := join(dataAdmin, []string{"a5.publish", "a5.revoke", "a5.derive", "c2.prepare", "c2.provision",
		"c2.validate", "c2.activate"})
	workbenchBundles = map[string][]string{
		"workbench.reader": reader, "workbench.source_picker": picker, "workbench.author": author, "workbench.publisher": publisher,
		"workbench.data_reader": dataReader, "workbench.data_admin": dataAdmin, "workbench.data_publisher": dataPublisher,
	}
}

// WorkbenchShared reports the Q1 actions every valid member of a tenant holds.
func WorkbenchShared(action string) bool { return workbenchActions[action].shared }

func WorkbenchAudited(action string) bool { return workbenchActions[action].audited }

func WorkbenchKnown(action, resource string) bool {
	for _, r := range workbenchActions[action].resources {
		if r == resource {
			return true
		}
	}
	return false
}

// WorkbenchCovers reports whether a granted action includes the requested action.
func WorkbenchCovers(granted, action string) bool {
	if granted == action {
		return true
	}
	for _, a := range workbenchBundles[granted] {
		if a == action {
			return true
		}
	}
	return false
}

func WorkbenchCatalog() (actions []string, bundles map[string][]string) {
	for a, def := range workbenchActions {
		if !def.shared {
			actions = append(actions, a)
		}
	}
	sort.Strings(actions)
	return actions, workbenchBundles
}

func ValidWorkbenchSelector(s string) bool {
	if strings.TrimSpace(s) != s || s == "" || len(s) > 512 {
		return false
	}
	for _, c := range s {
		if !unicode.IsPrint(c) {
			return false
		}
	}
	return true
}

// ValidWorkbenchGrant validates an (action, selector) pair before it is stored.
func ValidWorkbenchGrant(action, selector string) bool {
	if _, ok := workbenchBundles[action]; ok {
		return selector == WorkbenchTenantWide
	}
	def, ok := workbenchActions[action]
	if !ok || def.shared || !ValidWorkbenchSelector(selector) || strings.HasPrefix(selector, "tenant/") {
		return false
	}
	if len(def.exact) == 0 {
		return true
	}
	if selector == WorkbenchTenantWide {
		return false
	}
	return exactTarget(def, selector)
}

func exactTarget(def workbenchAction, selector string) bool {
	for _, prefix := range def.exact {
		if prefix == "*" || strings.HasPrefix(selector, prefix) {
			return true
		}
	}
	return false
}

func selectorFamily(s string) string {
	parts := strings.Split(s, "/")
	switch parts[0] {
	case "a1", "a5", "b1", "b2", "b3", "b32", "c1", "c2", "be08":
		if len(parts) > 2 {
			if parts[0] == "b3" && parts[1] != "domain" {
				return "b3/object"
			}
			if parts[0] == "b2" && parts[1] != "domain" && parts[1] != "list" {
				return "b2/object"
			}
			return parts[0] + "/" + parts[1]
		}
	}
	return parts[0]
}

func selectorCovered(granted []string, s string) bool {
	for _, g := range granted {
		if s == g || strings.HasPrefix(s, g+"/") {
			return true
		}
	}
	return false
}

// WorkbenchTenantMatches rejects any request that names another tenant.
func WorkbenchTenantMatches(tenant string, scopes []string) bool {
	for _, s := range scopes {
		if strings.HasPrefix(s, "tenant/") && s != "tenant/"+tenant {
			return false
		}
	}
	return true
}

// WorkbenchPermits decides one ABC access request from the selectors granted for that action.
func WorkbenchPermits(action string, granted, scopes []string) bool {
	def, ok := workbenchActions[action]
	if !ok || len(scopes) == 0 {
		return false
	}
	if def.shared {
		return true
	}
	if len(granted) == 0 {
		return false
	}
	if len(def.exact) > 0 {
		set := map[string]bool{}
		for _, g := range granted {
			set[g] = true
		}
		seen := map[string]bool{}
		for _, s := range scopes {
			if !exactTarget(def, s) {
				continue
			}
			// A reviewed plan selector only exists once a metric is published, so an admin may
			// opt in to every plan of one kind. Each data scope still needs its own grant.
			if family := planFamily(action, s); family != "" && set[family] && len(scopes) > 1 {
				seen["*"] = true
				continue
			}
			if !set[s] {
				return false
			}
			for _, prefix := range def.exact {
				if prefix == "*" || strings.HasPrefix(s, prefix) {
					seen[prefix] = true
				}
			}
		}
		return len(seen) == len(def.exact)
	}
	for _, g := range granted {
		if g == WorkbenchTenantWide {
			return true
		}
	}
	families := map[string]bool{}
	for _, s := range scopes {
		if selectorCovered(granted, s) {
			families[selectorFamily(s)] = true
		}
	}
	if len(families) == 0 {
		return false
	}
	for _, s := range scopes {
		if !families[selectorFamily(s)] || selectorCovered(granted, s) {
			continue
		}
		// A parent selector of a granted child (b2/metric/x beside b2/metric/x/version/2) is the same object.
		parent := false
		for _, g := range granted {
			if strings.HasPrefix(g, s+"/") {
				for _, other := range scopes {
					if selectorCovered([]string{g}, other) {
						parent = true
					}
				}
			}
		}
		if !parent {
			return false
		}
	}
	return true
}

func planFamily(action, s string) string {
	prefix := map[string]string{"c2.fact.read": "c2/plan/", "c2.result.read": "b2/metric/"}[action]
	if prefix != "" && strings.HasPrefix(s, prefix) && strings.Contains(s, "/version/") {
		return prefix + "*"
	}
	return ""
}

// WorkbenchDelegation is the short-lived identity the gateway hands to the trusted ABC host.
type WorkbenchDelegation struct {
	Principal Principal       `json:"principal"`
	Operation string          `json:"operation"`
	RequestID string          `json:"request_id"`
	Consent   string          `json:"consent,omitempty"`
	Intent    json.RawMessage `json:"intent,omitempty"`
	IssuedAt  int64           `json:"iat"`
	Expires   int64           `json:"expires"`
}

func workbenchMAC(key []byte, label, value string) []byte {
	derive := hmac.New(sha256.New, key)
	derive.Write([]byte("cognara-workbench/" + label))
	m := hmac.New(sha256.New, derive.Sum(nil))
	m.Write([]byte(value))
	return m.Sum(nil)
}

// WorkbenchConsent binds one confirmed A5 intent to the caller.
func WorkbenchConsent(key []byte, p Principal, intent []byte) string {
	bound, _ := json.Marshal([]string{p.TenantID, p.UserID, p.ApplicationID, string(intent)})
	return "g1." + base64.RawURLEncoding.EncodeToString(workbenchMAC(key, "consent", string(bound)))
}

func SignWorkbench(d WorkbenchDelegation, key []byte) string {
	if len(key) == 0 {
		return ""
	}
	now := time.Now()
	d.IssuedAt, d.Expires = now.Unix(), now.Add(5*time.Minute).Unix()
	d.Principal.IssuedAt, d.Principal.Expires = d.IssuedAt, d.Expires
	d.Principal.Purpose = "workbench"
	b, err := json.Marshal(d)
	if err != nil {
		return ""
	}
	v := base64.RawURLEncoding.EncodeToString(b)
	return "wb1-" + v + "." + base64.RawURLEncoding.EncodeToString(workbenchMAC(key, "delegation", v))
}

func VerifyWorkbench(token string, keys ...[]byte) (WorkbenchDelegation, error) {
	var d WorkbenchDelegation
	body, ok := strings.CutPrefix(token, "wb1-")
	parts := strings.Split(body, ".")
	if !ok || len(parts) != 2 {
		return d, errors.New("invalid workbench delegation")
	}
	sig, err := base64.RawURLEncoding.DecodeString(parts[1])
	if err != nil {
		return d, err
	}
	matched := false
	for _, key := range keys {
		if len(key) > 0 && hmac.Equal(sig, workbenchMAC(key, "delegation", parts[0])) {
			matched = true
		}
	}
	if !matched {
		return d, errors.New("invalid workbench delegation")
	}
	b, err := base64.RawURLEncoding.DecodeString(parts[0])
	if err != nil {
		return d, err
	}
	if err = json.Unmarshal(b, &d); err != nil {
		return d, err
	}
	if d.Expires <= time.Now().Unix() || d.Principal.TenantID == "" || d.Principal.UserID == "" {
		return WorkbenchDelegation{}, errors.New("expired workbench delegation")
	}
	return d, nil
}
