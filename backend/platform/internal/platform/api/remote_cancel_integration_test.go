package api_test

import (
	"fmt"
	"net/http"
	"net/http/httptest"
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
		})
	}
}

func TestStopReportsUnreachableRemote(t *testing.T) {
	f := setup(t)
	id := f.session()
	if err := f.store.Update(func(st *app.State) error {
		session := st.Sessions[id]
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
}
