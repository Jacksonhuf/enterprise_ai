package api_test

import (
	"os"
	"os/exec"
	"path/filepath"
	"strconv"
	"testing"
)

func TestDEEventRetryUsesCurrentCredentialAfterRestart(t *testing.T) {
	if os.Getenv("COGNARA_REQUIRE_FG_DE_TESTS") != "1" {
		t.Skip("real event credential retry")
	}
	for _, sqlite := range []bool{false, true} {
		t.Run(strconv.FormatBool(sqlite), func(t *testing.T) {
			f, _, restart := recoveryFixture(t, false, sqlite)
			data := t.TempDir()
			row := `{"outbox_id":"rotation-record","kind":"usage-events","headers":{"Authorization":"Bearer revoked-token","X-Delegation-Token":"legacy-delegation"},"event":{"event_id":"rotation-usage","occurred_at":"2026-11-26T00:00:00Z","producer":"E","tenant_id":"42","capability":"svc-1","count":1,"unit":"CALL"},"attempts":0,"next_at":0}`
			if err := os.WriteFile(filepath.Join(data, "fg_event_outbox.jsonl"), []byte(row+"\n"), 0600); err != nil {
				t.Fatal(err)
			}
			script := `
import os,pathlib
from app import config,fg_events as e
config.DATA_DIR=pathlib.Path(os.environ['TEST_ROTATION_DATA'])
rows=e._load_outbox()
if os.environ['TEST_ROTATION_PHASE']=='old':
    assert e.flush_event_outbox()==0
    saved=e._load_outbox()[0]
    assert saved['attempts']==1 and saved['headers']=={}
    text=e._outbox_path().read_text()
    assert 'revoked-token' not in text and 'legacy-delegation' not in text
else:
    assert rows[0]['event']['event_id']=='rotation-usage'
    rows[0]['next_at']=0 # test-only retry deadline advancement
    e._save_outbox(rows)
    assert e.flush_event_outbox()==1 and e._load_outbox()==[]
`
			run := func(phase, token string) {
				t.Helper()
				cmd := exec.Command("python3", "-c", script)
				cmd.Dir = filepath.Join(repoRoot(t), "ontoexec")
				cmd.Env = append(os.Environ(), "TEST_ROTATION_DATA="+data, "TEST_ROTATION_PHASE="+phase,
					"DE_FG_URL="+f.host.URL, "COGNARA_SERVICE_TOKEN="+token, "NO_PROXY=127.0.0.1,localhost")
				if out, err := cmd.CombinedOutput(); err != nil {
					t.Fatalf("sender %s: %v %s", phase, err, out)
				}
			}
			run("old", "revoked-token")
			if len(f.store.Read().Usage) != 0 {
				t.Fatal("revoked credential was accepted")
			}
			restart()
			run("fresh", f.client.ServiceToken)
			usage := f.store.Read().Usage
			if len(usage) != 1 || usage[0]["event_id"] != "rotation-usage" {
				t.Fatal("fresh credential did not deliver original event exactly once")
			}
		})
	}
}
