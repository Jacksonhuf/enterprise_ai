package api_test

import (
	"io"
	"net"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"syscall"
	"testing"
	"time"

	app "github.com/Tencent/WeKnora/internal/platform/applications"
)

func TestPredispatchSIGKILLRecoveryWithRealDE(t *testing.T) {
	if os.Getenv("COGNARA_REQUIRE_FG_DE_TESTS") != "1" {
		t.Skip("real D/E process test")
	}
	t.Setenv("SSRF_WHITELIST", "127.0.0.1")
	t.Setenv("TEST_TURN_MODEL_KEY", "predispatch-test-only")
	for _, storage := range []string{"json", "sqlite"} {
		t.Run(storage, func(t *testing.T) {
			entered := make(chan struct{}, 4)
			provider := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
				_, _ = io.Copy(io.Discard, r.Body)
				entered <- struct{}{}
				<-r.Context().Done()
			}))
			defer provider.Close()
			t.Setenv("TEST_TURN_MODEL_URL", provider.URL)
			address := net.JoinHostPort("127.0.0.1", strconv.Itoa(freeTCPPort(t)))
			base := "http://" + address
			de, stopDE := startFgAPI(t, hardExitToken, base, t.TempDir(), "rules")
			t.Cleanup(stopDE)
			path := filepath.Join(t.TempDir(), "state")
			store, err := openHardExitStore(storage, path)
			if err != nil {
				t.Fatal(err)
			}
			if err = store.Update(func(st *app.State) error {
				a := st.Apps["channel-replenishment"]
				release, _ := app.Current(a)
				release.ID = "predispatch-release"
				release.Config.ModelPrompt.ModelID = "prepared-model"
				a.Releases = append(a.Releases, release)
				a.CurrentReleaseID = &release.ID
				st.Apps[a.ID] = a
				return nil
			}); err != nil {
				t.Fatal(err)
			}
			store.Close()
			child := startHardExitProcess(t, storage, path, address, de)
			id := decode(t, hardExitRequest(t, base, "demo-user", "POST", "/api/v1/cognitive/apps/channel-replenishment/sessions", map[string]any{}, 200))["session_id"].(string)
			done := make(chan struct{})
			go func() {
				defer close(done)
				req, _ := http.NewRequest("POST", base+"/api/v1/agent-chat/"+id, strings.NewReader(`{"query":"核查SO1002目标350"}`))
				req.Header.Set("Authorization", "Bearer demo-user")
				req.Header.Set("Content-Type", "application/json")
				res, _ := (&http.Client{Timeout: 15 * time.Second}).Do(req)
				if res != nil {
					res.Body.Close()
				}
			}()
			select {
			case <-entered:
			case <-time.After(10 * time.Second):
				t.Fatal("first model call did not start")
			}
			before := hardExitState(t, storage, path)
			v := before.Sessions[id]
			if v.ActiveTurnID == "" || v.PendingToolTurn != nil || v.PendingServiceTurn != nil {
				t.Fatal("invalid predispatch boundary")
			}
			child.stop(t)
			status, ok := child.cmd.ProcessState.Sys().(syscall.WaitStatus)
			if !ok || !status.Signaled() || status.Signal() != syscall.SIGKILL {
				t.Fatal("child did not exit by SIGKILL")
			}
			<-done
			waiting := startHardExitProcess(t, storage, path, address, de)
			hardExitRequest(t, base, "demo-user", "POST", "/api/v1/sessions/"+id+"/recover", map[string]any{}, 409)
			waiting.stop(t)
			expireChatLease(t, storage, path, id)
			startHardExitProcess(t, storage, path, address, de)
			out := decode(t, hardExitRequest(t, base, "demo-user", "POST", "/api/v1/sessions/"+id+"/recover", map[string]any{}, 200))
			if out["state"] != "ABANDONED_BEFORE_EXECUTION" || out["safe_to_resubmit_same_key"] != false {
				t.Fatal(out)
			}
			after := hardExitState(t, storage, path)
			v = after.Sessions[id]
			if v.ActiveTurnID != "" || v.RunLeaseID != "" || v.RunLeaseUntil != 0 || len(v.Messages) != 0 || len(after.Usage) != len(before.Usage) {
				t.Fatal("abandonment created business state")
			}
			for _, event := range after.Audit {
				if event.Action == "application.turn" && event.Outcome == "success" {
					t.Fatal("abandonment created a successful business turn")
				}
			}
			select {
			case <-entered:
				t.Fatal("recovery restarted model")
			default:
			}
		})
	}
}
