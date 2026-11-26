package api_test

import (
	"testing"
	"time"

	app "github.com/Tencent/WeKnora/internal/platform/applications"
)

func TestPredispatchRecoveryConservativeJournalProof(t *testing.T) {
	for _, name := range []string{"legacy", "unknown_version", "malformed_id", "missing_expiry", "live", "tool_receipt", "service_receipt", "no_lease", "eligible"} {
		t.Run(name, func(t *testing.T) {
			f, loss, _ := recoveryFixture(t, false, true)
			id := f.session()
			if err := f.store.Update(func(st *app.State) error {
				v := st.Sessions[id]
				v.ActiveTurnID = "original-turn"
				v.RunLeaseID = app.ID("chat_journal_v1")
				v.RunLeaseUntil = time.Now().Add(-time.Second).UnixMilli()
				switch name {
				case "legacy":
					v.RunLeaseID = app.ID("chat_lease")
				case "unknown_version":
					v.RunLeaseID = app.ID("chat_journal_v2")
				case "malformed_id":
					v.RunLeaseID = "chat_journal_v1_invalid"
				case "missing_expiry":
					v.RunLeaseUntil = 0
				case "live":
					v.RunLeaseUntil = time.Now().Add(time.Minute).UnixMilli()
				case "tool_receipt":
					v.PendingToolTurn = &app.PendingToolTurn{TurnID: v.ActiveTurnID}
				case "service_receipt":
					v.PendingServiceTurn = &app.PendingServiceTurn{TurnID: v.ActiveTurnID}
				case "no_lease":
					v.RunLeaseID = ""
					v.RunLeaseUntil = 0
				}
				st.Sessions[id] = v
				return nil
			}); err != nil {
				t.Fatal(err)
			}
			status := 409
			if name == "eligible" {
				status = 200
			}
			out := decode(t, f.request("demo-user", "POST", "/api/v1/sessions/"+id+"/recover", map[string]any{}, status))
			v := f.store.Read().Sessions[id]
			if (v.ActiveTurnID == "") != (name == "eligible") || len(v.Messages) != 0 || loss.serviceCalls.Load() != 0 || loss.lookupCalls.Load() != 0 {
				t.Fatal("recovery unlocked an uncertain turn or performed remote work", name)
			}
			if name == "eligible" && (out["state"] != "ABANDONED_BEFORE_EXECUTION" || out["turn_id"] != "original-turn" || out["safe_to_resubmit_same_key"] != false) {
				t.Fatal(out)
			}
		})
	}
}
