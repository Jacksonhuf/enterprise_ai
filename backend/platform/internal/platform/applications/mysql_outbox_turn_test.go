package applications

import (
	"context"
	"os"
	"testing"

	"github.com/Tencent/WeKnora/internal/platform/testsupport"
)

func TestSessionWriterCoCommitsOutboxOnSchema9(t *testing.T) {
	if os.Getenv("COGNARA_REQUIRE_MYSQL_TESTS") != "1" {
		t.Skip("MySQL gated")
	}
	ctx := context.Background()
	dsn := testsupport.MySQLDSN(t)
	if err := PrepareSchema9IntegrationDB(ctx, dsn); err != nil {
		t.Fatal(err)
	}
	store, err := OpenMySQL(dsn)
	if err != nil {
		t.Fatal(err)
	}
	defer store.Close()
	before, err := store.readSQLContext(ctx)
	if err != nil {
		t.Fatal(err)
	}
	ev := Event{TenantID: "42", ID: ID("event"), OccurredAt: Now(), ActorID: "demo-user", Action: "application.turn", ResourceID: "channel-replenishment", Outcome: "success"}
	ok, err := store.TryMutateSessionsV5(ctx, func(st *State) error {
		sess := st.Sessions["session-plan-1"]
		sess.Messages = append(sess.Messages, Message{ID: ID("message"), SessionID: sess.ID, Role: "assistant", Content: "ok", CreatedAt: Now(), Completed: true})
		sess.UpdatedAt = Now()
		st.Sessions[sess.ID] = sess
		st.Audit = append(st.Audit, ev)
		EnqueueAuditMirror(st, ev, "/internal/v1/audit-events")
		return nil
	})
	if err != nil || !ok {
		t.Fatal(ok, err)
	}
	after, err := store.readSQLContext(ctx)
	if err != nil {
		t.Fatal(err)
	}
	if len(after.Audit) != len(before.Audit)+1 {
		t.Fatalf("audit len %d -> %d", len(before.Audit), len(after.Audit))
	}
	if len(after.Outbox) != len(before.Outbox)+1 {
		t.Fatalf("outbox len %d -> %d", len(before.Outbox), len(after.Outbox))
	}
	last := after.Outbox[len(after.Outbox)-1]
	if last.Status != "PENDING" || last.RefEventID != ev.ID {
		t.Fatal(last)
	}
}