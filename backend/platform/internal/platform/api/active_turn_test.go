package api_test

import (
	"testing"

	app "github.com/Tencent/WeKnora/internal/platform/applications"
)

func TestChatRejectsPersistedActiveTurn(t *testing.T) {
	f := setup(t)
	id := f.session()
	if err := f.store.UpdateOperationalContext(t.Context(), func(st *app.State) error {
		v := st.Sessions[id]
		v.ActiveTurnID = "turn-blocked"
		st.Sessions[id] = v
		return nil
	}); err != nil {
		t.Fatal(err)
	}
	f.request("demo-user", "POST", "/api/v1/agent-chat/"+id, map[string]string{"query": "SO1002需求增加到350"}, 409)
}

func TestChatClearsActiveTurnAfterTurn(t *testing.T) {
	f := setup(t)
	id := f.session()
	f.request("demo-user", "POST", "/api/v1/agent-chat/"+id, map[string]string{"query": "SO1002需求增加到350"}, 200)
	if f.store.Read().Sessions[id].ActiveTurnID != "" {
		t.Fatalf("active turn not cleared: %q", f.store.Read().Sessions[id].ActiveTurnID)
	}
}