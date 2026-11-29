package applications

import (
	"context"
	"database/sql"
	"encoding/json"
	"errors"
	"time"
)

// CountPendingOutboxContext is a bounded readiness probe. Relational schema9
// queries the outbox projection; earlier schemas inspect only the root body.
func (s *Store) CountPendingOutboxContext(parent context.Context) (int, error) {
	if s.db == nil || s.dialect != "mysql" {
		return CountPendingOutbox(s.ReadOperational()), nil
	}
	ctx, cancel := context.WithTimeout(parent, 5*time.Second)
	defer cancel()
	tx, err := s.db.BeginTx(ctx, &sql.TxOptions{ReadOnly: true, Isolation: sql.LevelRepeatableRead})
	if err != nil {
		return 0, err
	}
	defer tx.Rollback()
	var version int
	if err = tx.QueryRowContext(ctx, `SELECT schema_version FROM cognara_fg_state WHERE id=1`).Scan(&version); err != nil {
		return 0, err
	}
	var pending int
	switch {
	case version == 9:
		if err = tx.QueryRowContext(ctx, `SELECT COUNT(*) FROM cognara_fg_outbox WHERE status='PENDING'`).Scan(&pending); err != nil {
			return 0, err
		}
	case version >= 1 && version <= 8:
		var body []byte
		if err = tx.QueryRowContext(ctx, `SELECT body FROM cognara_fg_state WHERE id=1`).Scan(&body); err != nil {
			return 0, err
		}
		var root struct {
			Outbox []OutboxEntry `json:"outbox"`
		}
		if err = json.Unmarshal(body, &root); err != nil {
			return 0, errors.New("invalid outbox readiness state")
		}
		pending = CountPendingOutbox(State{Outbox: root.Outbox})
	default:
		return 0, errors.New("unsupported state schema")
	}
	if err = tx.Commit(); err != nil {
		return 0, err
	}
	return pending, nil
}
