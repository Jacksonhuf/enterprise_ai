package applications

import (
	"context"
	"database/sql"
	"database/sql/driver"
	"errors"
	"fmt"
	"time"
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
		// Acquisition may have succeeded remotely before its response was lost.
		_ = conn.Raw(func(any) error { return driver.ErrBadConn })
		return false, err
	}
	if got.Valid && got.Int64 == 0 {
		return false, nil
	}
	if !got.Valid || got.Int64 != 1 {
		_ = conn.Raw(func(any) error { return driver.ErrBadConn })
		return false, errors.New("outbox worker lease acquisition returned an invalid lock state")
	}
	defer func() {
		// A canceled tick must still release its session-scoped advisory lock.
		cleanupCtx, cancel := context.WithTimeout(context.WithoutCancel(ctx), 5*time.Second)
		defer cancel()
		var released sql.NullInt64
		releaseErr := conn.QueryRowContext(cleanupCtx, "SELECT RELEASE_LOCK(?)", outboxWorkerLockName).Scan(&released)
		if releaseErr == nil && released.Valid && released.Int64 == 1 {
			return
		}
		// Never return a possibly locked session to the pool. ErrBadConn instructs
		// database/sql to discard the physical connection, releasing session locks.
		_ = conn.Raw(func(any) error { return driver.ErrBadConn })
		if releaseErr == nil {
			releaseErr = errors.New("invalid lock state")
		}
		err = errors.Join(err, fmt.Errorf("outbox worker lease release failed: %w", releaseErr))
	}()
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
