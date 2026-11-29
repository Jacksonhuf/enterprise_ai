package api_test

import (
	"fmt"
	"net/http"
	"net/http/httptest"
	"sync"
	"testing"

	app "github.com/Tencent/WeKnora/internal/platform/applications"
)

func TestStopProjectsRemoteCancelResponseMatrix(t *testing.T) {
	cases := []struct {
		name   string
		body   string
		status int
		want   string
	}{
		{"accepted", `{"status":"ACCEPTED"}`, 200, "ACCEPTED"},
		{"canceled", `{"status":"CANCELED"}`, 200, "CANCELED"},
		{"already_terminal", `{"status":"ALREADY_TERMINAL"}`, 200, "ALREADY_TERMINAL"},
		{"not_supported", `{"status":"NOT_SUPPORTED"}`, 200, "NOT_SUPPORTED"},
		{"legacy_status_is_not_upgraded", `{"status":"CANCEL_ACCEPTED"}`, 200, "UNKNOWN"},
		{"malformed_is_unknown", `{`, 200, "UNKNOWN"},
	}
	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			f := setup(t)
			id := f.session()
			if err := f.store.Update(func(st *app.State) error {
				session := st.Sessions[id]
				session.ActiveTurnID = "turn-cancel"
				session.Messages = []app.Message{{
					ID:          "assistant-cancel",
					SessionID:   id,
					Role:        "assistant",
					Content:     "completed",
					ExecutionID: "exec-cancel",
					TurnID:      "turn-cancel",
					ReleaseID:   "release-seed-1",
					Completed:   true,
				}}
				st.Sessions[id] = session
				return nil
			}); err != nil {
				t.Fatal(err)
			}
			de := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
				if r.Method != http.MethodPost || r.URL.Path != "/internal/v1/executions/exec-cancel/cancel" {
					http.NotFound(w, r)
					return
				}
				w.Header().Set("Content-Type", "application/json")
				w.WriteHeader(tc.status)
				fmt.Fprint(w, tc.body)
			}))
			defer de.Close()
			f.client.BaseURL = de.URL
			body := decode(t, f.request(
				"demo-user",
				"POST",
				"/api/v1/sessions/"+id+"/stop",
				map[string]string{"message_id": "assistant-cancel"},
				200,
			))
			if body["remote_cancel_status"] != tc.want {
				t.Fatalf("remote_cancel_status=%v want %s", body["remote_cancel_status"], tc.want)
			}
			if body["execution_id"] != "exec-cancel" {
				t.Fatalf("execution_id=%v", body["execution_id"])
			}
			if body["turn_id"] != "turn-cancel" {
				t.Fatalf("turn_id=%v", body["turn_id"])
			}
		})
	}
}

func TestStopReportsUnreachableRemote(t *testing.T) {
	f := setup(t)
	id := f.session()
	if err := f.store.Update(func(st *app.State) error {
		session := st.Sessions[id]
		session.ActiveTurnID = "turn-unreachable"
		session.Messages = []app.Message{{
			ID:          "assistant-unreachable",
			SessionID:   id,
			Role:        "assistant",
			ExecutionID: "exec-unreachable",
			TurnID:      "turn-unreachable",
			ReleaseID:   "release-seed-1",
			Completed:   true,
		}}
		st.Sessions[id] = session
		return nil
	}); err != nil {
		t.Fatal(err)
	}
	f.client.BaseURL = fmt.Sprintf("http://127.0.0.1:%d", freeTCPPort(t))
	body := decode(t, f.request(
		"demo-user",
		"POST",
		"/api/v1/sessions/"+id+"/stop",
		map[string]string{"message_id": "assistant-unreachable"},
		200,
	))
	if body["remote_cancel_status"] != "UNREACHABLE" {
		t.Fatal(body)
	}
	if body["recovery_required"] != true {
		t.Fatalf("unreachable cancellation must preserve recovery state: %v", body)
	}
	if session := f.store.Read().Sessions[id]; session.ActiveTurnID != "turn-unreachable" {
		t.Fatalf("unreachable cancellation cleared the active turn: %+v", session)
	}
}

func TestRepeatedStopKeepsStableCancellationIdentity(t *testing.T) {
	f := setup(t)
	id := f.session()
	if err := f.store.Update(func(st *app.State) error {
		session := st.Sessions[id]
		session.ActiveTurnID = "turn-repeat-stop"
		session.PendingServiceTurn = &app.PendingServiceTurn{
			TurnID:             session.ActiveTurnID,
			ReleaseID:          "release-seed-1",
			IdempotencyKey:     "call-repeat-stop",
			ServiceID:          "replenishment-gap",
			AssistantMessageID: "assistant-repeat-stop",
		}
		session.Messages = []app.Message{{
			ID:          "assistant-repeat-stop",
			SessionID:   id,
			Role:        "assistant",
			ExecutionID: "exec-repeat-stop",
			TurnID:      "turn-repeat-stop",
			ReleaseID:   "release-seed-1",
		}}
		st.Sessions[id] = session
		return nil
	}); err != nil {
		t.Fatal(err)
	}

	var mu sync.Mutex
	var idempotencyKeys []string
	de := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.Method != http.MethodPost ||
			r.URL.Path != "/internal/v1/executions/exec-repeat-stop/cancel" {
			http.NotFound(w, r)
			return
		}
		mu.Lock()
		idempotencyKeys = append(idempotencyKeys, r.Header.Get("Idempotency-Key"))
		mu.Unlock()
		w.Header().Set("Content-Type", "application/json")
		fmt.Fprint(w, `{"status":"ALREADY_TERMINAL","cancel_request_id":"cancel_repeat","target_id":"exec-repeat-stop"}`)
	}))
	defer de.Close()
	f.client.BaseURL = de.URL

	for range 2 {
		body := decode(t, f.request(
			"demo-user",
			"POST",
			"/api/v1/sessions/"+id+"/stop",
			map[string]string{"message_id": "assistant-repeat-stop"},
			200,
		))
		if body["remote_cancel_status"] != "ALREADY_TERMINAL" ||
			body["remote_cancel_request_id"] != "cancel_repeat" ||
			body["remote_cancel_target_id"] != "exec-repeat-stop" ||
			body["recovery_required"] != true {
			t.Fatalf("unexpected repeated stop response: %v", body)
		}
	}
	mu.Lock()
	defer mu.Unlock()
	if len(idempotencyKeys) != 2 ||
		idempotencyKeys[0] == "" ||
		idempotencyKeys[0] != idempotencyKeys[1] {
		t.Fatalf("repeated stop changed cancellation identity: %v", idempotencyKeys)
	}
	session := f.store.Read().Sessions[id]
	if len(session.Messages) != 1 ||
		session.PendingServiceTurn == nil ||
		session.PendingServiceTurn.IdempotencyKey != "call-repeat-stop" {
		t.Fatalf("repeated stop changed recovery state: %+v", session)
	}
}
