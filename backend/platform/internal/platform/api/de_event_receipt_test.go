package api_test

import (
	"bytes"
	"encoding/json"
	"io"
	"net/http"
	"net/http/httptest"
	"net/http/httputil"
	"net/url"
	"os"
	"os/exec"
	"path/filepath"
	"strconv"
	"sync/atomic"
	"testing"
)

func TestDEOutboxWrongReceiptRestartAndGDuplicate(t *testing.T) {
	if os.Getenv("COGNARA_REQUIRE_FG_DE_TESTS") != "1" {
		t.Skip("real Python/Go event integration")
	}
	for _, sqlite := range []bool{false, true} {
		for _, kind := range []string{"audit-events", "usage-events"} {
			t.Run(strconv.FormatBool(sqlite)+"/"+kind, func(t *testing.T) {
				f, _, restart := recoveryFixture(t, false, sqlite)
				target, _ := url.Parse(f.host.URL)
				proxy := httputil.NewSingleHostReverseProxy(target)
				var responses atomic.Int32
				statuses := make(chan string, 2)
				proxy.ModifyResponse = func(r *http.Response) error {
					original, err := io.ReadAll(r.Body)
					r.Body.Close()
					if err != nil {
						return err
					}
					var receipt map[string]any
					if err = json.Unmarshal(original, &receipt); err != nil {
						return err
					}
					status, _ := receipt["receipt_status"].(string)
					statuses <- status
					if responses.Add(1) == 1 {
						receipt["event_id"] = "wrong-event"
					}
					raw, _ := json.Marshal(receipt)
					r.Body = io.NopCloser(bytes.NewReader(raw))
					r.ContentLength = int64(len(raw))
					r.Header.Set("Content-Length", strconv.Itoa(len(raw)))
					return nil
				}
				host := httptest.NewServer(proxy)
				defer host.Close()
				data := t.TempDir()
				script := `
import os,pathlib
from app import config,fg_events as e
config.DATA_DIR=pathlib.Path(os.environ['TEST_RECEIPT_DATA'])
kind=os.environ['TEST_RECEIPT_KIND']
audit,usage=e.service_completion_events({'tenant_id':'42','actor_user_id':'demo-user','application_id':'channel-replenishment','turn_id':'receipt-turn'},'replenishment-gap','svc-receipt','exe-receipt')
if os.environ['TEST_RECEIPT_PHASE']=='first':
    e.enqueue_outbox(kind,{},audit if kind=='audit-events' else usage)
    assert e.flush_event_outbox()==0
    rows=e._load_outbox()
    assert len(rows)==1 and rows[0]['attempts']==1
else:
    rows=e._load_outbox()
    rows[0]['next_at']=0 # test-only advancement of retry eligibility
    e._save_outbox(rows)
    assert e.flush_event_outbox()==1
    assert e._load_outbox()==[]
`
				run := func(phase string) {
					t.Helper()
					cmd := exec.Command("python3", "-c", script)
					cmd.Dir = filepath.Join(repoRoot(t), "ontoexec")
					cmd.Env = append(os.Environ(), "DE_FG_URL="+host.URL, "COGNARA_SERVICE_TOKEN="+f.client.ServiceToken,
						"TEST_RECEIPT_DATA="+data, "TEST_RECEIPT_KIND="+kind, "TEST_RECEIPT_PHASE="+phase, "NO_PROXY=127.0.0.1,localhost")
					if out, err := cmd.CombinedOutput(); err != nil {
						t.Fatalf("sender %s: %v %s", phase, err, out)
					}
				}
				count := func() int {
					state := f.store.Read()
					if kind == "usage-events" {
						return len(state.Usage)
					}
					n := 0
					for _, event := range state.Audit {
						if event.ID == "audit-svc-receipt" {
							n++
						}
					}
					return n
				}
				run("first")
				if <-statuses != "ACCEPTED" || count() != 1 {
					t.Fatal("initial event not stored once")
				}
				restart() // Reopen the actual G store before a fresh sender process retries.
				run("retry")
				if <-statuses != "DUPLICATE" || count() != 1 || responses.Load() != 2 {
					t.Fatal("retry duplicated G data or did not confirm")
				}
			})
		}
	}
}
