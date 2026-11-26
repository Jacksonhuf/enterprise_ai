package api_test

import (
	"bytes"
	"database/sql"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"sync/atomic"
	"testing"

	api "github.com/Tencent/WeKnora/internal/platform/api"
	app "github.com/Tencent/WeKnora/internal/platform/applications"
)

// A real SQLite trigger rejects only final messages, while allowing the durable prepared answer.
// No production fault-injection hook is required.
func preparedModelFixture(t *testing.T, realDE, disableTitle bool) (*fixture, *lostServiceResponse, *atomic.Int32, string, func()) {
	t.Helper()
	path := filepath.Join(t.TempDir(), "state.db")
	f, loss, restart := recoveryFixtureAt(t, realDE, true, path)
	loss.lose.Store(false)
	models := configureJournalModel(t, f)
	id := f.session()
	db, err := sql.Open("sqlite3", path)
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { db.Close() })
	if _, err = db.Exec(fmt.Sprintf(`CREATE TRIGGER reject_model_messages BEFORE UPDATE ON cognara_fg_state
WHEN json_array_length(json_extract(NEW.body, '$.sessions.%s.messages')) > 0
BEGIN SELECT RAISE(ABORT, 'injected final message failure'); END`, id)); err != nil {
		t.Fatal(err)
	}
	f.request("demo-user", "POST", "/api/v1/agent-chat/"+id, map[string]any{"query": "核查SO1002的两个需求量", "disable_title": disableTitle}, 503)
	saved := f.store.Read().Sessions[id]
	if saved.PendingToolTurn == nil || saved.PendingToolTurn.PreparedAnswer == nil || len(saved.Messages) != 0 {
		t.Fatal("completed model answer not retained before failed message transaction")
	}
	if _, err = db.Exec(`DROP TRIGGER reject_model_messages`); err != nil {
		t.Fatal(err)
	}
	return f, loss, models, id, restart
}

func TestPreparedModelAnswerRecoversWithoutCallingModelOrTools(t *testing.T) {
	for _, realDE := range []bool{false, true} {
		for _, disableTitle := range []bool{false, true} {
			t.Run(fmt.Sprintf("de=%t/title-disabled=%t", realDE, disableTitle), func(t *testing.T) {
				f, loss, models, id, restart := preparedModelFixture(t, realDE, disableTitle)
				saved := f.store.Read().Sessions[id]
				pending := saved.PendingToolTurn
				answer := *pending.PreparedAnswer
				if len(pending.Calls) != 2 || pending.DisableTitle != disableTitle {
					t.Fatal("missing full prepared turn")
				}
				for _, call := range pending.Calls {
					if call.State != "RESPONSE_RECEIVED" {
						t.Fatal("unconfirmed call prepared")
					}
				}
				modelCount, serviceCount, usage := models.Load(), loss.serviceCalls.Load(), len(f.store.Read().Usage)
				restart() // The reopened server deliberately has no model registry.
				view := f.request("demo-user", "GET", "/api/v1/sessions/"+id, nil, 200)
				if bytes.Contains(view, []byte("prepared_answer")) || bytes.Contains(view, []byte(answer.Content)) {
					t.Fatal("uncommitted model answer leaked")
				}
				path := "/api/v1/sessions/" + id + "/recover"
				f.request("demo-outsider", "POST", path, map[string]any{}, 404)
				f.request("demo-engineer", "POST", path, map[string]any{}, 404)
				f.request("demo-user", "POST", path, map[string]any{"prepared_answer": "forged"}, 400)
				f.request("demo-user", "POST", "/api/v1/agent-chat/"+id, map[string]string{"query": "重试"}, 409)
				out := decode(t, f.request("demo-user", "POST", path, map[string]any{}, 200))
				if out["state"] != "COMPLETED" || out["reasoning_resumed"] != false || out["message_id"] != answer.ID {
					t.Fatal(out)
				}
				current := f.store.Read().Sessions[id]
				if len(current.Messages) != 2 || current.Messages[0].ID != pending.UserMessage.ID || current.Messages[1].ID != answer.ID || current.Messages[1].Content != answer.Content || current.Messages[1].TurnID != pending.TurnID || current.PendingToolTurn != nil || current.ActiveTurnID != "" {
					t.Fatal("model turn not completed with original IDs")
				}
				if disableTitle && current.Title != saved.Title {
					t.Fatal("disabled title generation changed on recovery")
				}
				f.request("demo-user", "POST", path, map[string]any{}, 200)
				success := 0
				for _, ev := range f.store.Read().Audit {
					if ev.Action == "application.turn" && ev.Outcome == "success" {
						success++
					}
				}
				if success != 1 || models.Load() != modelCount || loss.serviceCalls.Load() != serviceCount || loss.lookupCalls.Load() != 0 || len(f.store.Read().Usage) != usage {
					t.Fatal("prepared recovery re-executed or duplicated events")
				}
			})
		}
	}
}

