package api

import (
	"context"
	"os"
	"strconv"
	"strings"
	"time"
)

// ParseOutboxFlushInterval reads COGNARA_OUTBOX_FLUSH_INTERVAL_SEC (0 disables).
func ParseOutboxFlushInterval() time.Duration {
	raw := strings.TrimSpace(os.Getenv("COGNARA_OUTBOX_FLUSH_INTERVAL_SEC"))
	if raw == "" {
		return 0
	}
	sec, err := strconv.Atoi(raw)
	if err != nil || sec <= 0 {
		return 0
	}
	return time.Duration(sec) * time.Second
}

// StartOutboxWorker periodically flushes pending outbox rows when PlatformURL is set.
// Cancel ctx, then wait for the returned channel before closing the Store.
// Completion includes the in-flight tick and acknowledgement persistence; disabled
// or already-canceled workers return a closed channel.
func (s *Server) StartOutboxWorker(ctx context.Context, interval time.Duration) <-chan struct{} {
	done := make(chan struct{})
	s.noteOutboxWorkerConfig(interval)
	if interval <= 0 || strings.TrimSpace(s.PlatformURL) == "" || ctx.Err() != nil {
		close(done)
		return done
	}
	go func() {
		defer close(done)
		ticker := time.NewTicker(interval)
		defer ticker.Stop()
		for {
			if ctx.Err() != nil {
				return
			}
			select {
			case <-ctx.Done():
				return
			case <-ticker.C:
				n, skipped, _, err := s.runOutboxFlushAsLeader(ctx)
				if skipped {
					continue
				}
				s.noteOutboxWorkerTick(n, err != nil)
				s.maybeReconcileAfterFlush(ctx, "42")
			}
		}
	}()
	return done
}
