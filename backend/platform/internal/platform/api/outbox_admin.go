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
	if err := ctx.Err(); err != nil {
		return 0, err
	}
	now := time.Now()
	deliver := s.outboxDeliverer(ctx)
	if deliver == nil {
		// Validation-mode completion still requires the referenced audit row.
		// Operational reads omit audit history on relational backends, so use
		// the full controlled update path for this no-network branch.
		e := s.Store.UpdateContext(ctx, func(st *app.State) error {
			delivered = app.FlushOutboxEntries(st, now, nil)
			return nil
		})
		if e != nil {
			return 0, e
		}
		return delivered, nil
	}
	// The flush planner must resolve each outbox row's referenced audit event
	// to build the HTTP payload. Operational reads intentionally omit audit
	// history on relational backends, so use the full read snapshot here.
	st := s.Store.Read()
	jobs := s.planOutboxFlush(st, now)
	outcomes := map[string]bool{}
	errors := map[string]error{}
	for _, job := range jobs {
		if ctx.Err() != nil {
			break
		}
		if deliver == nil {
			outcomes[job.outboxID] = true
			continue
		}
		ok, derr := deliver(job.entry, job.audit)
		outcomes[job.outboxID] = ok && derr == nil
		errors[job.outboxID] = derr
	}
	if ctx.Err() != nil && len(outcomes) == 0 {
		return 0, ctx.Err()
	}
	nowStamp := now.UTC().Format(time.RFC3339Nano)
	// Persist known network outcomes even if the
	// request/worker was canceled, without extending network dispatch lifetime.
	commitCtx, cancel := context.WithTimeout(context.WithoutCancel(ctx), 5*time.Second)
	defer cancel()
	e := s.Store.UpdateOperationalContext(commitCtx, func(st *app.State) error {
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
			if ctx.Err() != nil {
				continue // Do not advance unattempted/orphan rows after interruption.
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
	if e != nil {
		return 0, e
	}
	return delivered, ctx.Err()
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
