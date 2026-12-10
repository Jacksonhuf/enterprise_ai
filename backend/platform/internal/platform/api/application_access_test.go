package api_test

import (
	"bytes"
	"encoding/json"
	"errors"
	"fmt"
	"net/http"
	"strings"
	"testing"

	app "github.com/Tencent/WeKnora/internal/platform/applications"
	"github.com/Tencent/WeKnora/internal/platform/governance"
)

const (
	applicationActionUse     = "application.use"
	applicationActionEdit    = "application.edit"
	applicationActionPublish = "application.publish"
)

func formalApplicationFixture(t *testing.T) *fixture {
	t.Helper()
	f := setup(t)
	f.server.ResolveBrowserIdentity = func(r *http.Request) (governance.Principal, error) {
		identity := strings.TrimPrefix(r.Header.Get("Authorization"), "Bearer ")
		p := governance.Principal{
			TenantID: "42",
			UserID:   identity,
			Name:     identity,
			Role:     "user",
			Scope:    "east",
			Audience: "cognitive-business",
		}
		switch identity {
		case "host-admin":
			p.Role = "admin"
			p.Groups = []string{"all-users"}
		case "host-editor":
		case "host-publisher":
		case "host-viewer":
			p.Groups = []string{"all-users"}
		case "host-builder":
			p.Role = "engineer"
		case "host-outsider":
			p.TenantID = "43"
			p.Scope = "west"
		default:
			return governance.Principal{}, errors.New("unknown formal fixture identity")
		}
		return p, nil
	}
	return f
}

func addFormalSecondaryApplication(t *testing.T, f *fixture) app.App {
	t.Helper()
	if err := f.store.Update(func(st *app.State) error {
		secondary := st.Apps["channel-replenishment"]
		secondary.ID = "secondary-application"
		secondary.AgentID = "agent-secondary"
		secondary.OwnerID = "host-builder"
		secondary.Draft.Basic.Name = "另一个应用"
		secondary.Releases = []app.Release{}
		secondary.CurrentReleaseID = nil
		st.Apps[secondary.ID] = secondary
		return nil
	}); err != nil {
		t.Fatal(err)
	}
	return f.store.Read().Apps["secondary-application"]
}

func addApplicationGrant(t *testing.T, f *fixture, subjectID, resourceID, action string) string {
	return addApplicationGrantFor(t, f, "USER", subjectID, resourceID, action)
}

func addApplicationGrantFor(t *testing.T, f *fixture, subjectType, subjectID, resourceID, action string) string {
	return addApplicationGrantScoped(t, f, "42", "east", subjectType, subjectID, resourceID, action)
}

func addApplicationGrantScoped(t *testing.T, f *fixture, tenantID, scope, subjectType, subjectID, resourceID, action string) string {
	t.Helper()
	id := fmt.Sprintf("grant-%s-%s-%s-%s-%s-%s", tenantID, scope, subjectType, subjectID, resourceID, strings.TrimPrefix(action, "application."))
	if err := f.store.Update(func(st *app.State) error {
		st.Grants = append(st.Grants, app.Grant{
			ID:           id,
			TenantID:     tenantID,
			SubjectType:  subjectType,
			SubjectID:    subjectID,
			ResourceType: "APPLICATION",
			ResourceID:   resourceID,
			Action:       action,
			Scope:        scope,
			Active:       true,
		})
		return nil
	}); err != nil {
		t.Fatal(err)
	}
	return id
}

func internalAuthorizationDecision(t *testing.T, f *fixture, principal governance.Principal, kind, id, action string) map[string]any {
	t.Helper()
	body, err := json.Marshal(map[string]any{
		"action": action, "resource": map[string]string{"type": kind, "id": id},
		"context": map[string]string{"entrypoint": "APPLICATION_CONFIGURATION"},
	})
	if err != nil {
		t.Fatal(err)
	}
	req, err := http.NewRequest(http.MethodPost, f.host.URL+"/internal/v1/authorization/check", bytes.NewReader(body))
	if err != nil {
		t.Fatal(err)
	}
	req.Header.Set("Authorization", "Bearer "+f.server.ServiceToken)
	req.Header.Set("X-Delegation-Token", governance.Sign(principal, f.server.SigningKey))
	req.Header.Set("Content-Type", "application/json")
	resp, err := http.DefaultClient.Do(req)
	if err != nil {
		t.Fatal(err)
	}
	defer resp.Body.Close()
	if resp.StatusCode != http.StatusOK {
		t.Fatalf("authorization check status=%d", resp.StatusCode)
	}
	var decision map[string]any
	if err = json.NewDecoder(resp.Body).Decode(&decision); err != nil {
		t.Fatal(err)
	}
	return decision
}

