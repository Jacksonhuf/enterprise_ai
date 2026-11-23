package api

import (
	"context"
	app "github.com/Tencent/WeKnora/internal/platform/applications"
	"net/http"
	"strings"
	"time"
)

type outboxFlushJob struct {
	outboxID string
	entry    app.OutboxEntry
	audit    app.Event
}

func (s *Server) planOutboxFlush(st app.State, now time.Time) []outboxFlushJob {
	var jobs []outboxFlushJob
	for _, e := range st.Outbox {
		if e.Status != "PENDING" {
			continue
		}
		if e.NextAttemptAt != "" {
			if t, err := time.Parse(time.RFC3339Nano, strings.ToUpper(e.NextAttemptAt)); err == nil && t.After(now) {
				continue
			}
		}
		if e.Kind != "audit.mirror" {
			continue
		}
		found := false
		var ev app.Event
		for _, row := range st.Audit {
			if row.ID == e.RefEventID {
				ev = row
				found = true
				break
			}
		}
		if !found {
			continue
		}
		jobs = append(jobs, outboxFlushJob{outboxID: e.ID, entry: e, audit: ev})
	}
	return jobs
}

func (s *Server) runOutboxFlush(ctx context.Context) (delivered int, err error) {
	now := time.Now()
	deliver := s.outboxDeliverer(ctx)
	if deliver == nil {
		e := s.Store.UpdateOperationalContext(ctx, func(st *app.State) error {
			delivered = app.FlushOutboxEntries(st, now, nil)
			return nil
		})
		return delivered, e
	}
	st := s.Store.ReadOperational()
	jobs := s.planOutboxFlush(st, now)
	outcomes := map[string]bool{}
	errors := map[string]error{}
	for _, job := range jobs {
		if deliver == nil {
			outcomes[job.outboxID] = true
			continue
		}
		ok, derr := deliver(job.entry, job.audit)
		outcomes[job.outboxID] = ok && derr == nil
		errors[job.outboxID] = derr
	}
	nowStamp := now.UTC().Format(time.RFC3339Nano)
	e := s.Store.UpdateOperationalContext(ctx, func(st *app.State) error {
		for i := range st.Outbox {
			e := &st.Outbox[i]
			if e.Status != "PENDING" {
				continue
			}
			if ok, queued := outcomes[e.ID]; queued {
				if ok {
					e.Status = "DELIVERED"
					e.NextAttemptAt = nowStamp
					delivered++
					continue
				}
				e.Attempts++
				backoff := time.Duration(min(60, 1<<min(e.Attempts, 6))) * time.Second
				e.NextAttemptAt = now.Add(backoff).UTC().Format(time.RFC3339Nano)
				if errors[e.ID] != nil {
					_ = errors[e.ID] // validation: backoff only
				}
				continue
			}
			// not ready in plan (missing audit): apply same backoff as FlushOutboxEntries
			if e.Kind == "audit.mirror" {
				found := false
				for _, row := range st.Audit {
					if row.ID == e.RefEventID {
						found = true
						break
					}
				}
				if !found {
					e.Attempts++
					backoff := time.Duration(min(60, 1<<min(e.Attempts, 6))) * time.Second
					e.NextAttemptAt = now.Add(backoff).UTC().Format(time.RFC3339Nano)
				}
			}
		}
		return nil
	})
	return delivered, e
}

func (s *Server) flushOutbox(w http.ResponseWriter, r *http.Request) error {
	p := Principal(r)
	if e := s.requireAdmin(p); e != nil {
		return e
	}
	delivered, e := s.runOutboxFlush(r.Context())
	if e != nil {
		return e
	}
	if strings.TrimSpace(s.peerDeliveryBase()) != "" {
		s.maybeReconcileAfterFlush(r.Context(), p.TenantID)
	}
	pending := 0
	for _, row := range s.Store.ReadOperational().Outbox {
		if row.Status == "PENDING" && row.TenantID == p.TenantID {
			pending++
		}
	}
	mode := "validation"
	if strings.TrimSpace(s.PlatformURL) != "" {
		mode = "http"
	}
	Write(w, map[string]any{"delivered": delivered, "pending": pending, "mode": mode})
	return nil
}

func (s *Server) flushOutboxBestEffort(ctx context.Context) {
	if s.Store.Dialect() == "mysql" {
		ok, err := s.Store.MySQLOutboxTurnCoCommitEnabled(ctx)
		if err != nil || !ok {
			return
		}
	}
	_, _ = s.runOutboxFlush(ctx)
}