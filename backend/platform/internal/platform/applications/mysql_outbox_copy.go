package applications

import (
	"context"
	"database/sql"
	"encoding/json"
	"errors"
	"time"
)

func applyMySQLOutboxLayout(ctx context.Context, tx *sql.Tx, root []byte) error {
	if err := validateMySQLOutboxSchema(ctx, tx); err != nil {
		return err
	}
	var count int
	if err := tx.QueryRowContext(ctx, `SELECT COUNT(*) FROM cognara_fg_outbox`).Scan(&count); err != nil {
		return err
	}
	if count != 0 {
		return errors.New("outbox layout target tables must be empty")
	}
	layout, err := splitOutboxLayout(root)
	if err != nil {
		return err
	}
	exec := func(query string, args ...any) error { _, e := tx.ExecContext(ctx, query, args...); return e }
	for _, row := range layout.Outbox {
		meta, err := json.Marshal(map[string]any{
			"kind": row.Kind, "target_path": row.TargetPath, "ref_event_id": row.RefEventID,
			"status": row.Status, "attempts": row.Attempts, "ordinal": row.Ordinal,
		})
		if err != nil {
			return err
		}
		if err = exec(`INSERT INTO cognara_fg_outbox(outbox_id,tenant_id,ordinal,kind,target_path,ref_event_id,status,attempts,next_attempt_at,created_at,metadata,raw_payload) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)`,
			row.OutboxID, row.TenantID, row.Ordinal, row.Kind, row.TargetPath, row.RefEventID,
			row.Status, row.Attempts, row.NextAttemptAt, row.CreatedAt, string(meta), []byte(row.Payload)); err != nil {
			return err
		}
	}
	return nil
}

func rehearseMySQLOutboxMigration(ctx context.Context, db *sql.DB, root []byte) (err error) {
	defer func() {
		cleanupCtx, cancel := context.WithTimeout(context.Background(), 10*time.Second)
		defer cancel()
		if _, cleanupErr := db.ExecContext(cleanupCtx, `DROP TABLE IF EXISTS cognara_fg_outbox`); err == nil && cleanupErr != nil {
			err = errors.New("MySQL outbox rehearsal cleanup failed")
		}
	}()
	if err = createMySQLOutboxSchema(ctx, db); err != nil {
		return err
	}
	tx, err := db.BeginTx(ctx, &sql.TxOptions{Isolation: sql.LevelSerializable})
	if err != nil {
		return err
	}
	defer func() {
		if e := tx.Rollback(); err == nil && e != nil {
			err = e
		}
	}()
	if err = applyMySQLOutboxLayout(ctx, tx, root); err != nil {
		return err
	}
	layout, err := splitOutboxLayout(root)
	if err != nil {
		return err
	}
	var count int
	if err = tx.QueryRowContext(ctx, `SELECT COUNT(*) FROM cognara_fg_outbox`).Scan(&count); err != nil {
		return err
	}
	if count != len(layout.Outbox) {
		return errors.New("outbox copy count mismatch")
	}
	return nil
}
