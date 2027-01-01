package api

import "strings"

type workbenchGroup struct {
	Name, ABC, Prefix string
	Delegated, Keyed  bool
	Ops               [][3]string // path, operation id suffix, required action
}

var draftOps = [][3]string{
	{"/reference-candidates", "Candidates", "draft.reference"},
	{"/check", "Check", "draft.read"},
	{"/save", "Save", "@save"},
	{"/read", "Read", "@read"},
	{"/drafts", "Drafts", "draft.read"},
	{"/publish", "Publish", "draft.publish"},
	{"/versions", "Versions", "draft.formal.read"},
	{"/search", "Search", "draft.formal.read"},
}

func withDependencies() [][3]string {
	return append([][3]string{{"/dependencies", "Dependencies", "draft.reference"}}, draftOps...)
}

var workbenchGroups = []workbenchGroup{
	{"models", "/api/b1/workbench", "b1", false, true, [][3]string{
		{"/save", "Save", "@save"}, {"/drafts", "Drafts", "draft.read"}, {"/read", "Read", "draft.read"},
		{"/versions", "Versions", "b1.list_versions"}, {"/browse", "Browse", "b1.read"},
		{"/reference-candidates", "ReferenceCandidates", "draft.reference"},
		{"/validate-reference", "ValidateReference", "draft.reference"},
		{"/review", "Review", "b1.review"}, {"/publish", "Publish", "draft.publish"},
	}},
	{"terms", "/api/b2/workbench/terms", "term", false, true, [][3]string{
		{"/name-candidates", "Names", "draft.reference"}, {"/publish", "Publish", "draft.publish"},
		{"/search", "Search", "draft.formal.read"}, {"/versions", "Versions", "draft.formal.read"},
		{"/save", "Save", "@save"}, {"/read", "Read", "@read"}, {"/drafts", "Drafts", "draft.read"},
		{"/conflicts", "Conflicts", "b2.check_conflicts"},
	}},
	{"metrics", "/api/b2/workbench/metrics", "metric", true, true, draftOps},
	{"rules", "/api/b2/workbench/rules", "rule", true, true, withDependencies()},
	{"knowledge", "/api/b3/workbench/knowledge", "knowledge", true, true, withDependencies()},
	{"methods", "/api/b3/workbench/methods", "method", true, true, withDependencies()},
	{"resources", "/api/c1/workbench", "c1", true, false, [][3]string{
		{"/catalog", "Catalog", "c1.catalog"}, {"/sources/read", "Source", "c1.physical"},
		{"/sources/check", "Check", "c1.configure"}, {"/sources/save", "SaveSource", "c1.configure"},
		{"/sources/state", "State", "@state"}, {"/sources/tables", "Tables", "c1.tables"},
		{"/resources/read", "Resource", "c1.physical"}, {"/resources/save", "SaveResource", "c1.bind"},
		{"/resources/structure", "Structure", "c1.read"}, {"/resources/readiness", "Readiness", "c1.readiness"},
	}},
	{"mappings", "/api/a5/workbench", "a5", true, false, [][3]string{
		{"/catalog", "Catalog", "a5.catalog"}, {"/check", "Check", "a5.validate"}, {"/save", "Save", "@mapping"},
		{"/read", "Read", "a5.read"}, {"/verify", "Verify", "a5.read"}, {"/runtime", "Runtime", "c2.read"},
		{"/execute", "Execute", "@execute"}, {"/operation", "Operation", "@operation"}, {"/revoke", "Revoke", "a5.revoke"},
		{"/bindings/check", "Binding", "b2.source.read"}, {"/graph/inspect", "GraphInspect", "c1.graph.inspect"},
		{"/graph/read", "GraphRead", "c1.graph.read"}, {"/query", "Query", "c2.query"},
		{"/facts", "Facts", "c2.fact.read"}, {"/result", "Result", "c2.result.read"},
	}},
}

var workbenchWrites = map[string]bool{"/save": true, "/publish": true, "/review": true, "/sources/save": true,
	"/sources/state": true, "/resources/save": true, "/execute": true, "/revoke": true}

// Reads probe write actions to compute allowed_actions, so only these calls audit decisions.
var workbenchAuditedOps = map[string]bool{}

func init() {
	workbenchOperations = append(workbenchOperations, workbenchOperation{
		ID: "b1Discover", Path: "/models/discover", ABCPath: "/api/b1/model-discovery", Action: "b1.list_versions", Professional: true,
	})
	for _, g := range workbenchGroups {
		for _, op := range g.Ops {
			write := workbenchWrites[op[0]]
			workbenchOperations = append(workbenchOperations, workbenchOperation{
				ID: g.Prefix + op[1], Path: "/" + g.Name + op[0], ABCPath: g.ABC + op[0], Action: op[2],
				Write: write, Keyless: write && (!g.Keyed || strings.HasSuffix(op[0], "/review")),
				Delegated: g.Delegated, Professional: true, Mapping: g.Name == "mappings",
			})
		}
	}
	for _, op := range workbenchOperations {
		if op.Write || op.Action == "c2.query" || op.Action == "c2.fact.read" || op.Action == "c2.result.read" || op.Action == "c1.graph.read" {
			workbenchAuditedOps[op.ID] = true
		}
	}
}
