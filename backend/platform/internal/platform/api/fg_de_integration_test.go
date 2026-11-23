package api_test

import (
	"bytes"
	"encoding/json"
	"fmt"
	"io"
	"net"
	"net/http"
	"net/http/httptest"
	"os"
	"os/exec"
	"path/filepath"
	"runtime"
	"strings"
	"testing"
	"time"

	api "github.com/Tencent/WeKnora/internal/platform/api"
	app "github.com/Tencent/WeKnora/internal/platform/applications"
	"github.com/Tencent/WeKnora/internal/platform/connectors/cognitive"
)

func repoRoot(t *testing.T) string {
	t.Helper()
	_, file, _, ok := runtime.Caller(0)
	if !ok {
		t.Fatal("runtime.Caller")
	}
	root := filepath.Clean(filepath.Join(filepath.Dir(file), "..", "..", "..", "..", ".."))
	if _, err := os.Stat(filepath.Join(root, "ontoexec", "app", "fg_api.py")); err != nil {
		t.Fatalf("ontoexec not found at %s: %v", root, err)
	}
	return root
}

func freeTCPPort(t *testing.T) int {
	t.Helper()
	l, err := net.Listen("tcp", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	port := l.Addr().(*net.TCPAddr).Port
	l.Close()
	return port
}

func startFgAPI(t *testing.T, token string, fgBase string, dataDir string) (deURL string, stop func()) {
	t.Helper()
	root := repoRoot(t)
	port := freeTCPPort(t)
	cmd := exec.Command("python3", "-m", "uvicorn", "app.fg_api:app", "--host", "127.0.0.1", fmt.Sprintf("--port=%d", port))
	cmd.Dir = filepath.Join(root, "ontoexec")
	cmd.Env = append(os.Environ(),
		"COGNARA_SERVICE_TOKEN="+token,
		"DE_FG_URL="+strings.TrimRight(fgBase, "/"),
		"DE_DATA_DIR="+dataDir,
		"DE_FG_DOWNSTREAM=rules",
	)
	if err := cmd.Start(); err != nil {
		t.Fatal(err)
	}
	deURL = fmt.Sprintf("http://127.0.0.1:%d", port)
	deadline := time.Now().Add(30 * time.Second)
	for time.Now().Before(deadline) {
		resp, err := http.Get(deURL + "/healthz")
		if err == nil {
			resp.Body.Close()
			if resp.StatusCode == 200 {
				break
			}
		}
		if cmd.ProcessState != nil && cmd.ProcessState.Exited() {
			t.Fatal("fg_api exited before health")
		}
		time.Sleep(200 * time.Millisecond)
	}
	return deURL, func() {
		if cmd.Process != nil {
			_ = cmd.Process.Kill()
			_, _ = cmd.Process.Wait()
		}
	}
}

func setupDE(t *testing.T) *fixture {
	t.Helper()
	if os.Getenv("COGNARA_REQUIRE_FG_DE_TESTS") != "1" {
		t.Skip("D/E integration gated; set COGNARA_REQUIRE_FG_DE_TESTS=1")
	}
	if _, err := exec.LookPath("python3"); err != nil {
		t.Skip("python3 required for D/E integration")
	}
	st, e := app.Open(filepath.Join(t.TempDir(), "state.json"))
	if e != nil {
		t.Fatal(e)
	}
	token := "fg-de-integration-token"
	key := []byte("test-key-not-production")
	c := &cognitive.Client{ServiceToken: token, SigningKey: key}
	s := &api.Server{Store: st, Client: c, ServiceToken: token, SigningKey: key}
	h := httptest.NewServer(capture(s.Handler()))
	dataDir := t.TempDir()
	deURL, stopDE := startFgAPI(t, token, h.URL, dataDir)
	c.BaseURL = deURL
	t.Cleanup(func() {
		stopDE()
		h.Close()
	})
	return &fixture{t, st, h, c, s}
}

func runSO1002Chain(t *testing.T, f *fixture) {
	t.Helper()
	a := f.store.Read().Apps["channel-replenishment"]
	check := decode(t, f.request("demo-engineer", "POST", "/api/v1/cognitive/apps/"+a.ID+"/release-checks", map[string]any{"expected_draft_revision": a.Revision}, 200))
	if check["status"] != "PASS" {
		t.Fatal(check)
	}
	id := f.session()
	out := f.request("demo-user", "POST", "/api/v1/agent-chat/"+id, map[string]string{"query": "SO1002需求增加到350后，有多少物料缺口？"}, 200)
	if !bytes.Contains(out, []byte("276.6")) || !bytes.Contains(out, []byte("336.6")) {
		t.Fatalf("unexpected D/E business result: %s", out)
	}
	msgs := decode(t, f.request("demo-user", "GET", "/api/v1/messages/"+id+"/load?limit=200", nil, 200))["data"].([]any)
	if len(msgs) != 2 {
		t.Fatal(msgs)
	}
	answer := msgs[1].(map[string]any)
	eid := answer["execution_id"].(string)
	if eid == "" {
		t.Fatal("missing execution_id from D/E chain")
	}
	mid := answer["id"].(string)
	evidence := "/api/v1/cognitive/evidence/" + eid + "?session_id=" + id + "&message_id=" + mid
	f.request("demo-user", "GET", evidence, nil, 200)
}

func TestFGDESO1002ReleaseChatEvidenceChain(t *testing.T) {
	runSO1002Chain(t, setupDE(t))
}

func TestFGDEUnsignedInternalDenied(t *testing.T) {
	f := setupDE(t)
	body, _ := json.Marshal(map[string]any{})
	resp, err := http.Post(f.client.BaseURL+"/internal/v1/assets/discover", "application/json", bytes.NewReader(body))
	if err != nil {
		t.Fatal(err)
	}
	defer resp.Body.Close()
	if resp.StatusCode < 400 {
		b, _ := io.ReadAll(resp.Body)
		t.Fatalf("unsigned discover should fail: %d %s", resp.StatusCode, b)
	}
}

func TestFGDERevocationAndIsolation(t *testing.T) {
	f := setupDE(t)
	id := f.session()
	path := "/api/v1/agent-chat/" + id
	out := f.request("demo-user", "POST", path, map[string]string{"query": "SO1002需求增加到350后，有多少物料缺口？"}, 200)
	if !bytes.Contains(out, []byte("276.6")) {
		t.Fatal(string(out))
	}
	msgs := decode(t, f.request("demo-user", "GET", "/api/v1/messages/"+id+"/load?limit=200", nil, 200))["data"].([]any)
	answer := msgs[1].(map[string]any)
	evidence := "/api/v1/cognitive/evidence/" + answer["execution_id"].(string) + "?session_id=" + id + "&message_id=" + answer["id"].(string)
	f.request("demo-outsider", "GET", evidence, nil, 404)
	var gid string
	for _, g := range f.store.Read().Grants {
		if g.Action == "service.invoke" && g.ResourceID == "replenishment-gap" {
			gid = g.ID
		}
	}
	f.request("demo-admin", "DELETE", "/api/v1/cognitive/governance/grants/"+gid, nil, 200)
	f.request("demo-user", "POST", path, map[string]string{"query": "SO1002需求增加到350"}, 403)
	f.request("demo-user", "GET", evidence, nil, 403)
	if len(f.store.Read().Sessions[id].Messages) != 2 {
		t.Fatal("denied turn must not append assistant output")
	}
}

func TestFGDEInvalidOrderSkipsCalculation(t *testing.T) {
	f := setupDE(t)
	id := f.session()
	f.request("demo-user", "POST", "/api/v1/agent-chat/"+id, map[string]string{"query": "SO1002需求增加到350"}, 200)
	out := f.request("demo-user", "POST", "/api/v1/agent-chat/"+id, map[string]string{"query": "需求改为0"}, 200)
	if bytes.Contains(out, []byte("276.6")) || !bytes.Contains(out, []byte("未执行计算")) {
		t.Fatal(string(out))
	}
}

func TestFGDEContractCaptureCoverage(t *testing.T) {
	if os.Getenv("COGNARA_REQUIRE_FG_DE_TESTS") != "1" {
		t.Skip("D/E integration gated")
	}
	capture := filepath.Join(t.TempDir(), "de-contract.jsonl")
	t.Setenv("COGNARA_CONTRACT_CAPTURE", capture)
	runSO1002Chain(t, setupDE(t))
	root := repoRoot(t)
	cmd := exec.Command("python3", filepath.Join(root, "scripts", "validate-fg-de-contract-coverage.py"), capture)
	cmd.Dir = root
	out, err := cmd.CombinedOutput()
	if err != nil {
		t.Fatalf("%s\n%s", err, out)
	}
	t.Log(string(out))
}