func setApplicationGrantActive(t *testing.T, f *fixture, grantID string, active bool) {
	t.Helper()
	if err := f.store.Update(func(st *app.State) error {
		for i := range st.Grants {
			if st.Grants[i].ID == grantID {
				st.Grants[i].Active = active
				return nil
			}
		}
		return errors.New("grant not found")
	}); err != nil {
		t.Fatal(err)
	}
}

func applicationDraftPayload(t *testing.T, f *fixture, appID string) map[string]any {
	t.Helper()
	a := f.store.Read().Apps[appID]
	raw, err := json.Marshal(a.Draft)
	if err != nil {
		t.Fatal(err)
	}
	var payload map[string]any
	if err = json.Unmarshal(raw, &payload); err != nil {
		t.Fatal(err)
	}
	payload["expected_draft_revision"] = a.Revision
	return payload
}

func TestFormalApplicationActionsAreIndependentAndTenantScoped(t *testing.T) {
	f := formalApplicationFixture(t)
	primary := f.store.Read().Apps["channel-replenishment"]
	secondary := addFormalSecondaryApplication(t, f)
	editGrant := addApplicationGrant(t, f, "host-editor", primary.ID, applicationActionEdit)
	publishGrant := addApplicationGrant(t, f, "host-publisher", primary.ID, applicationActionPublish)
	groupEditGrant := addApplicationGrantFor(t, f, "GROUP", "all-users", secondary.ID, applicationActionEdit)

	for _, identity := range []string{"host-editor", "host-publisher"} {
		detail := decode(t, f.request(identity, "GET", "/api/v1/cognitive/apps/"+primary.ID, nil, 200))
		if detail["app_id"] != primary.ID {
			t.Fatalf("%s detail app_id=%v", identity, detail["app_id"])
		}
		managed := decode(t, f.request(identity, "GET", "/api/v1/cognitive/apps?purpose=MANAGE", nil, 200))
		items := managed["items"].([]any)
		if len(items) != 1 || items[0].(map[string]any)["app_id"] != primary.ID {
			t.Fatalf("%s managed items=%v", identity, items)
		}
	}

	// A build role alone is not an application authority in formal mode.
	f.request("host-builder", "GET", "/api/v1/cognitive/apps/"+primary.ID, nil, 403)
	f.request("host-builder", "PUT", "/api/v1/cognitive/apps/"+primary.ID, applicationDraftPayload(t, f, primary.ID), 403)
	f.request("host-builder", "POST", "/api/v1/cognitive/apps/"+primary.ID+"/release-checks", map[string]any{"expected_draft_revision": primary.Revision}, 403)
	denied := decode(t, f.request("host-builder", "GET", "/api/v1/cognitive/apps?purpose=MANAGE", nil, 403))
	if denied["error"].(map[string]any)["code"] != "AUTHORIZATION_DENIED" {
		t.Fatalf("ungranted builder manage denial=%v", denied)
	}

	saved := decode(t, f.request("host-editor", "PUT", "/api/v1/cognitive/apps/"+primary.ID, applicationDraftPayload(t, f, primary.ID), 200))
	revision := saved["draft_revision"].(string)
	f.request("host-editor", "POST", "/api/v1/cognitive/apps/"+primary.ID+"/release-checks", map[string]any{"expected_draft_revision": revision}, 403)
	f.request("host-editor", "POST", "/api/v1/cognitive/apps/"+primary.ID+"/releases", map[string]any{
		"check_id": "not-reached", "expected_draft_revision": revision, "expected_current_release_id": primary.CurrentReleaseID,
	}, 403)

	// Publish-only can inspect and publish the current draft, but cannot edit it.
	f.request("host-publisher", "PUT", "/api/v1/cognitive/apps/"+primary.ID, applicationDraftPayload(t, f, primary.ID), 403)
	check := decode(t, f.request("host-publisher", "POST", "/api/v1/cognitive/apps/"+primary.ID+"/release-checks", map[string]any{"expected_draft_revision": revision}, 200))
	if check["status"] != "PASS" {
		t.Fatalf("publish-only release check=%v", check)
	}
	released := decode(t, f.request("host-publisher", "POST", "/api/v1/cognitive/apps/"+primary.ID+"/releases", map[string]any{
		"check_id": check["check_id"], "expected_draft_revision": revision,
		"expected_current_release_id": primary.CurrentReleaseID, "release_note": "publish-only",
	}, 200))
	if released["app_id"] != primary.ID {
		t.Fatalf("publish-only release=%v", released)
	}

	// Use remains an independent published-application entitlement.
	f.request("host-viewer", "GET", "/api/v1/cognitive/apps/"+primary.ID, nil, 403)
	f.request("host-viewer", "POST", "/api/v1/cognitive/apps/"+primary.ID+"/sessions", map[string]any{"title": "use-only"}, 200)
	catalog := decode(t, f.request("host-viewer", "GET", "/api/v1/cognitive/apps?purpose=USE", nil, 200))
	if len(catalog["items"].([]any)) == 0 {
		t.Fatal("published application disappeared from the use catalog")
	}

	// A grant is scoped to one application, not the tenant.
	f.request("host-editor", "GET", "/api/v1/cognitive/apps/"+secondary.ID, nil, 403)
	f.request("host-editor", "PUT", "/api/v1/cognitive/apps/"+secondary.ID, applicationDraftPayload(t, f, secondary.ID), 403)
	f.request("host-outsider", "GET", "/api/v1/cognitive/apps/"+primary.ID, nil, 404)
	f.request("host-outsider", "PUT", "/api/v1/cognitive/apps/"+primary.ID, applicationDraftPayload(t, f, primary.ID), 404)

	// External G1 checks use the same independent application actions.
	editor := governance.Principal{TenantID: "42", UserID: "host-editor", Role: "user", Scope: "east"}
	publisher := governance.Principal{TenantID: "42", UserID: "host-publisher", Role: "user", Scope: "east"}
	viewer := governance.Principal{TenantID: "42", UserID: "host-viewer", Role: "user", Scope: "east", Groups: []string{"all-users"}}
	if !f.server.CanResource(editor, "APPLICATION", primary.ID, applicationActionEdit) ||
		f.server.CanResource(editor, "APPLICATION", primary.ID, applicationActionPublish) {
		t.Fatal("edit grant was not independently enforced by G1")
	}
	if !f.server.CanResource(publisher, "APPLICATION", primary.ID, applicationActionPublish) {
		t.Fatal("publish grant was not enforced by G1")
	}
	if !f.server.CanResource(viewer, "APPLICATION", primary.ID, applicationActionUse) ||
		f.server.CanResource(viewer, "APPLICATION", primary.ID, applicationActionEdit) {
		t.Fatal("use entitlement was coupled to management actions")
	}
	f.request("host-viewer", "GET", "/api/v1/cognitive/apps/"+secondary.ID, nil, 200)
	f.request("host-viewer", "PUT", "/api/v1/cognitive/apps/"+secondary.ID, applicationDraftPayload(t, f, secondary.ID), 200)

	// Revocation takes effect on the next read/write request.
	setApplicationGrantActive(t, f, publishGrant, false)
	f.request("host-publisher", "GET", "/api/v1/cognitive/apps/"+primary.ID, nil, 403)
	f.request("host-publisher", "POST", "/api/v1/cognitive/apps/"+primary.ID+"/release-checks", map[string]any{"expected_draft_revision": revision}, 403)
	setApplicationGrantActive(t, f, editGrant, false)
	f.request("host-editor", "PUT", "/api/v1/cognitive/apps/"+primary.ID, applicationDraftPayload(t, f, primary.ID), 403)

	if f.server.CanResource(publisher, "APPLICATION", primary.ID, applicationActionPublish) {
		t.Fatal("revoked publish grant remained effective")
	}
	if f.server.CanResource(editor, "APPLICATION", primary.ID, applicationActionEdit) {
		t.Fatal("revoked edit grant remained effective")
	}
	setApplicationGrantActive(t, f, groupEditGrant, false)
	f.request("host-viewer", "PUT", "/api/v1/cognitive/apps/"+secondary.ID, applicationDraftPayload(t, f, secondary.ID), 403)
}

