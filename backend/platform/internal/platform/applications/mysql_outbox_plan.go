package applications

import (
	"context"
	"crypto/sha256"
	"database/sql"
	"encoding/hex"
	"encoding/json"
	"errors"
	"time"

	"github.com/go-sql-driver/mysql"
)

// OutboxMigrationPlan is a read-only report for schema8→schema9 outbox relational split (R13).
type OutboxMigrationPlan struct {
	SourceSchemaVersion int    `json:"source_schema_version"`
	TargetSchemaVersion int    `json:"target_schema_version"`
	Status              string `json:"status"`
	RoundTripVerified   bool   `json:"round_trip_verified"`
	ReadOnly            bool   `json:"read_only"`
	ApplySupported      bool   `json:"apply_supported"`
	SourceSHA256        string `json:"source_sha256"`
	OutboxInBody        int    `json:"outbox_in_body"`
	Tenants             int    `json:"tenants"`
	TableExists         bool   `json:"target_table_exists"`
	SampledAt           string `json:"sampled_at"`
}

// PlanMySQLOutbox validates schema8 and reports embedded outbox rows before schema9 DDL.
func PlanMySQLOutbox(parent context.Context, dsn string) (OutboxMigrationPlan, error) {
	var report OutboxMigrationPlan
	report.TargetSchemaVersion = 9
	report.ReadOnly = true
	report.SampledAt = time.Now().UTC().Format(time.RFC3339Nano)
	cfg, err := mysql.ParseDSN(dsn)
	if err != nil || cfg.DBName == "" || cfg.MultiStatements {
		return report, errors.New("invalid MySQL outbox plan configuration")
	}
	cfg.Timeout, cfg.ReadTimeout, cfg.WriteTimeout = 5*time.Second, 5*time.Second, 5*time.Second
	db, err := sql.Open("mysql", cfg.FormatDSN())
	if err != nil {
		return report, errors.New("MySQL outbox plan connection unavailable")
	}
	defer db.Close()
	ctx, cancel := context.WithTimeout(parent, 30*time.Second)
	defer cancel()
	if err = validateMySQLStateSchema(ctx, db, cfg.DBName); err != nil {
		return report, errors.New("MySQL outbox plan source incompatible or unavailable")
	}
	tx, err := db.BeginTx(ctx, &sql.TxOptions{ReadOnly: true, Isolation: sql.LevelRepeatableRead})
	if err != nil {
		return report, errors.New("MySQL outbox plan snapshot unavailable")
	}
	defer tx.Rollback()
	var version int
	var raw []byte
	if err = tx.QueryRowContext(ctx, `SELECT schema_version,body FROM cognara_fg_state WHERE id=1`).Scan(&version, &raw); err != nil {
		return report, errors.New("MySQL outbox plan source unavailable")
	}
	if version != 8 {
		return report, errors.New("MySQL outbox plan requires schema 8")
	}
	if err = validateMySQLApplicationSchema(ctx, tx); err != nil {
		return report, errors.New("MySQL outbox plan application schema incompatible")
	}
	if err = validateMySQLGrantSchema(ctx, tx); err != nil {
		return report, errors.New("MySQL outbox plan grant schema incompatible")
	}
	if err = validateMySQLSessionSchema(ctx, tx); err != nil {
		return report, errors.New("MySQL outbox plan session schema incompatible")
	}
	if err = validateMySQLSettingsSchema(ctx, tx); err != nil {
		return report, errors.New("MySQL outbox plan settings schema incompatible")
	}
	if err = validateMySQLExceptionSchema(ctx, tx); err != nil {
		return report, errors.New("MySQL outbox plan exception schema incompatible")
	}
	if err = validateMySQLUsageSchema(ctx, tx); err != nil {
		return report, errors.New("MySQL outbox plan usage schema incompatible")
	}
	if err = validateMySQLAuditSchema(ctx, tx); err != nil {
		return report, errors.New("MySQL outbox plan audit schema incompatible")
	}
	if _, _, err = readMySQLApplicationV8(ctx, tx, false); err != nil {
		return report, errors.New("MySQL outbox plan relational read failed")
	}
	report, err = planOutboxSource(raw)
	if err != nil {
		return OutboxMigrationPlan{}, err
	}
	if err = verifyOutboxLayout(raw); err != nil {
		return OutboxMigrationPlan{}, err
	}
	report.RoundTripVerified = true
	var tables int
	if err = tx.QueryRowContext(ctx, `SELECT COUNT(*) FROM information_schema.TABLES WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='cognara_fg_outbox'`).Scan(&tables); err != nil {
		return report, err
	}
	report.TableExists = tables > 0
	if report.TableExists {
		return report, errors.New("MySQL outbox plan target table already present")
	}
	if err = rehearseMySQLOutboxMigration(ctx, db, raw); err != nil {
		return OutboxMigrationPlan{}, err
	}
	report.ApplySupported = true
	if err = tx.Commit(); err != nil {
		return OutboxMigrationPlan{}, errors.New("MySQL outbox plan snapshot not confirmed")
	}
	return report, nil
}

func planOutboxSource(root []byte) (OutboxMigrationPlan, error) {
	var result OutboxMigrationPlan
	layout, err := splitOutboxLayout(root)
	if err != nil {
		return result, err
	}
	var object map[string]json.RawMessage
	if len(root) > 64<<20 || json.Unmarshal(root, &object) != nil || object == nil {
		return result, errors.New("MySQL outbox plan source invalid or too large")
	}
	if !canonicalFields(object, []string{"outbox", "receipts", "audit"}) {
		return result, errors.New("MySQL outbox plan ambiguous source fields")
	}
	tenants := map[string]bool{}
	seen := map[string]bool{}
	for _, row := range layout.Outbox {
		if seen[row.OutboxID] {
			return result, errors.New("MySQL outbox plan duplicate outbox id")
		}
		seen[row.OutboxID] = true
		tenants[row.TenantID] = true
	}
	result.OutboxInBody = len(layout.Outbox)
	result.Tenants = len(tenants)
	checksum := sha256.Sum256(root)
	result.SourceSchemaVersion, result.TargetSchemaVersion = 8, 9
	result.Status, result.ReadOnly = "PLAN_VALIDATED", true
	result.SourceSHA256 = hex.EncodeToString(checksum[:])
	result.SampledAt = time.Now().UTC().Format(time.RFC3339Nano)
	return result, nil
}