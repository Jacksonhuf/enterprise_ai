package applications

import (
	"context"
	"encoding/json"
	"os"
	"strings"
	"testing"

	"github.com/Tencent/WeKnora/internal/platform/testsupport"
)

func TestApplyMySQLOutboxCommitsSchema9(t *testing.T) {
	if os.Getenv("COGNARA_REQUIRE_MYSQL_TESTS") != "1" {
		t.Skip("MySQL gated")
	}
	ctx := context.Background()
	dsn := testsupport.MySQLDSN(t)
	if err := PrepareSchema8IntegrationDB(ctx, dsn); err != nil {
		t.Fatal(err)
	}
	plan, err := PlanMySQLOutbox(ctx, dsn)
	if err != nil || !plan.RoundTripVerified || !plan.ApplySupported || plan.SourceSchemaVersion != 8 {
		t.Fatal(plan, err)
	}
	if _, err = ApplyMySQLOutbox(ctx, dsn, strings.Repeat("0", 64)); err == nil {
		t.Fatal("wrong checksum accepted")
	}
	applied, err := ApplyMySQLOutbox(ctx, dsn, plan.SourceSHA256)
	if err != nil || applied.Status != "APPLIED" || applied.ReadOnly {
		t.Fatal(applied, err)
	}
	db := preflightDB(t, dsn)
	var version int
	var after []byte
	if err = db.QueryRow(`SELECT schema_version,body FROM cognara_fg_state WHERE id=1`).Scan(&version, &after); err != nil || version != 9 {
		t.Fatal("version not switched", version, err)
	}
	var object map[string]json.RawMessage
	if json.Unmarshal(after, &object) != nil || object == nil {
		t.Fatal("invalid root after apply")
	}
	if _, ok := object["outbox"]; ok {
		t.Fatal("outbox still in root body")
	}
	runtime, err := OpenMySQL(dsn)
	if err != nil {
		t.Fatal("runtime rejected schema9", err)
	}
	defer runtime.Close()
	st, err := runtime.readSQLContext(ctx)
	if err != nil || len(st.Outbox) != plan.OutboxInBody {
		t.Fatal("runtime state incomplete", err, len(st.Outbox), plan.OutboxInBody)
	}
}

func TestApplyMySQLOutboxVersionSwitchFailurePreservesSchema8(t *testing.T) {
	if os.Getenv("COGNARA_REQUIRE_MYSQL_TESTS") != "1" {
		t.Skip("MySQL gated")
	}
	ctx := context.Background()
	dsn := testsupport.MySQLDSN(t)
	if err := PrepareSchema8IntegrationDB(ctx, dsn); err != nil {
		t.Fatal(err)
	}
	plan, err := PlanMySQLOutbox(ctx, dsn)
	if err != nil || !plan.ApplySupported {
		t.Fatal(plan, err)
	}
	db := preflightDB(t, dsn)
	var beforeVersion int
	var beforeBody []byte
	if err = db.QueryRow(`SELECT schema_version,body FROM cognara_fg_state WHERE id=1`).Scan(&beforeVersion, &beforeBody); err != nil {
		t.Fatal(err)
	}
	if _, err = db.Exec(`
CREATE TRIGGER fail_outbox_version_switch
BEFORE UPDATE ON cognara_fg_state
FOR EACH ROW
BEGIN
  IF NEW.schema_version = 9 THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'injected version switch failure';
  END IF;
END`); err != nil {
		t.Fatal(err)
	}

	if _, err = ApplyMySQLOutbox(ctx, dsn, plan.SourceSHA256); err == nil {
		t.Fatal("injected schema version switch failure was accepted")
	}
	var afterVersion int
	var afterBody []byte
	if err = db.QueryRow(`SELECT schema_version,body FROM cognara_fg_state WHERE id=1`).Scan(&afterVersion, &afterBody); err != nil {
		t.Fatal(err)
	}
	if afterVersion != beforeVersion || afterVersion != 8 || string(afterBody) != string(beforeBody) {
		t.Fatal("failed apply did not preserve schema8 source body/version")
	}
	var targetTables int
	if err = db.QueryRow(`
SELECT COUNT(*) FROM information_schema.TABLES
WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='cognara_fg_outbox'`).Scan(&targetTables); err != nil {
		t.Fatal(err)
	}
	if targetTables != 1 {
		t.Fatal("failed apply did not leave the expected independently committed target DDL")
	}
	runtime, err := OpenMySQL(dsn)
	if err != nil {
		t.Fatal("schema8 runtime unavailable after failed apply", err)
	}
	defer runtime.Close()
	state, err := runtime.readSQLContext(ctx)
	if err != nil || len(state.Outbox) != plan.OutboxInBody {
		t.Fatal("schema8 outbox state unavailable after failed apply", err)
	}
}
