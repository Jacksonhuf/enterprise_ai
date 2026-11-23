package api

import (
	app "github.com/Tencent/WeKnora/internal/platform/applications"
	"net/http"
	"time"
)

func (s *Server) outboxMetrics(w http.ResponseWriter, r *http.Request) error {
	if r.Header.Get("Authorization") != "Bearer "+s.ServiceToken {
		return fail(401, "AUTHENTICATION_REQUIRED", "服务凭据无效")
	}
	st := s.Store.ReadOperational()
	pending, delivered := 0, 0
	for _, row := range st.Outbox {
		switch row.Status {
		case "PENDING":
			pending++
		case "DELIVERED":
			delivered++
		}
	}
	reconcile := s.reconcileState.get()
	payload := map[string]any{
		"sampled_at":          app.Now(),
		"outbox_pending":      pending,
		"outbox_delivered":    delivered,
		"ingress_receipts_g":  countIngressReceipts(st),
		"reconcile_available": !reconcile.At.IsZero() && !reconcile.stale(time.Now(), 15*time.Minute),
	}
	if payload["reconcile_available"].(bool) {
		payload["reconcile_matched"] = reconcile.Matched
		payload["reconcile_missing"] = reconcile.Missing
		payload["reconcile_unreachable"] = reconcile.Unreachable
		payload["reconcile_alert"] = reconcile.alert()
		payload["reconcile_sampled_at"] = reconcile.SampledAt
	}
	Write(w, payload)
	return nil
}

func countIngressReceipts(st app.State) int {
	n := 0
	prefix := "42:audit-events:G:"
	for k := range st.Receipts {
		if len(k) > len(prefix) && k[:len(prefix)] == prefix {
			n++
		}
	}
	return n
}