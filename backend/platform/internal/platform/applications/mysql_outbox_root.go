package applications

import (
	"bytes"
	"context"
	"database/sql"
	"encoding/json"
	"errors"
)

var errRelationalOutboxDomain = errors.New("outbox changes require relational writers")

func stageMySQLOutboxRoot(ctx context.Context, tx *sql.Tx) error {
	var version int
	var original []byte
	if err := tx.QueryRowContext(ctx, `SELECT schema_version,body FROM cognara_fg_state WHERE id=1 FOR UPDATE`).Scan(&version, &original); err != nil {
		return err
	}
	if version != 8 {
		return errors.New("outbox root staging requires schema 8")
	}
	layout, err := splitOutboxLayout(original)
	if err != nil {
		return err
	}
	if err = applyMySQLOutboxLayout(ctx, tx, original); err != nil {
		return err
	}
	if _, err = tx.ExecContext(ctx, `UPDATE cognara_fg_state SET body=? WHERE id=1`, string(layout.Root)); err != nil {
		return err
	}
	got, err := loadStagedMySQLOutboxState(ctx, tx, layout)
	if err != nil {
		return err
	}
	if !equalApplicationJSON(original, got) {
		return errors.New("outbox root handoff reconciliation failed")
	}
	return nil
}

func scanOutboxLayout(ctx context.Context, q applicationSchemaQuery) ([]outboxLayoutRow, error) {
	rows, err := q.QueryContext(ctx, `SELECT outbox_id,tenant_id,ordinal,kind,target_path,ref_event_id,status,attempts,next_attempt_at,created_at,raw_payload FROM cognara_fg_outbox ORDER BY ordinal`)
	if err != nil {
		return nil, err
	}
	defer rows.Close()
	var layout []outboxLayoutRow
	for rows.Next() {
		var id, tenant, kind, target, ref, status, next, created, raw []byte
		var ordinal uint64
		var attempts int
		if err = rows.Scan(&id, &tenant, &ordinal, &kind, &target, &ref, &status, &attempts, &next, &created, &raw); err != nil {
			return nil, err
		}
		layout = append(layout, outboxLayoutRow{
			OutboxID: string(id), TenantID: string(tenant), Ordinal: ordinal,
			Kind: string(kind), TargetPath: string(target), RefEventID: string(ref),
			Status: string(status), Attempts: attempts, NextAttemptAt: string(next),
			CreatedAt: string(created), Payload: append(json.RawMessage(nil), raw...),
		})
	}
	return layout, rows.Err()
}

func loadStagedMySQLOutboxState(ctx context.Context, tx *sql.Tx, layout outboxLayout) ([]byte, error) {
	var version int
	if err := tx.QueryRowContext(ctx, `SELECT schema_version FROM cognara_fg_state WHERE id=1`).Scan(&version); err != nil {
		return nil, err
	}
	if version != 8 {
		return nil, errors.New("outbox root staging requires schema 8")
	}
	rows, err := scanOutboxLayout(ctx, tx)
	if err != nil {
		return nil, err
	}
	if len(rows) != len(layout.Outbox) {
		return nil, errors.New("outbox staging row count mismatch")
	}
	byID := map[string]outboxLayoutRow{}
	for _, row := range rows {
		byID[row.OutboxID] = row
	}
	for _, expected := range layout.Outbox {
		row, ok := byID[expected.OutboxID]
		if !ok || row.TenantID != expected.TenantID || row.Ordinal != expected.Ordinal || !equalApplicationJSON(expected.Payload, row.Payload) {
			return nil, errors.New("staged outbox row mismatch")
		}
	}
	root, err := currentOutboxStagingRoot(ctx, tx)
	if err != nil {
		return nil, err
	}
	kind := layout.OutboxKind
	if len(rows) > 0 {
		kind = "array"
	}
	return joinOutboxLayout(outboxLayout{Root: root, Outbox: rows, OutboxKind: kind})
}

func currentOutboxStagingRoot(ctx context.Context, tx *sql.Tx) ([]byte, error) {
	var root []byte
	if err := tx.QueryRowContext(ctx, `SELECT body FROM cognara_fg_state WHERE id=1`).Scan(&root); err != nil {
		return nil, err
	}
	var object map[string]json.RawMessage
	if json.Unmarshal(root, &object) != nil || object == nil {
		return nil, errors.New("invalid outbox staging root")
	}
	if _, ok := object["outbox"]; ok {
		return nil, errors.New("outbox staging root still contains outbox")
	}
	return append([]byte(nil), root...), nil
}

