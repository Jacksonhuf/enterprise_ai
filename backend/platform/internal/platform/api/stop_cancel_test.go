package api_test

import (
	"encoding/json"
	"testing"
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
	if body["remote_cancel_status"] != "NO_OP_ALREADY_COMPLETED" && body["remote_cancel_status"] != "NOT_SUPPORTED" {
		t.Fatal(body)
	}
	if body["execution_id"] != msg.ExecutionID {
		t.Fatal(body)
	}
	if f.store.Read().Sessions[id].ActiveTurnID != "" {
		t.Fatal("active turn not cleared")
	}
}