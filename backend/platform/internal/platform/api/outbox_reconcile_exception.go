package api

import (
	"fmt"

	app "github.com/Tencent/WeKnora/internal/platform/applications"
)

const reconcileExceptionID = "gov-outbox-delivery-reconcile"

func (s *Server) syncReconcileException(tenantID string, snap OutboxReconcileSnapshot) {
	if !snap.alert() {
		_ = s.Store.UpdateOperational(func(st *app.State) error {
			for i := range st.Exceptions {
				item := st.Exceptions[i]
				if item["tenant_id"] != tenantID || item["id"] != reconcileExceptionID || item["status"] != "OPEN" {
					continue
				}
				st.Exceptions[i]["status"] = "RESOLVED"
				st.Exceptions[i]["updated_at"] = snap.SampledAt
				st.Exceptions[i]["revision"] = app.ID("exception_revision")
				return nil
			}
			return nil
		})
		return
	}
	name := fmt.Sprintf("投递回执缺口：缺失 %d，不可达 %d", snap.Missing, snap.Unreachable)
	_ = s.Store.UpdateOperational(func(st *app.State) error {
		for i := range st.Exceptions {
			item := st.Exceptions[i]
			if item["tenant_id"] != tenantID || item["id"] != reconcileExceptionID {
				continue
			}
			if item["status"] == "RESOLVED" {
				item["status"] = "OPEN"
				item["occurred_at"] = snap.SampledAt
			}
			if item["status"] != "OPEN" {
				return nil
			}
			st.Exceptions[i]["name"] = name
			st.Exceptions[i]["updated_at"] = snap.SampledAt
			st.Exceptions[i]["revision"] = app.ID("exception_revision")
			st.Exceptions[i]["missing"] = snap.Missing
			st.Exceptions[i]["unreachable"] = snap.Unreachable
			st.Exceptions[i]["peer_base_url"] = snap.PeerBaseURL
			return nil
		}
		st.Exceptions = append(st.Exceptions, map[string]any{
			"id":            reconcileExceptionID,
			"tenant_id":     tenantID,
			"name":          name,
			"module":        "事件投递与审计",
			"route":         "delivery_reconcile",
			"code":          "DELIVERY_RECEIPT_GAP",
			"status":        "OPEN",
			"revision":      app.ID("exception_revision"),
			"occurred_at":   snap.SampledAt,
			"updated_at":    snap.SampledAt,
			"missing":       snap.Missing,
			"unreachable":   snap.Unreachable,
			"peer_base_url": snap.PeerBaseURL,
		})
		return nil
	})
}
