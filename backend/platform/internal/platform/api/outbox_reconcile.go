package api

import (
	"context"
	"fmt"
	"io"
	"net/http"
	"strings"
	"time"
)

func (s *Server) peerDeliveryBase() string {
	if strings.TrimSpace(s.PeerDeliveryURL) != "" {
		return strings.TrimSpace(s.PeerDeliveryURL)
	}
	return strings.TrimSpace(s.PlatformURL)
}

func (s *Server) reconcileOutbox(w http.ResponseWriter, r *http.Request) error {
	p := Principal(r)
	if e := s.requireAdmin(p); e != nil {
		return e
	}
	var req struct {
		PeerBaseURL string `json:"peer_base_url"`
	}
	if r.Body != nil && r.ContentLength != 0 {
		if e := Decode(r, &req); e != nil {
			return e
		}
	}
	peer := strings.TrimSpace(req.PeerBaseURL)
	if peer == "" {
		peer = s.peerDeliveryBase()
	}
	if peer == "" {
		return fail(400, "INVALID_REQUEST", "请提供 peer_base_url 或配置 PlatformURL/OutboxPeerURL")
	}
	ctx, cancel := context.WithTimeout(r.Context(), 10*time.Second)
	defer cancel()
	snap := s.buildOutboxReconcileReport(ctx, peer, p.TenantID)
	s.reconcileState.set(snap)
	s.syncReconcileException(p.TenantID, snap)
	st := s.Store.ReadOperational()
	type row struct {
		OutboxID   string `json:"outbox_id"`
		RefEventID string `json:"ref_event_id"`
		Status     string `json:"status"`
		Peer       string `json:"peer_receipt"`
	}
	var rows []row
	for _, item := range st.Outbox {
		if item.TenantID != p.TenantID || item.Kind != "audit.mirror" {
			continue
		}
		peerStatus := "SKIPPED"
		if item.Status == "DELIVERED" && item.RefEventID != "" {
			ok, err := s.probePeerReceipt(ctx, peer, item.RefEventID)
			if err != nil {
				peerStatus = "UNREACHABLE"
			} else if ok {
				peerStatus = "PRESENT"
			} else {
				peerStatus = "MISSING"
			}
		}
		rows = append(rows, row{item.ID, item.RefEventID, item.Status, peerStatus})
	}
	alert := snap.alert()
	Write(w, map[string]any{
		"peer_base_url": peer, "checked": snap.Checked, "matched": snap.Matched,
		"missing": snap.Missing, "unreachable": snap.Unreachable, "reconcile_alert": alert,
		"items": rows, "sampled_at": snap.SampledAt,
	})
	return nil
}

func (s *Server) probePeerReceipt(ctx context.Context, base, eventID string) (bool, error) {
	if strings.TrimSpace(s.ServiceToken) == "" {
		return false, fmt.Errorf("service authentication unavailable")
	}
	requestCtx, cancel := context.WithTimeout(ctx, 10*time.Second)
	defer cancel()
	url := strings.TrimRight(base, "/") + "/internal/v1/delivery-receipts/" + eventID
	req, err := http.NewRequestWithContext(requestCtx, http.MethodGet, url, nil)
	if err != nil {
		return false, err
	}
	req.Header.Set("Authorization", "Bearer "+s.ServiceToken)
	client := http.DefaultClient
	if client == nil {
		client = &http.Client{}
	}
	probeClient := *client
	probeClient.CheckRedirect = func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse }
	resp, err := probeClient.Do(req)
	if err != nil {
		return false, err
	}
	defer resp.Body.Close()
	if resp.StatusCode == http.StatusNotFound {
		return false, nil
	}
	if resp.StatusCode != http.StatusOK {
		return false, fmt.Errorf("peer probe HTTP %d", resp.StatusCode)
	}
	body, err := io.ReadAll(io.LimitReader(resp.Body, (1<<20)+1))
	if err != nil {
		return false, err
	}
	fields, valid := decodeOutboxReceiptFields(body, "event_id", "receipt_status", "producer")
	if len(body) > 1<<20 || !valid || eventID == "" || fields["event_id"] != eventID ||
		fields["receipt_status"] != "PRESENT" || fields["producer"] != "G" {
		return false, fmt.Errorf("invalid peer receipt response")
	}
	return true, nil
}
