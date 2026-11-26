package api

import (
	"bytes"
	"context"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"strings"
	"time"

	app "github.com/Tencent/WeKnora/internal/platform/applications"
)

func (s *Server) outboxDeliverer(ctx context.Context) app.OutboxDeliverFunc {
	base := strings.TrimSpace(s.PlatformURL)
	if base == "" {
		return nil
	}
	token := s.ServiceToken
	return func(entry app.OutboxEntry, audit app.Event) (bool, error) {
		if strings.TrimSpace(token) == "" {
			return false, fmt.Errorf("service authentication unavailable")
		}
		requestCtx, cancel := context.WithTimeout(ctx, 10*time.Second)
		defer cancel()
		path := entry.TargetPath
		if path == "" {
			path = "/internal/v1/audit-events"
		}
		body := app.BuildAuditMirrorInboundEvent(audit)
		raw, err := json.Marshal(body)
		if err != nil {
			return false, err
		}
		req, err := http.NewRequestWithContext(requestCtx, http.MethodPost, strings.TrimRight(base, "/")+path, bytes.NewReader(raw))
		if err != nil {
			return false, err
		}
		req.Header.Set("Content-Type", "application/json")
		req.Header.Set("Authorization", "Bearer "+token)
		req.Header.Set("Idempotency-Key", audit.ID)
		client := http.DefaultClient
		if client == nil {
			client = &http.Client{Timeout: 10 * time.Second}
		}
		// A redirect is not an EventReceipt and must not forward service credentials.
		deliveryClient := *client
		deliveryClient.CheckRedirect = func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse }
		resp, err := deliveryClient.Do(req)
		if err != nil {
			return false, err
		}
		defer resp.Body.Close()
		if resp.StatusCode != http.StatusOK {
			return false, fmt.Errorf("outbox mirror HTTP %d", resp.StatusCode)
		}
		b, err := io.ReadAll(io.LimitReader(resp.Body, (1<<20)+1))
		if err != nil {
			return false, err
		}
		if len(b) > 1<<20 || !validOutboxMirrorReceipt(b, audit.ID) {
			return false, fmt.Errorf("outbox mirror invalid receipt")
		}
		return true, nil
	}
}

// EventReceipt is exactly one object bound to the original event. Duplicate
// members are rejected rather than relying on a JSON parser's last-value rule.
func validOutboxMirrorReceipt(body []byte, eventID string) bool {
	fields, ok := decodeOutboxReceiptFields(body, "event_id", "receipt_status")
	return ok && eventID != "" && fields["event_id"] == eventID &&
		(fields["receipt_status"] == "ACCEPTED" || fields["receipt_status"] == "DUPLICATE")
}

func decodeOutboxReceiptFields(body []byte, names ...string) (map[string]string, bool) {
	allowed := map[string]bool{}
	for _, name := range names {
		allowed[name] = true
	}
	d := json.NewDecoder(bytes.NewReader(body))
	open, err := d.Token()
	if err != nil || open != json.Delim('{') {
		return nil, false
	}
	fields := map[string]string{}
	for d.More() {
		token, err := d.Token()
		key, ok := token.(string)
		if err != nil || !ok || !allowed[key] {
			return nil, false
		}
		if _, exists := fields[key]; exists {
			return nil, false
		}
		var value string
		if d.Decode(&value) != nil {
			return nil, false
		}
		fields[key] = value
	}
	close, err := d.Token()
	if err != nil || close != json.Delim('}') {
		return nil, false
	}
	var extra any
	return fields, d.Decode(&extra) == io.EOF && len(fields) == len(allowed)
}