func TestApplicationGrantMutationSupportsEditAndPublishActions(t *testing.T) {
	f := setup(t)
	for _, action := range []string{applicationActionEdit, applicationActionPublish} {
		grant := decode(t, f.request("demo-admin", "POST", grantPath, grantPayload("USER", "demo-user", "APPLICATION", "channel-replenishment", action), 200))
		if grant["action"] != action || grant["active"] != true {
			t.Fatalf("grant action=%s response=%v", action, grant)
		}
	}
	saved := decode(t, f.request("demo-user", "PUT", "/api/v1/cognitive/apps/channel-replenishment", applicationDraftPayload(t, f, "channel-replenishment"), 200))
	f.request("demo-engineer", "POST", "/api/v1/cognitive/apps/channel-replenishment/release-checks", map[string]any{
		"expected_draft_revision": saved["draft_revision"],
	}, 403)
	f.request("demo-admin", "POST", grantPath, grantPayload("USER", "demo-user", "APPLICATION", "channel-replenishment", "application.delete"), 400)
}

func TestFormalAdminDiscoversUngrantedApplicationsWithoutManagementAuthority(t *testing.T) {
	f := formalApplicationFixture(t)
	secondary := addFormalSecondaryApplication(t, f)
	managed := decode(t, f.request("host-admin", "GET", "/api/v1/cognitive/apps?purpose=MANAGE&limit=100", nil, 200))
	seen := map[string]bool{}
	discovered := map[string]map[string]any{}
	for _, raw := range managed["items"].([]any) {
		item := raw.(map[string]any)
		id := item["app_id"].(string)
		seen[id] = true
		discovered[id] = item
	}
	if !seen["channel-replenishment"] || !seen[secondary.ID] {
		t.Fatalf("admin discovery missing applications: %v", seen)
	}
	secondaryView := discovered[secondary.ID]
	if secondaryView["draft_revision"] != "" || secondaryView["releases"] != nil ||
		secondaryView["draft"].(map[string]any)["model_prompt"].(map[string]any)["prompt"] != "" {
		t.Fatalf("admin discovery exposed management configuration: %v", secondaryView)
	}
	f.request("host-admin", "GET", "/api/v1/cognitive/apps/"+secondary.ID, nil, 403)
	f.request("host-admin", "PUT", "/api/v1/cognitive/apps/"+secondary.ID, applicationDraftPayload(t, f, secondary.ID), 403)
}