func TestPreparedModelAnswerChecksCurrentAuthorizationAndOriginalRelease(t *testing.T) {
	f, loss, models, id, restart := preparedModelFixture(t, false, false)
	restart()
	pending := f.store.Read().Sessions[id].PendingToolTurn
	if err := f.store.Update(func(st *app.State) error {
		a := st.Apps["channel-replenishment"]
		other := a.Releases[len(a.Releases)-1]
		other.ID = "new-current-release"
		other.Config.ModelPrompt.ModelID = "validation-only"
		a.Releases = append(a.Releases, other)
		a.CurrentReleaseID = &other.ID
		st.Apps[a.ID] = a
		for i, g := range st.Grants {
			if g.Action == "service.invoke" {
				st.Grants[i].Active = false
			}
		}
		return nil
	}); err != nil {
		t.Fatal(err)
	}
	path := "/api/v1/sessions/" + id + "/recover"
	f.request("demo-user", "POST", path, map[string]any{}, 403)
	if len(f.store.Read().Sessions[id].Messages) != 0 {
		t.Fatal("revoked prepared result committed")
	}
	if err := f.store.Update(func(st *app.State) error {
		for i, g := range st.Grants {
			if g.Action == "service.invoke" {
				st.Grants[i].Active = true
			}
		}
		return nil
	}); err != nil {
		t.Fatal(err)
	}
	f.request("demo-user", "POST", path, map[string]any{}, 200)
	if f.store.Read().Sessions[id].Messages[1].ReleaseID != pending.ReleaseID || models.Load() != 2 || loss.serviceCalls.Load() != 2 {
		t.Fatal("recovery switched release or reran model")
	}
}

func TestPreparedModelAnswerRejectsIncompleteBindings(t *testing.T) {
	for _, mode := range []string{"uncertain", "wrong_message", "wrong_turn", "missing_resources", "wrong_execution", "failed_result", "missing_release", "bad_digest"} {
		t.Run(mode, func(t *testing.T) {
			f, loss, _, id, _ := preparedModelFixture(t, false, false)
			if err := f.store.Update(func(st *app.State) error {
				v := st.Sessions[id]
				p := v.PendingToolTurn
				switch mode {
				case "uncertain":
					p.Calls[0].State = "UNCERTAIN"
				case "wrong_message":
					p.PreparedAnswer.ID = "forged"
				case "wrong_turn":
					p.PreparedAnswer.TurnID = "forged"
				case "missing_resources":
					p.PreparedAnswer.Resources = nil
				case "wrong_execution":
					p.PreparedAnswer.ExecutionID = "different-execution"
				case "failed_result":
					p.PreparedAnswer.Result = json.RawMessage(`{"status":"FAILED"}`)
				case "missing_release":
					a := st.Apps[v.AppID]
					a.Releases = nil
					st.Apps[v.AppID] = a
				case "bad_digest":
					p.Calls[0].RequestDigest = "bad"
				}
				st.Sessions[id] = v
				return nil
			}); err != nil {
				t.Fatal(err)
			}
			f.request("demo-user", "POST", "/api/v1/sessions/"+id+"/recover", map[string]any{}, 409)
			if len(f.store.Read().Sessions[id].Messages) != 0 || loss.lookupCalls.Load() != 0 || loss.serviceCalls.Load() != 2 {
				t.Fatal("invalid prepared answer accepted or replayed")
			}
		})
	}
}

