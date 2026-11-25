package applications

import (
	"context"
	"database/sql"
	"encoding/json"
	"path/filepath"
	"testing"
)

// Exercise the MySQL delta writer against real SQL tables using SQLite's
// compatible subset. Production MySQL/schema locks are tested separately below.
func TestSessionDeltaPersistsRecoveryOnlyChanges(t *testing.T) {
	for _, change := range []string{"active_turn", "receipt_add", "receipt_change", "receipt_clear", "model_add", "model_change", "model_clear", "prepared_add", "prepared_change", "prepared_clear", "continuation_add", "continuation_change", "continuation_clear", "resume_attempt", "lease_add", "lease_owner", "lease_expiry", "lease_clear", "run_add", "run_owner", "run_expiry", "run_clear"} {
		t.Run(change, func(t *testing.T) {
			db, err := sql.Open("sqlite3", filepath.Join(t.TempDir(), "delta.db"))
			if err != nil {
				t.Fatal(err)
			}
			defer db.Close()
			for _, ddl := range []string{
				`CREATE TABLE cognara_fg_sessions (tenant_id TEXT, session_id TEXT, app_id TEXT, owner_id TEXT, title_customized BOOLEAN, metadata TEXT, raw_payload BLOB, PRIMARY KEY(tenant_id,session_id))`,
				`CREATE TABLE cognara_fg_session_messages (tenant_id TEXT, session_id TEXT, message_id TEXT, ordinal INTEGER, metadata TEXT, raw_payload BLOB)`,
			} {
				if _, err = db.Exec(ddl); err != nil {
					t.Fatal(err)
				}
			}
			before := Session{ID: "session-1", TenantID: "42", AppID: "app-1", OwnerID: "user-1", Title: "fixed", Revision: "fixed", UpdatedAt: "fixed"}
			receipt := PendingServiceTurn{TurnID: "turn-1", IdempotencyKey: "original", RequestDigest: "sha256:original"}
			if change != "active_turn" {
				before.ActiveTurnID = "turn-1"
			}
			if change == "receipt_change" || change == "receipt_clear" {
				v := receipt
				before.PendingServiceTurn = &v
			}
			if change == "model_change" || change == "model_clear" {
				before.PendingToolTurn = &PendingToolTurn{TurnID: "turn-1", Calls: []ToolCallReceipt{{ID: "tool-1", State: "STARTED"}}}
			}
			if change == "prepared_add" || change == "prepared_change" || change == "prepared_clear" {
				before.PendingToolTurn = &PendingToolTurn{TurnID: "turn-1"}
				if change != "prepared_add" {
					before.PendingToolTurn.PreparedAnswer = &Message{ID: "answer-1", Content: "before"}
				}
			}
			after := before
			if change == "run_owner" || change == "run_expiry" || change == "run_clear" {
				before.RunLeaseID = "original-run"
				before.RunLeaseUntil = 1
				after = before
			}
			if change == "lease_add" || change == "lease_owner" || change == "lease_expiry" || change == "lease_clear" {
				before.PendingToolTurn = &PendingToolTurn{TurnID: "turn-1"}
				if change != "lease_add" {
					before.PendingToolTurn.ResumeLeaseID = "original"
					before.PendingToolTurn.ResumeLeaseUntil = 1
				}
				after = before
			}
			if change == "continuation_add" || change == "continuation_change" || change == "continuation_clear" || change == "resume_attempt" {
				before.PendingToolTurn = &PendingToolTurn{TurnID: "turn-1"}
				if change != "continuation_add" {
					before.PendingToolTurn.Continuation = &ModelContinuation{Version: 1, ExecutionID: "original"}
				}
				after = before
			}
			switch change {
			case "active_turn":
				after.ActiveTurnID = "turn-1"
			case "receipt_add":
				after.PendingServiceTurn = &receipt
			case "receipt_change":
				v := receipt
				v.RequestDigest = "sha256:changed"
				after.PendingServiceTurn = &v
			case "receipt_clear":
				after.PendingServiceTurn = nil
			case "model_add":
				after.PendingToolTurn = &PendingToolTurn{TurnID: "turn-1", Calls: []ToolCallReceipt{{ID: "tool-1", State: "STARTED"}}}
			case "model_change":
				after.PendingToolTurn = &PendingToolTurn{TurnID: "turn-1", Calls: []ToolCallReceipt{{ID: "tool-1", State: "UNCERTAIN"}}}
			case "model_clear":
				after.PendingToolTurn = nil
			case "prepared_add", "prepared_change", "prepared_clear":
				v := *before.PendingToolTurn
				v.PreparedAnswer = &Message{ID: "answer-1", Content: "prepared"}
				if change == "prepared_clear" {
					v.PreparedAnswer = nil
				}
				after.PendingToolTurn = &v
			case "continuation_add", "continuation_change", "continuation_clear", "resume_attempt":
				v := *before.PendingToolTurn
				v.Continuation = &ModelContinuation{Version: 1, ExecutionID: "changed"}
				if change == "continuation_clear" {
					v.Continuation = nil
				}
				if change == "resume_attempt" {
					v.Continuation = before.PendingToolTurn.Continuation
					v.ResumeAttempts = 1
				}
				after.PendingToolTurn = &v
			case "lease_add", "lease_owner", "lease_expiry", "lease_clear":
				v := *before.PendingToolTurn
				switch change {
				case "lease_add":
					v.ResumeLeaseID = "new"
					v.ResumeLeaseUntil = 2
				case "lease_owner":
					v.ResumeLeaseID = "replacement"
				case "lease_expiry":
					v.ResumeLeaseUntil = 2
				case "lease_clear":
					v.ResumeLeaseID = ""
					v.ResumeLeaseUntil = 0
				}
				after.PendingToolTurn = &v
			case "run_add":
				after.RunLeaseID = "new-run"
				after.RunLeaseUntil = 2
			case "run_owner":
				after.RunLeaseID = "replacement-run"
			case "run_expiry":
				after.RunLeaseUntil = 2
			case "run_clear":
				after.RunLeaseID = ""
				after.RunLeaseUntil = 0
			}
			tx, err := db.Begin()
			if err != nil {
				t.Fatal(err)
			}
			if err = insertMySQLSessionRow(context.Background(), tx, before); err != nil {
				t.Fatal(err)
			}
			if err = tx.Commit(); err != nil {
				t.Fatal(err)
			}
			tx, err = db.Begin()
			if err != nil {
				t.Fatal(err)
			}
			if err = applyMySQLSessionMapDelta(context.Background(), tx, map[string]Session{before.ID: before}, map[string]Session{after.ID: after}); err != nil {
				tx.Rollback()
				t.Fatal(err)
			}
			if err = tx.Commit(); err != nil {
				t.Fatal(err)
			}
			var raw []byte
			if err = db.QueryRow(`SELECT raw_payload FROM cognara_fg_sessions WHERE tenant_id=? AND session_id=?`, after.TenantID, after.ID).Scan(&raw); err != nil {
				t.Fatal(err)
			}
			var saved Session
			if err = json.Unmarshal(raw, &saved); err != nil {
				t.Fatal(err)
			}
			want, _ := json.Marshal(after.PendingServiceTurn)
			got, _ := json.Marshal(saved.PendingServiceTurn)
			if saved.ActiveTurnID != after.ActiveTurnID || string(got) != string(want) {
				t.Fatalf("recovery-only update lost: active=%q want=%q receipt=%s want=%s", saved.ActiveTurnID, after.ActiveTurnID, got, want)
			}
			modelWant, _ := json.Marshal(after.PendingToolTurn)
			modelGot, _ := json.Marshal(saved.PendingToolTurn)
			if string(modelWant) != string(modelGot) {
				t.Fatalf("model journal update lost: %s want=%s", modelGot, modelWant)
			}
			if saved.UpdatedAt != before.UpdatedAt {
				t.Fatal("test must not rely on timestamp changes")
			}
			if saved.RunLeaseID != after.RunLeaseID || saved.RunLeaseUntil != after.RunLeaseUntil {
				t.Fatal("original chat lease-only update lost")
			}
		})
	}
}

