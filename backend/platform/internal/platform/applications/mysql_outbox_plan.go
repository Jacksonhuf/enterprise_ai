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
	ReadOnly            bool   `json:"read_only"`
	ApplySupported      bool   `json:"apply_supported"`
	SourceSHA256        string `json:"source_sha256"`
	OutboxInBody        int    `json:"outbox_in_body"`
	TableExists         bool   `json:"target_table_exists"`
	SampledAt           string `json:"sampled_at"`
}

// PlanMySQLOutbox validates schema8 and reports embedded outbox rows before schema9 DDL.
func PlanMySQLOutbox(parent context.Context, dsn string) (OutboxMigrationPlan, error) {
	var report OutboxMigrationPlan
	report.TargetSchemaVersion = 9
	report.ReadOnly = true
	report.ApplySupported = false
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
	report.SourceSchemaVersion = version
	sum := sha256.Sum256(raw)
	report.SourceSHA256 = hex.EncodeToString(sum[:])
	var root struct {
		Outbox []OutboxEntry `json:"outbox"`
	}
	if json.Unmarshal(raw, &root) == nil {
		report.OutboxInBody = len(root.Outbox)
	}
	var tables int
	if err = tx.QueryRowContext(ctx, `SELECT COUNT(*) FROM information_schema.TABLES WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='cognara_fg_outbox'`).Scan(&tables); err != nil {
		return report, err
	}
	report.TableExists = tables > 0
	if report.TableExists {
		return report, errors.New("MySQL outbox plan target table already present")
	}
	if err = validateMySQLApplicationSchema(ctx, tx); err != nil {
		return report, errors.New("MySQL outbox plan application schema incompatible")
	}
	report.Status = "PLAN_VALIDATED"
	return report, nil
}