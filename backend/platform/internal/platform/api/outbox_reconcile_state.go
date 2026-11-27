package api

import (
	"context"
	"os"
	"strings"
	"sync"
	"time"

	app "github.com/Tencent/WeKnora/internal/platform/applications"
)

func osGetenvBool(key string) bool {
	v := strings.TrimSpace(os.Getenv(key))
	return v == "1" || strings.EqualFold(v, "true")
}

// OutboxReconcileSnapshot is the last peer delivery probe for governance/ready.
type OutboxReconcileSnapshot struct {
	PeerBaseURL string    `json:"peer_base_url"`
	TenantID    string    `json:"tenant_id"`
	Checked     int       `json:"checked"`
	Matched     int       `json:"matched"`
	Missing     int       `json:"missing"`
	Unreachable int       `json:"unreachable"`
	SampledAt   string    `json:"sampled_at"`
	At          time.Time `json:"-"`
}

func (s OutboxReconcileSnapshot) stale(now time.Time, maxAge time.Duration) bool {
	if s.At.IsZero() {
		return true
	}
	return now.Sub(s.At) > maxAge
}

func (s OutboxReconcileSnapshot) alert() bool {
	return s.Missing > 0 || s.Unreachable > 0
}

type reconcileState struct {
	mu   sync.Mutex
	last OutboxReconcileSnapshot
}

func (rs *reconcileState) set(snap OutboxReconcileSnapshot) {
	rs.mu.Lock()
	rs.last = snap
	rs.mu.Unlock()
}

func (rs *reconcileState) get() OutboxReconcileSnapshot {
	rs.mu.Lock()
	defer rs.mu.Unlock()
	return rs.last
}

type outboxReconcileRow struct {
	OutboxID   string `json:"outbox_id"`
	RefEventID string `json:"ref_event_id"`
	Status     string `json:"status"`
	Peer       string `json:"peer_receipt"`
}

func (s *Server) buildOutboxReconcileReport(ctx context.Context, peer, tenantID string) OutboxReconcileSnapshot {
	snap, _ := s.sampleOutboxReconcile(ctx, peer, tenantID)
	return snap
}

// One local snapshot and one observation per eligible row feed both projections.
// Peer observations are sequential, not an atomic snapshot across remote systems.
func (s *Server) sampleOutboxReconcile(ctx context.Context, peer, tenantID string) (OutboxReconcileSnapshot, []outboxReconcileRow) {
	st := s.Store.ReadOperational()
	snap := OutboxReconcileSnapshot{
		PeerBaseURL: peer, TenantID: tenantID, SampledAt: app.Now(), At: time.Now(),
	}
	var rows []outboxReconcileRow
	for _, item := range st.Outbox {
		if item.TenantID != tenantID || item.Kind != "audit.mirror" {
			continue
		}
		row := outboxReconcileRow{item.ID, item.RefEventID, item.Status, "SKIPPED"}
		if item.Status == "DELIVERED" && item.RefEventID != "" {
			snap.Checked++
			ok, err := s.probePeerReceipt(ctx, peer, item.RefEventID)
			switch {
			case err != nil:
				snap.Unreachable++
				row.Peer = "UNREACHABLE"
			case ok:
				snap.Matched++
				row.Peer = "PRESENT"
			default:
				snap.Missing++
				row.Peer = "MISSING"
			}
		}
		rows = append(rows, row)
	}
	return snap, rows
}

func (s *Server) maybeReconcileAfterFlush(ctx context.Context, tenantID string) {
	if ctx.Err() != nil {
		return
	}
	peer := s.peerDeliveryBase()
	if peer == "" {
		return
	}
	probeCtx, cancel := context.WithTimeout(ctx, 10*time.Second)
	defer cancel()
	snap := s.buildOutboxReconcileReport(probeCtx, peer, tenantID)
	if ctx.Err() != nil {
		return // An interrupted observer must not replace the last completed snapshot.
	}
	s.reconcileState.set(snap)
	s.syncReconcileException(tenantID, snap)
}

func (s *Server) reconcileFailReadyEnabled() bool {
	return osGetenvBool("COGNARA_OUTBOX_RECONCILE_FAIL_READY")
}