func TestMySQLSchema5RecoveryReceiptSurvivesReopen(t *testing.T) {
	dsn := schema5SessionFixture(t)
	store, err := OpenMySQL(dsn)
	if err != nil {
		t.Fatal(err)
	}
	defer func() { store.Close() }()
	state := store.ReadOperational()
	var id string
	for key := range state.Sessions {
		id = key
		break
	}
	mutate := func(fn func(*Session)) {
		ok, err := store.TryMutateSessionsV5(context.Background(), func(st *State) error { v := st.Sessions[id]; fn(&v); st.Sessions[id] = v; return nil })
		if !ok || err != nil {
			t.Fatal(ok, err)
		}
	}
	mutate(func(v *Session) {
		v.ActiveTurnID = "turn-original"
		v.RunLeaseID = "original-chat-lease"
		v.RunLeaseUntil = 1700000000000
	})
	mutate(func(v *Session) {
		v.PendingServiceTurn = &PendingServiceTurn{TurnID: "turn-original", IdempotencyKey: "original-key", RequestDigest: "sha256:original"}
	})
	if err = store.Close(); err != nil {
		t.Fatal(err)
	}
	store, err = OpenMySQL(dsn)
	if err != nil {
		t.Fatal(err)
	}
	saved := store.ReadOperational().Sessions[id]
	if saved.ActiveTurnID != "turn-original" || saved.PendingServiceTurn == nil || saved.PendingServiceTurn.IdempotencyKey != "original-key" {
		t.Fatal("MySQL receipt missing after reopen")
	}
	if saved.RunLeaseID != "original-chat-lease" || saved.RunLeaseUntil != 1700000000000 {
		t.Fatal("chat run lease missing after MySQL reopen")
	}
	mutate(func(v *Session) { v.PendingServiceTurn = nil })
	if store.ReadOperational().Sessions[id].PendingServiceTurn != nil {
		t.Fatal("receipt clear was skipped")
	}
	mutate(func(v *Session) {
		v.PendingToolTurn = &PendingToolTurn{TurnID: "turn-original", Calls: []ToolCallReceipt{{ID: "tool-original", State: "RESPONSE_RECEIVED"}}, PreparedAnswer: &Message{ID: "answer-original", Content: "prepared model answer"}}
	})
	if err = store.Close(); err != nil {
		t.Fatal(err)
	}
	store, err = OpenMySQL(dsn)
	if err != nil {
		t.Fatal(err)
	}
	journal := store.ReadOperational().Sessions[id].PendingToolTurn
	if journal == nil || len(journal.Calls) != 1 || journal.Calls[0].ID != "tool-original" || journal.PreparedAnswer == nil || journal.PreparedAnswer.Content != "prepared model answer" {
		t.Fatal("model journal missing after MySQL reopen")
	}
	mutate(func(v *Session) {
		v.PendingToolTurn.PreparedAnswer = nil
		v.PendingToolTurn.Continuation = &ModelContinuation{Version: 1, ExecutionID: "original-execution", Messages: json.RawMessage(`[]`)}
		v.PendingToolTurn.ResumeAttempts = 1
		v.PendingToolTurn.ResumeLeaseID = "original-lease"
		v.PendingToolTurn.ResumeLeaseUntil = 1700000000000
	})
	if err = store.Close(); err != nil {
		t.Fatal(err)
	}
	store, err = OpenMySQL(dsn)
	if err != nil {
		t.Fatal(err)
	}
	journal = store.ReadOperational().Sessions[id].PendingToolTurn
	if journal.Continuation == nil || journal.Continuation.ExecutionID != "original-execution" || journal.ResumeAttempts != 1 || journal.ResumeLeaseID != "original-lease" || journal.ResumeLeaseUntil != 1700000000000 {
		t.Fatal("continuation or attempt lost after MySQL reopen")
	}
	mutate(func(v *Session) { v.PendingToolTurn = nil })
	if store.ReadOperational().Sessions[id].PendingToolTurn != nil {
		t.Fatal("model journal clear skipped")
	}

}

