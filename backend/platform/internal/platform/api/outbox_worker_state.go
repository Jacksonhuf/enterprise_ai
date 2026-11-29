package api

import (
	"sync"
	"time"
)

type outboxWorkerState struct {
	mu               sync.Mutex
	enabled          bool
	interval         time.Duration
	lastTickAt       time.Time
	lastDelivered    int
	deliveredTotal   int
	lastTickError    bool
	instanceID       string
	configuredLeader string
	skippedTicks     int
	lastSkipReason   string
}

func (s *Server) noteOutboxWorkerConfig(interval time.Duration) {
	s.workerState.mu.Lock()
	s.workerState.enabled = interval > 0 && s.peerDeliveryBase() != ""
	s.workerState.interval = interval
	s.workerState.instanceID = s.outboxWorkerInstanceID()
	s.workerState.configuredLeader = outboxWorkerLeaderFromEnv()
	s.workerState.mu.Unlock()
}

func (s *Server) noteOutboxWorkerSkip(reason string) {
	s.workerState.mu.Lock()
	s.workerState.skippedTicks++
	s.workerState.lastSkipReason = reason
	s.workerState.mu.Unlock()
}

func (s *Server) noteOutboxWorkerTick(delivered int, failed bool) {
	s.workerState.mu.Lock()
	s.workerState.lastTickAt = time.Now()
	s.workerState.lastDelivered = delivered
	if delivered > 0 {
		s.workerState.deliveredTotal += delivered
	}
	s.workerState.lastTickError = failed
	s.workerState.mu.Unlock()
}

func (s *Server) outboxWorkerSnapshot() map[string]any {
	s.workerState.mu.Lock()
	defer s.workerState.mu.Unlock()
	snap := map[string]any{
		"enabled":             s.workerState.enabled,
		"interval_sec":        int(s.workerState.interval.Seconds()),
		"last_tick_error":     s.workerState.lastTickError,
		"last_tick_delivered": s.workerState.lastDelivered,
		"delivered_total":     s.workerState.deliveredTotal,
		"instance_id":         s.workerState.instanceID,
		"configured_leader":   s.workerState.configuredLeader,
		"skipped_ticks":       s.workerState.skippedTicks,
		"last_skip_reason":    s.workerState.lastSkipReason,
	}
	if !s.workerState.lastTickAt.IsZero() {
		snap["last_tick_at"] = s.workerState.lastTickAt.UTC().Format(time.RFC3339Nano)
	}
	return snap
}
