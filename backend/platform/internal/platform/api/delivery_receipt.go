package api

import (
	app "github.com/Tencent/WeKnora/internal/platform/applications"
	"net/http"
)

func (s *Server) deliveryReceipt(w http.ResponseWriter, r *http.Request) error {
	id := r.PathValue("event_id")
	st := s.Store.ReadOperational()
	if !app.IngressReceiptForAudit(st, id) {
		return fail(404, "ASSET_UNAVAILABLE", "未发现该事件的投递回执")
	}
	Write(w, map[string]any{"event_id": id, "receipt_status": "PRESENT", "producer": "G"})
	return nil
}