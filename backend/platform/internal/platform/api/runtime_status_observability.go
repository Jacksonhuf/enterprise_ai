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
		"catalog_compatibility":       catalogCompatibility(s.effectiveCatalogSource()),
	}
	if catalogCompatibility(s.effectiveCatalogSource()) {
		hints["catalog_warning"] = "当前资产目录来自兼容路径，不是目标架构；请切换到 ABC_A4。"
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