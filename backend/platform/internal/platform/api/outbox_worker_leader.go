package api

import (
	"context"
	"crypto/rand"
	"encoding/hex"
	"os"
	"strings"
)

func outboxWorkerLeaderFromEnv() string {
	return strings.TrimSpace(os.Getenv("COGNARA_OUTBOX_WORKER_LEADER_ID"))
}

func outboxWorkerMysqlLeaseEnabled() bool {
	return osGetenvBool("COGNARA_OUTBOX_WORKER_MYSQL_LEASE")
}

func (s *Server) outboxWorkerInstanceID() string {
	if strings.TrimSpace(s.workerInstanceID) != "" {
		return strings.TrimSpace(s.workerInstanceID)
	}
	if v := strings.TrimSpace(os.Getenv("COGNARA_OUTBOX_WORKER_INSTANCE_ID")); v != "" {
		s.workerInstanceID = v
		return v
	}
	b := make([]byte, 8)
	if _, err := rand.Read(b); err == nil {
		s.workerInstanceID = "fgw_" + hex.EncodeToString(b)
		return s.workerInstanceID
	}
	s.workerInstanceID = "fgw_local"
	return s.workerInstanceID
}

// mayRunOutboxWorker decides whether this instance should flush on a worker tick.
func (s *Server) mayRunOutboxWorker(ctx context.Context) (bool, string) {
	id := s.outboxWorkerInstanceID()
	if want := outboxWorkerLeaderFromEnv(); want != "" && want != id {
		return false, "not_configured_leader"
	}
	return true, ""
}

func (s *Server) runOutboxFlushAsLeader(ctx context.Context) (delivered int, skipped bool, skipReason string, err error) {
	ok, reason := s.mayRunOutboxWorker(ctx)
	if !ok {
		s.noteOutboxWorkerSkip(reason)
		return 0, true, reason, nil
	}
	if outboxWorkerMysqlLeaseEnabled() && s.Store.Dialect() == "mysql" {
		return s.runOutboxFlushUnderLease(ctx, s.Store.RunWithOutboxWorkerLease)
	}
	delivered, err = s.runOutboxFlush(ctx)
	return delivered, false, "", err
}

func (s *Server) runOutboxFlushUnderLease(ctx context.Context, lease func(context.Context, func() error) (bool, error)) (delivered int, skipped bool, skipReason string, err error) {
	ran, err := lease(ctx, func() error {
		var flushErr error
		delivered, flushErr = s.runOutboxFlush(ctx)
		return flushErr
	})
	if !ran && err == nil {
		s.noteOutboxWorkerSkip("mysql_lease_busy")
		return 0, true, "mysql_lease_busy", nil
	}
	// Connection/acquisition faults are tick errors, not ordinary contention.
	// If cleanup failed after a successful flush, retain its committed count.
	return delivered, false, "", err
}
