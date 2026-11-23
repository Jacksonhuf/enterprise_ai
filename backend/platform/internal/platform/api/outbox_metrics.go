package api

import (
	"fmt"
	"net/http"
	"strings"
	"time"

	app "github.com/Tencent/WeKnora/internal/platform/applications"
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
	if strings.EqualFold(r.URL.Query().Get("format"), "prometheus") {
		writeOutboxPrometheus(w, pending, delivered, countIngressReceipts(st), reconcile)
		return nil
	}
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

func writeOutboxPrometheus(w http.ResponseWriter, pending, delivered, ingress int, reconcile OutboxReconcileSnapshot) {
	w.Header().Set("Content-Type", "text/plain; version=0.0.4; charset=utf-8")
	var b strings.Builder
	fmt.Fprintf(&b, "# HELP cognara_outbox_pending Pending outbox deliveries\n")
	fmt.Fprintf(&b, "# TYPE cognara_outbox_pending gauge\n")
	fmt.Fprintf(&b, "cognara_outbox_pending %d\n", pending)
	fmt.Fprintf(&b, "# HELP cognara_outbox_delivered Delivered outbox entries\n")
	fmt.Fprintf(&b, "# TYPE cognara_outbox_delivered gauge\n")
	fmt.Fprintf(&b, "cognara_outbox_delivered %d\n", delivered)
	fmt.Fprintf(&b, "# HELP cognara_ingress_receipts_g Ingress receipts for producer G\n")
	fmt.Fprintf(&b, "# TYPE cognara_ingress_receipts_g gauge\n")
	fmt.Fprintf(&b, "cognara_ingress_receipts_g %d\n", ingress)
	reconcileOK := 0
	if !reconcile.At.IsZero() && !reconcile.stale(time.Now(), 15*time.Minute) {
		reconcileOK = 1
		fmt.Fprintf(&b, "# HELP cognara_outbox_reconcile_missing Peer receipt gaps from last reconcile\n")
		fmt.Fprintf(&b, "# TYPE cognara_outbox_reconcile_missing gauge\n")
		fmt.Fprintf(&b, "cognara_outbox_reconcile_missing %d\n", reconcile.Missing)
		fmt.Fprintf(&b, "# HELP cognara_outbox_reconcile_matched Peer receipts matched\n")
		fmt.Fprintf(&b, "# TYPE cognara_outbox_reconcile_matched gauge\n")
		fmt.Fprintf(&b, "cognara_outbox_reconcile_matched %d\n", reconcile.Matched)
	}
	fmt.Fprintf(&b, "# HELP cognara_outbox_reconcile_snapshot_available Whether a fresh reconcile snapshot exists\n")
	fmt.Fprintf(&b, "# TYPE cognara_outbox_reconcile_snapshot_available gauge\n")
	fmt.Fprintf(&b, "cognara_outbox_reconcile_snapshot_available %d\n", reconcileOK)
	w.Write([]byte(b.String()))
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