func loadMySQLOutboxFromTable(ctx context.Context, q applicationSchemaQuery) ([]OutboxEntry, error) {
	rows, err := scanOutboxLayout(ctx, q)
	if err != nil {
		return nil, err
	}
	items := make([]OutboxEntry, 0, len(rows))
	for _, row := range rows {
		var entry OutboxEntry
		if json.Unmarshal(row.Payload, &entry) != nil {
			return nil, errors.New("outbox table payload invalid")
		}
		items = append(items, entry)
	}
	return items, nil
}

func insertMySQLOutboxRow(ctx context.Context, tx *sql.Tx, entry OutboxEntry) error {
	raw, err := json.Marshal(entry)
	if err != nil {
		return err
	}
	if !applicationPlanID(entry.ID, 512) || !applicationPlanID(entry.TenantID, 64) {
		return errors.New("invalid outbox identity")
	}
	var ordinal uint64
	if err = tx.QueryRowContext(ctx, `SELECT COALESCE(MAX(ordinal),0)+1 FROM cognara_fg_outbox`).Scan(&ordinal); err != nil {
		return err
	}
	meta, err := json.Marshal(map[string]any{
		"kind": entry.Kind, "target_path": entry.TargetPath, "ref_event_id": entry.RefEventID,
		"status": entry.Status, "attempts": entry.Attempts, "ordinal": ordinal,
	})
	if err != nil {
		return err
	}
	_, err = tx.ExecContext(ctx, `INSERT INTO cognara_fg_outbox(outbox_id,tenant_id,ordinal,kind,target_path,ref_event_id,status,attempts,next_attempt_at,created_at,metadata,raw_payload) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)`,
		entry.ID, entry.TenantID, ordinal, entry.Kind, entry.TargetPath, entry.RefEventID,
		entry.Status, entry.Attempts, entry.NextAttemptAt, entry.CreatedAt, string(meta), raw)
	return err
}

func outboxDeliveryPatchOnly(before, after json.RawMessage) bool {
	var a, b OutboxEntry
	if json.Unmarshal(before, &a) != nil || json.Unmarshal(after, &b) != nil {
		return false
	}
	a.Status, a.Attempts, a.NextAttemptAt = "", 0, ""
	b.Status, b.Attempts, b.NextAttemptAt = "", 0, ""
	left, err := json.Marshal(a)
	if err != nil {
		return false
	}
	right, err := json.Marshal(b)
	if err != nil {
		return false
	}
	return equalApplicationJSON(left, right)
}

func patchMySQLOutboxDelivery(ctx context.Context, tx *sql.Tx, entry OutboxEntry) error {
	var ordinal uint64
	if err := tx.QueryRowContext(ctx, `SELECT ordinal FROM cognara_fg_outbox WHERE outbox_id=?`, entry.ID).Scan(&ordinal); err != nil {
		return err
	}
	raw, err := json.Marshal(entry)
	if err != nil {
		return err
	}
	meta, err := json.Marshal(map[string]any{
		"kind": entry.Kind, "target_path": entry.TargetPath, "ref_event_id": entry.RefEventID,
		"status": entry.Status, "attempts": entry.Attempts, "ordinal": ordinal,
	})
	if err != nil {
		return err
	}
	_, err = tx.ExecContext(ctx, `UPDATE cognara_fg_outbox SET status=?, attempts=?, next_attempt_at=?, metadata=?, raw_payload=? WHERE outbox_id=?`,
		entry.Status, entry.Attempts, entry.NextAttemptAt, string(meta), []byte(raw), entry.ID)
	return err
}

func applyMySQLOutboxAppendDelta(ctx context.Context, tx *sql.Tx, before, after []OutboxEntry) error {
	beforeByID := map[string]json.RawMessage{}
	for _, item := range before {
		raw, err := json.Marshal(item)
		if err != nil {
			return err
		}
		beforeByID[item.ID] = raw
	}
	for _, item := range after {
		raw, err := json.Marshal(item)
		if err != nil {
			return err
		}
		if prev, ok := beforeByID[item.ID]; ok {
			if equalApplicationJSON(prev, raw) {
				delete(beforeByID, item.ID)
				continue
			}
			if outboxDeliveryPatchOnly(prev, raw) {
				if err = patchMySQLOutboxDelivery(ctx, tx, item); err != nil {
					return err
				}
				delete(beforeByID, item.ID)
				continue
			}
			return errRelationalOutboxDomain
		}
		if err = insertMySQLOutboxRow(ctx, tx, item); err != nil {
			return err
		}
	}
	if len(beforeByID) != 0 {
		return errRelationalOutboxDomain
	}
	return nil
}

func outboxEntriesEqual(a, b []OutboxEntry) bool {
	left, err := json.Marshal(a)
	if err != nil {
		return false
	}
	right, err := json.Marshal(b)
	if err != nil {
		return false
	}
	return bytes.Equal(left, right)
}
