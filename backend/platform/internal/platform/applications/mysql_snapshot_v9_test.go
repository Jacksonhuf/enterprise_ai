package applications

import (
	"context"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"os"
	"path/filepath"
	"strings"
	"testing"

	"github.com/Tencent/WeKnora/internal/platform/testsupport"
)

func schema9OutboxSnapshotFixture(t *testing.T) string {
	t.Helper()
	dsn := testsupport.MySQLDSN(t)
	if err := PrepareSchema9IntegrationDB(context.Background(), dsn); err != nil {
		t.Fatal(err)
	}
	store, err := OpenMySQL(dsn)
	if err != nil {
		t.Fatal(err)
	}
	defer store.Close()
	if err = store.Update(func(st *State) error {
		st.Outbox = append(st.Outbox, OutboxEntry{
			ID:            "outbox-v9-snap-1",
			TenantID:      "42",
			Kind:          "audit_mirror",
			TargetPath:    "/api/v1/internal/audit/inbound",
			RefEventID:    "evt-v9-snap-1",
			Payload:       json.RawMessage(`{"event_id":"evt-v9-snap-1","tenant_id":"42"}`),
			Status:        "PENDING",
			Attempts:      0,
			NextAttemptAt: "2026-12-01T00:00:00Z",
			CreatedAt:     "2026-12-01T00:00:00Z",
		})
		return nil
	}); err != nil {
		t.Fatal(err)
	}
	return dsn
}

func TestMySQLV9SnapshotRoundTripPreservesOutboxRows(t *testing.T) {
	ctx := context.Background()
	dsn := schema9OutboxSnapshotFixture(t)
	db := preflightDB(t, dsn)
	if _, err := db.Exec(`UPDATE cognara_fg_state SET body=JSON_SET(body,'$.snapshot_marker',CAST('"v9"' AS JSON)) WHERE id=1`); err != nil {
		t.Fatal(err)
	}
	path := filepath.Join(t.TempDir(), "v9-snapshot.json")
	report, err := ExportMySQLSnapshot(ctx, dsn, path)
	if err != nil || report.SourceSchemaVersion != 9 {
		t.Fatal("export", report, err)
	}
	data, err := os.ReadFile(path)
	if err != nil {
		t.Fatal(err)
	}
	sum := sha256.Sum256(data)
	if report.SHA256 != hex.EncodeToString(sum[:]) {
		t.Fatal("checksum")
	}
	var envelope snapshotV9
	if json.Unmarshal(data, &envelope) != nil || envelope.Version != 9 || len(envelope.Outbox) < 1 {
		t.Fatal("envelope", envelope.Version, len(envelope.Outbox))
	}
	if !strings.Contains(string(envelope.StateRoot), "snapshot_marker") {
		t.Fatal("root extension lost")
	}
	target := testsupport.MySQLDSN(t)
	restored, err := ImportMySQLSnapshot(ctx, target, path, report.SHA256, 9)
	if err != nil || restored.SourceSchemaVersion != 9 {
		t.Fatal("import", restored, err)
	}
	again := filepath.Join(t.TempDir(), "re-export.json")
	report2, err := ExportMySQLSnapshot(ctx, target, again)
	if err != nil || report2.SourceSchemaVersion != 9 {
		t.Fatal("re-export", err)
	}
	var a, b snapshotV9
	first, _ := os.ReadFile(path)
	second, _ := os.ReadFile(again)
	json.Unmarshal(first, &a)
	json.Unmarshal(second, &b)
	if !equalApplicationJSON(a.StateRoot, b.StateRoot) || len(a.Outbox) != len(b.Outbox) {
		t.Fatal("snapshot drifted")
	}
	byID := map[string]json.RawMessage{}
	for _, row := range a.Outbox {
		byID[row.OutboxID] = row.Payload
	}
	for _, row := range b.Outbox {
		if !equalApplicationJSON(byID[row.OutboxID], row.Payload) {
			t.Fatal("outbox raw drifted", row.OutboxID)
		}
	}
	opened, err := OpenMySQL(target)
	if err != nil {
		t.Fatal("runtime rejected schema9 import", err)
	}
	opened.Close()
	if _, err = db.Exec(`UPDATE cognara_fg_state SET body=JSON_SET(body,'$.outbox',JSON_ARRAY()) WHERE id=1`); err != nil {
		t.Fatal(err)
	}
	if _, err = ExportMySQLSnapshot(ctx, dsn, filepath.Join(t.TempDir(), "bad.json")); err == nil {
		t.Fatal("ambiguous root exported")
	}
}