func TestSessionCloneIsolatesModelContinuation(t *testing.T) {
	before := map[string]Session{"s": {PendingToolTurn: &PendingToolTurn{Continuation: &ModelContinuation{Messages: json.RawMessage(`[]`), Result: json.RawMessage(`{}`), Resources: []ResourceUse{{ID: "original"}}}}}}
	after := cloneSessionMap(before)
	c := after["s"].PendingToolTurn.Continuation
	c.Messages[0] = 'x'
	c.Result[0] = 'x'
	c.Resources[0].ID = "changed"
	original := before["s"].PendingToolTurn.Continuation
	if original.Messages[0] != '[' || original.Result[0] != '{' || original.Resources[0].ID != "original" {
		t.Fatal("continuation aliases original transaction state")
	}
}

func TestSessionCloneIsolatesPreparedAnswer(t *testing.T) {
	before := map[string]Session{"s": {ID: "s", PendingToolTurn: &PendingToolTurn{PreparedAnswer: &Message{
		Content: "original", Resources: []ResourceUse{{Type: "SERVICE", ID: "svc", Action: "service.invoke"}}, Result: json.RawMessage(`{"status":"SUCCESS"}`),
	}}}}
	after := cloneSessionMap(before)
	answer := after["s"].PendingToolTurn.PreparedAnswer
	answer.Content = "changed"
	answer.Resources[0].ID = "changed"
	answer.Result[0] = '['
	original := before["s"].PendingToolTurn.PreparedAnswer
	if original.Content != "original" || original.Resources[0].ID != "svc" || original.Result[0] != '{' {
		t.Fatal("prepared result aliases original transaction snapshot")
	}
}
