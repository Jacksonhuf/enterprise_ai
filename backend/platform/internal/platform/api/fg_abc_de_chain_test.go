package api_test

import (
	"context"
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"os"
	"os/exec"
	"path/filepath"
	"sync/atomic"
	"testing"

	"github.com/Tencent/WeKnora/internal/platform/governance"
)

// TestFGABCModeWithLiveDE checks A4 discover does not break SO1002 D/E delegation or contract capture.
func TestFGABCModeWithLiveDE(t *testing.T) {
	if os.Getenv("COGNARA_REQUIRE_FG_DE_TESTS") != "1" {
		t.Skip("D/E integration gated; set COGNARA_REQUIRE_FG_DE_TESTS=1")
	}
	a4 := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		switch r.URL.Path {
		case "/api/a4/assets":
			if got := r.URL.Query().Get("domain"); got != "supply" {
				t.Errorf("A4 domain = %q, want supply", got)
				w.WriteHeader(http.StatusBadRequest)
				return
			}
			_ = json.NewEncoder(w).Encode(map[string]any{
				"items": []map[string]any{{
					"asset_id": "abc-live-metric", "kind": "B1_MODEL", "name": "ABC联调指标",
					"status": "EFFECTIVE", "lifecycle_revision": 2,
				}},
				"next_after": nil,
			})
		case "/api/a4/assets/abc-live-metric/context":
			_ = json.NewEncoder(w).Encode(map[string]any{
				"level":     "EXECUTION_CONTEXT",
				"asset":     map[string]any{"asset_id": "abc-live-metric"},
				"execution": map[string]any{"status": "COMPATIBLE", "references": []any{}},
			})
		default:
			http.NotFound(w, r)
		}
	}))
	defer a4.Close()

	capture := filepath.Join(t.TempDir(), "abc-de-capture.jsonl")
	t.Setenv("COGNARA_CONTRACT_CAPTURE", capture)
	f := setupDE(t)
	f.server.CatalogMode = "abc"
	f.server.ABCBaseURL = a4.URL
	f.server.CatalogSource = "ABC_A4"

	discover := decode(t, f.request("demo-engineer", "GET", "/api/v1/cognitive/selectors/assets?limit=5&domain_ref=supply&query=abc-live-metric", nil, 200))
	if discover["catalog_source"] != "ABC_A4" {
		t.Fatal(discover)
	}
	items := discover["items"].([]any)
	if len(items) != 1 || items[0].(map[string]any)["asset_id"] != "abc-live-metric" {
		t.Fatal(discover)
	}
	ctx := decode(t, f.request("demo-engineer", "GET", "/api/v1/cognitive/selectors/assets/abc-live-metric/context?level=EXECUTION_CONTEXT", nil, 200))
	if ctx["execution_readiness"] != "READY" {
		t.Fatal(ctx)
	}

	runSO1002Chain(t, f)
	f.request("demo-engineer", "GET", "/api/v1/cognitive/selectors/services?query=补货&limit=1", nil, 200)
	p, _ := governance.DemoIdentity("demo-user")
	p.ApplicationID = "channel-replenishment"
	p.ReleaseID = "release-seed-1"
	p.TurnID = "abc-de-chain"
	p.Purpose = "application_turn"
	execBody := map[string]any{
		"capability_type": "BASIC_RULE",
		"target":          map[string]string{"asset_id": "chip-gap-metric"},
		"payload": map[string]any{
			"rule_ref": "rule.fg.so1002_replenishment",
			"inputs":   map[string]any{"order_id": "SO1002", "target_quantity": 350},
		},
		"correlation_context": map[string]string{
			"turn_id": p.TurnID, "application_release_id": p.ReleaseID, "assistant_message_id": "abc-chain-msg", "tool_call_id": "abc-chain-tool",
		},
	}
	if _, err := f.client.Do(context.Background(), p, "POST", "/internal/v1/executions", execBody, "abc-de-exec-key"); err != nil {
		t.Fatal(err)
	}
	f.server.CatalogMode = "bridge"
	f.request("demo-engineer", "GET", "/api/v1/cognitive/selectors/assets?limit=5", nil, 200)
	f.request("demo-engineer", "GET", "/api/v1/cognitive/selectors/assets/chip-gap-metric/context?level=STANDARD", nil, 200)
	runExtendedContractCapture(t, f)

	root := repoRoot(t)
	cmd := exec.Command("python3", filepath.Join(root, "scripts", "validate-fg-de-contract-coverage.py"), capture)
	cmd.Dir = root
	cmd.Env = append(os.Environ(), "COGNARA_REQUIRE_FG_DE_EXTENDED=1")
	out, err := cmd.CombinedOutput()
	if err != nil {
		t.Fatalf("%s\n%s", err, out)
	}
	t.Log(string(out))
}

func TestFGABCAssetPagesStayWithTheirCatalog(t *testing.T) {
	f := setupDE(t)
	var offline atomic.Bool
	var requests atomic.Int32
	a4 := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		requests.Add(1)
		if offline.Load() {
			w.WriteHeader(http.StatusServiceUnavailable)
			return
		}
		page := map[string]any{"items": []any{}, "next_after": nil}
		switch r.URL.Query().Get("after") {
		case "":
			page["next_after"] = "asset-1"
		case "asset-1":
		default:
			t.Errorf("unexpected A4 cursor: %s", r.URL)
			w.WriteHeader(http.StatusBadRequest)
			return
		}
		_ = json.NewEncoder(w).Encode(page)
	}))
	defer a4.Close()
	f.server.CatalogMode = "abc"
	f.server.ABCBaseURL = a4.URL
	const discover = "/api/v1/cognitive/selectors/assets?limit=1"
	first := decode(t, f.request("demo-engineer", "GET", discover, nil, 200))
	if first["next_cursor"] != "a4:asset-1" || first["catalog_source"] != "ABC_A4" {
		t.Fatal(first)
	}
	second := decode(t, f.request("demo-engineer", "GET", discover+"&cursor=a4:asset-1", nil, 200))
	if second["next_cursor"] != nil || second["catalog_source"] != "ABC_A4" {
		t.Fatal(second)
	}

	offline.Store(true)
	f.request("demo-engineer", "GET", discover+"&cursor=a4:asset-1", nil, 503)
	fallback := decode(t, f.request("demo-engineer", "GET", discover, nil, 200))
	if fallback["next_cursor"] != "de:1" || fallback["catalog_source"] == "ABC_A4" {
		t.Fatal(fallback)
	}
	offline.Store(false)
	before := requests.Load()
	last := decode(t, f.request("demo-engineer", "GET", discover+"&cursor=de:1", nil, 200))
	if last["next_cursor"] != nil || last["catalog_source"] != fallback["catalog_source"] ||
		len(last["items"].([]any)) != 1 || requests.Load() != before {
		t.Fatal(last)
	}
}