func TestApplicationConfigurationAndAuthorizationScopeUseExplicitGrant(t *testing.T) {
	f := formalApplicationFixture(t)
	if err := f.store.Update(func(st *app.State) error {
		tenantApp := st.Apps["channel-replenishment"]
		tenantApp.ID = "west-application"
		tenantApp.AgentID = "agent-west"
		tenantApp.TenantID = "43"
		tenantApp.OwnerID = "west-publisher"
		tenantApp.Releases = []app.Release{}
		tenantApp.CurrentReleaseID = nil
		st.Apps[tenantApp.ID] = tenantApp
		return nil
	}); err != nil {
		t.Fatal(err)
	}
	addApplicationGrantScoped(t, f, "43", "west", "USER", "west-publisher", "west-application", applicationActionPublish)
	publisher := governance.Principal{
		TenantID: "43", UserID: "west-publisher", Role: "user", Scope: "west",
		ApplicationID: "west-application", Audience: "cognitive-business", Purpose: "application_configuration",
	}
	for _, tc := range []struct{ kind, id, action string }{
		{"APPLICATION", "west-application", applicationActionPublish},
		{"ASSET", "inventory-policy", "asset.context.read"},
		{"SERVICE", "replenishment-gap", "reference.validate"},
	} {
		decision := internalAuthorizationDecision(t, f, publisher, tc.kind, tc.id, tc.action)
		if decision["decision"] != "ALLOW" {
			t.Fatalf("%s %s/%s denied: %v", tc.action, tc.kind, tc.id, decision)
		}
		scopes := decision["scope_constraints"].([]any)
		if len(scopes) != 1 || scopes[0].(map[string]any)["scope_ref"] != "scope-west-43" {
			t.Fatalf("%s %s/%s scope=%v", tc.action, tc.kind, tc.id, scopes)
		}
	}
	for _, tc := range []struct{ kind, id, action string }{
		{"ASSET", "unreferenced-asset", "asset.context.read"},
		{"SERVICE", "unreferenced-service", "reference.validate"},
	} {
		decision := internalAuthorizationDecision(t, f, publisher, tc.kind, tc.id, tc.action)
		if decision["decision"] != "DENY" {
			t.Fatalf("unreferenced %s %s should be denied: %v", tc.kind, tc.id, decision)
		}
	}
	f.request("host-outsider", "GET", "/api/v1/cognitive/apps/west-application", nil, 403)
}
