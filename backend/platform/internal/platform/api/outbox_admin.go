package api

import (
	"context"
	app "github.com/Tencent/WeKnora/internal/platform/applications"
	"net/http"
	"time"
)

func (s *Server) flushOutbox(w http.ResponseWriter, r *http.Request) error {
	p := Principal(r)
	if e := s.requireAdmin(p); e != nil {
		return e
	}
	if s.Store.Dialect() == "mysql" {
		return fail(503, "CAPABILITY_UNAVAILABLE", "关系化 outbox 投递尚未启用")
	}
	delivered := 0
	e := s.Store.UpdateOperationalContext(r.Context(), func(st *app.State) error {
		delivered = app.FlushOutboxEntries(st, time.Now())
		return nil
	})
	if e != nil {
		return e
	}
	pending := 0
	for _, row := range s.Store.ReadOperational().Outbox {
		if row.Status == "PENDING" && row.TenantID == p.TenantID {
			pending++
		}
	}
	Write(w, map[string]any{"delivered": delivered, "pending": pending, "mode": "validation"})
	return nil
}

func (s *Server) flushOutboxBestEffort(ctx context.Context) {
	if s.Store.Dialect() == "mysql" {
		return
	}
	_ = s.Store.UpdateOperationalContext(ctx, func(st *app.State) error {
		app.FlushOutboxEntries(st, time.Now())
		return nil
	})
}