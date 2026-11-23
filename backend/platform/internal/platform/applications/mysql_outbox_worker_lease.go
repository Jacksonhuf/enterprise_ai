package applications

import (
	"context"
	"database/sql"
	"errors"
)

const outboxWorkerLockName = "cognara_outbox_worker"

// RunWithOutboxWorkerLease runs fn while holding a MySQL advisory lock (no-op on other dialects).
func (s *Store) RunWithOutboxWorkerLease(ctx context.Context, fn func() error) (ran bool, err error) {
	if s == nil || s.dialect != "mysql" || s.db == nil {
		return true, fn()
	}
	conn, err := s.db.Conn(ctx)
	if err != nil {
		return false, err
	}
	defer conn.Close()
	var got sql.NullInt64
	if err = conn.QueryRowContext(ctx, "SELECT GET_LOCK(?, 0)", outboxWorkerLockName).Scan(&got); err != nil {
		return false, err
	}
	if !got.Valid || got.Int64 != 1 {
		return false, nil
	}
	defer func() { _, _ = conn.ExecContext(ctx, "SELECT RELEASE_LOCK(?)", outboxWorkerLockName) }()
	if fn == nil {
		return true, nil
	}
	return true, fn()
}

// PingOutboxWorkerLease checks whether the lock can be acquired immediately (used in tests).
func (s *Store) PingOutboxWorkerLease(ctx context.Context) (bool, error) {
	if s == nil || s.dialect != "mysql" || s.db == nil {
		return true, errors.New("not mysql")
	}
	ran, err := s.RunWithOutboxWorkerLease(ctx, func() error { return nil })
	return ran, err
}