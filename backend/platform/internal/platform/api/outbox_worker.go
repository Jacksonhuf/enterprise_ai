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
func (s *Server) StartOutboxWorker(ctx context.Context, interval time.Duration) {
	s.noteOutboxWorkerConfig(interval)
	if interval <= 0 || strings.TrimSpace(s.PlatformURL) == "" {
		return
	}
	go func() {
		ticker := time.NewTicker(interval)
		defer ticker.Stop()
		for {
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
}