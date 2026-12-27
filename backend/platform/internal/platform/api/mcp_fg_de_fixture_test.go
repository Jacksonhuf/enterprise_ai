package api_test

import (
	"bytes"
	"crypto/rand"
	"encoding/base64"
	"encoding/json"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"testing"
	"time"

	"github.com/Tencent/WeKnora/internal/platform/governance"
)

func TestMCPWithLiveFGDEFixture(t *testing.T) {
	f := setupDE(t) // Ephemeral listeners, signing material and state; ABC is a fixture.
	root := filepath.Join(repoRoot(t), "business-mcp")
	user, err := governance.DemoIdentity("demo-user")
	if err != nil {
		t.Fatal(err)
	}
	user.ApplicationID = "channel-replenishment"
	user.ReleaseID = "release-seed-1"
	user.TurnID = "mcp-fixture-turn"
	scope := func(p governance.Principal) map[string]any {
		var key [32]byte
		if _, err := rand.Read(key[:]); err != nil {
			t.Fatal(err)
		}
		delegations := map[string]string{}
		for _, purpose := range []string{"application_turn", "evidence_read"} {
			p.Purpose = purpose
			delegations[purpose] = governance.Sign(p, f.client.SigningKey)
		}
		return map[string]any{"de_url": f.client.BaseURL, "abc_url": f.server.ABCBaseURL,
			"service_token": f.client.ServiceToken, "client_token": base64.RawURLEncoding.EncodeToString(key[:]),
			"expires_at": time.Now().Add(90 * time.Second).Unix(), "release_id": p.ReleaseID, "turn_id": p.TurnID,
			"delegations": delegations, "tools": []string{"list_business_capabilities", "invoke_business_service", "get_execution_trace"},
			"service_refs": []map[string]string{{"service_id": "replenishment-gap", "version": "v1.1"}}}
	}
	run := func(broker map[string]any, mode, eid string) string {
		t.Helper()
		input, err := json.Marshal(map[string]any{"broker": broker, "mode": mode, "execution_id": eid})
		if err != nil {
			t.Fatal(err)
		}
		cmd := exec.Command("python3", "tools/smoke_fg_de_fixture.py")
		cmd.Dir = root
		cmd.Env = append(os.Environ(), "PYTHONPATH="+root)
		cmd.Stdin = bytes.NewReader(input)
		out, err := cmd.CombinedOutput()
		if err != nil {
			t.Fatalf("isolated MCP %s: %v: %s", mode, err, out)
		}
		return string(out)
	}
	broker := scope(user)
	_, eid, found := strings.Cut(run(broker, "positive", ""), "fixture execution: ")
	if !found || strings.TrimSpace(eid) == "" {
		t.Fatal("missing same-execution evidence")
	}
	eid = strings.TrimSpace(eid)
	outsider, _ := governance.DemoIdentity("demo-outsider")
	outsider.ApplicationID, outsider.ReleaseID, outsider.TurnID = user.ApplicationID, user.ReleaseID, user.TurnID
	run(scope(outsider), "other-tenant", eid)
	var grant string
	for _, g := range f.store.Read().Grants {
		if g.Action == "service.invoke" && g.ResourceID == "replenishment-gap" {
			grant = g.ID
		}
	}
	if grant == "" {
		t.Fatal("missing pre-existing fixture grant")
	}
	f.request("demo-admin", "DELETE", "/api/v1/cognitive/governance/grants/"+grant, nil, 200)
	run(broker, "revoked", eid) // Reuse the original signed delegations, not regenerated ones.
	t.Log("MCP stdio/broker → live F/G and D/E, synthetic replenishment, same-run evidence, tenant denial and revocation PASS")
}
