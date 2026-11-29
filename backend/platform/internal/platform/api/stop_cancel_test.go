package api_test

import (
	"encoding/json"
	"testing"

	app "github.com/Tencent/WeKnora/internal/platform/applications"
)

func TestStopClearsActiveTurnAndReportsRemoteCancel(t *testing.T) {
	f := setupDE(t)
	id := f.session()
	// Start a slow chat so active turn is set; stop uses execution from completed message.
	f.request("demo-user", "POST", "/api/v1/agent-chat/"+id, map[string]string{"query": "SO1002需求增加到350"}, 200)
	sess := f.store.Read().Sessions[id]
	if len(sess.Messages) < 2 {
		t.Fatal("expected assistant message")
	}
	msg := sess.Messages[len(sess.Messages)-1]
	if msg.ExecutionID == "" {
		t.Fatal("expected execution id on assistant message")
	}
	raw := f.request("demo-user", "POST", "/api/v1/sessions/"+id+"/stop", map[string]string{"message_id": msg.ID}, 200)
	var body map[string]any
	if json.Unmarshal(raw, &body) != nil {
		t.Fatal(string(raw))
	}
	status, _ := body["remote_cancel_status"].(string)
	if status != "ALREADY_TERMINAL" && status != "NOT_SUPPORTED" && status != "ACCEPTED" {
		t.Fatal(body)
	}
	if body["execution_id"] != msg.ExecutionID {
		t.Fatal(body)
	}
	if f.store.Read().Sessions[id].ActiveTurnID != "" {
		t.Fatal("active turn not cleared")
	}
}

func TestStopInFlightWithoutExecutionIDIsExplicitlyNotSupported(t *testing.T) {
	f := setup(t)
	id := f.session()
	if err := f.store.Update(func(st *app.State) error {
		session := st.Sessions[id]
		session.ActiveTurnID = "turn-inflight"
		session.RunLeaseID = "lease-inflight"
		session.RunLeaseUntil = 9_999_999_999_999
		session.PendingServiceTurn = &app.PendingServiceTurn{
			TurnID:             session.ActiveTurnID,
			ReleaseID:          "release-seed-1",
			IdempotencyKey:     "call-inflight",
			RequestDigest:      "sha256:fixture",
			ServiceID:          "replenishment-gap",
			AssistantMessageID: "message-inflight",
			UserMessage:        app.Message{ID: "message-user", Role: "user", Content: "SO1002需求增加到350"},
		}
		st.Sessions[id] = session
		return nil
	}); err != nil {
		t.Fatal(err)
	}
	raw := f.request("demo-user", "POST", "/api/v1/sessions/"+id+"/stop", map[string]any{}, 200)
	body := decode(t, raw)
	if body["remote_cancel_status"] != "NOT_SUPPORTED" {
		t.Fatal(body)
	}
	if body["recovery_required"] != true || body["turn_id"] != "turn-inflight" {
		t.Fatal(body)
	}
}