func TestPreparedModelAnswerConcurrentRecoveryCommitsOnce(t *testing.T) {
	f, loss, _, id, restart := preparedModelFixture(t, false, false)
	restart()
	results := make(chan []byte, 2)
	for range 2 {
		go func() {
			req, _ := http.NewRequest("POST", f.host.URL+"/api/v1/sessions/"+id+"/recover", strings.NewReader("{}"))
			req.Header.Set("Authorization", "Bearer demo-user")
			req.Header.Set("Content-Type", "application/json")
			res, err := http.DefaultClient.Do(req)
			if err != nil {
				results <- []byte(err.Error())
				return
			}
			defer res.Body.Close()
			raw, _ := io.ReadAll(res.Body)
			if res.StatusCode != 200 && res.StatusCode != 409 {
				results <- []byte(fmt.Sprintf("unexpected status%d", res.StatusCode))
				return
			}
			results <- raw
		}()
	}
	completed := 0
	for range 2 {
		raw := <-results
		if !json.Valid(raw) {
			t.Fatalf("concurrent recovery failed: %s", raw)
		}
		if bytes.Contains(raw, []byte(`"state":"COMPLETED"`)) {
			completed++
		}
	}
	if completed != 1 || len(f.store.Read().Sessions[id].Messages) != 2 || loss.serviceCalls.Load() != 2 {
		t.Fatal("concurrent recovery did not commit exactly once")
	}
}

func TestPreparedAnswerCheckpointFailureCannotCommitOrReplay(t *testing.T) {
	path := filepath.Join(t.TempDir(), "state.db")
	f, loss, _ := recoveryFixtureAt(t, false, true, path)
	loss.lose.Store(false)
	models := configureJournalModel(t, f)
	id := f.session()
	db, err := sql.Open("sqlite3", path)
	if err != nil {
		t.Fatal(err)
	}
	defer db.Close()
	if _, err = db.Exec(fmt.Sprintf(`CREATE TRIGGER reject_prepared_answer BEFORE UPDATE ON cognara_fg_state
WHEN json_extract(NEW.body, '$.sessions.%s.pending_tool_turn.prepared_answer') IS NOT NULL
BEGIN SELECT RAISE(ABORT,'prepared checkpoint write failed'); END`, id)); err != nil {
		t.Fatal(err)
	}
	f.request("demo-user", "POST", "/api/v1/agent-chat/"+id, map[string]string{"query": "核查两个需求量"}, 503)
	v := f.store.Read().Sessions[id]
	if v.PendingToolTurn == nil || v.PendingToolTurn.PreparedAnswer != nil || v.ActiveTurnID == "" || len(v.Messages) != 0 {
		t.Fatal("failed checkpoint bypassed persistence or released turn")
	}
	// The saved tool boundary now permits a tool-free explanation; the same failing
	// prepared-answer write still prevents committing it or releasing the turn.
	f.request("demo-user", "POST", "/api/v1/sessions/"+id+"/recover", map[string]any{}, 503)
	f.request("demo-user", "POST", "/api/v1/agent-chat/"+id, map[string]string{"query": "重试"}, 409)
	if models.Load() != 3 || loss.serviceCalls.Load() != 2 {
		t.Fatal("failed prepared checkpoint caused replay")
	}
}

func TestPreparedModelAnswerJSONCheckpointRecovery(t *testing.T) {
	f, loss, models, id, _ := preparedModelFixture(t, false, false)
	state := f.store.Read()
	raw, err := json.Marshal(state)
	if err != nil {
		t.Fatal(err)
	}
	path := filepath.Join(t.TempDir(), "recovered-state.json")
	if err = os.WriteFile(path, raw, 0600); err != nil {
		t.Fatal(err)
	}
	store, err := app.Open(path)
	if err != nil {
		t.Fatal(err)
	}
	defer store.Close()
	server := &api.Server{AllowDemoIdentities: true, Store: store, Client: f.client, ServiceToken: f.client.ServiceToken, SigningKey: f.client.SigningKey}
	host := httptest.NewServer(server.Handler())
	defer host.Close()
	g := &fixture{t, store, host, f.client, server}
	g.request("demo-user", "POST", "/api/v1/sessions/"+id+"/recover", map[string]any{}, 200)
	if len(store.Read().Sessions[id].Messages) != 2 || models.Load() != 2 || loss.serviceCalls.Load() != 2 {
		t.Fatal("JSON prepared recovery replayed business or model")
	}
	if err = store.Close(); err != nil {
		t.Fatal(err)
	}
	reopened, err := app.Open(path)
	if err != nil {
		t.Fatal(err)
	}
	defer reopened.Close()
	if len(reopened.Read().Sessions[id].Messages) != 2 || reopened.Read().Sessions[id].PendingToolTurn != nil {
		t.Fatal("JSON final messages not durable")
	}
}
