package api

import (
	"strings"
	"time"
)

func (s *Server) observabilityHints() map[string]any {
	reconcile := s.reconcileState.get()
	hints := map[string]any{
		"outbox_metrics_json":         "/internal/v1/outbox-metrics",
		"outbox_metrics_prometheus":   "/internal/v1/outbox-metrics?format=prometheus",
		"outbox_worker_interval_sec":  ParseOutboxFlushInterval().Seconds(),
		"outbox_reconcile_fail_ready": s.reconcileFailReadyEnabled(),
		"outbox_worker":               s.outboxWorkerSnapshot(),
		"catalog_source":              s.effectiveCatalogSource(),
	}
	if s.Client != nil && strings.TrimSpace(s.Client.BaseURL) != "" {
		hints["cognitive_url"] = s.Client.BaseURL
	}
	if !reconcile.At.IsZero() && !reconcile.stale(time.Now(), 15*time.Minute) {
		hints["delivery_reconcile"] = map[string]any{
			"matched":    reconcile.Matched,
			"missing":    reconcile.Missing,
			"unreachable": reconcile.Unreachable,
			"alert":      reconcile.alert(),
			"sampled_at": reconcile.SampledAt,
		}
	}
	return hints
}