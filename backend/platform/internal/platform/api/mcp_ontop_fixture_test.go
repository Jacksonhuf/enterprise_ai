package api_test

import (
	"bytes"
	"crypto/rand"
	"encoding/base64"
	"encoding/json"
	"net/http/httptest"
	"os"
	"os/exec"
	"path/filepath"
	"testing"

	"github.com/Tencent/WeKnora/internal/platform/api"
	app "github.com/Tencent/WeKnora/internal/platform/applications"
	"github.com/Tencent/WeKnora/internal/platform/governance"
)

func TestMCPWithLiveFGAndOntopFixture(t *testing.T) {
	if os.Getenv("COGNARA_REQUIRE_DISPOSABLE_ONTOP") != "1" {
		t.Skip("requires disposable Linux MySQL and Ontop")
	}
	store, err := app.Open(filepath.Join(t.TempDir(), "fg-state.json"))
	if err != nil {
		t.Fatal(err)
	}
	defer store.Close()
	if err := store.Update(func(s *app.State) error {
		a := s.Apps["channel-replenishment"]
		a.Releases[0].Config.CapabilityRefs.ServiceRefs[0].Version = "v1.2"
		s.Apps[a.ID] = a
		return nil
	}); err != nil {
		t.Fatal(err)
	}
	secret := func() string {
		var key [32]byte
		if _, err := rand.Read(key[:]); err != nil {
			t.Fatal(err)
		}
		return base64.RawURLEncoding.EncodeToString(key[:])
	}
	key, token := []byte(secret()), secret()
	srv := httptest.NewServer((&api.Server{Store: store, AllowDemoIdentities: true, ServiceToken: token, SigningKey: key}).Handler())
	defer srv.Close()
	p, err := governance.DemoIdentity("demo-user")
	if err != nil {
		t.Fatal(err)
	}
	p.ApplicationID, p.ReleaseID, p.TurnID = "channel-replenishment", "release-seed-1", "mcp-disposable-ontop"
	p.Purpose = "application_turn"
	turn := governance.Sign(p, key)
	p.Purpose = "evidence_read"
	proof := governance.Sign(p, key)
	b, err := json.Marshal(map[string]string{"url": srv.URL, "token": token, "delegation": turn,
		"evidence_delegation": proof, "release": p.ReleaseID, "turn": p.TurnID})
	if err != nil {
		t.Fatal(err)
	}
	root := repoRoot(t)
	cmd := exec.Command("python3", filepath.Join(root, "deployment/local/smoke_linux_c2_fixture.py"),
		"--run-disposable-fixture", "--live-fg-replenishment")
	cmd.Dir = filepath.Join(root, "modules/ontologymodel")
	cmd.Env = append(os.Environ(), "PYTHONPATH=backend/src:.")
	cmd.Stdin = bytes.NewReader(b)
	if out, err := cmd.CombinedOutput(); err != nil {
		t.Fatalf("disposable MCP chain: %v\n%s", err, out)
	} else {
		t.Log(string(out))
	}
}
