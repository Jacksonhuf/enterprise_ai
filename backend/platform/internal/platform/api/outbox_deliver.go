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
		resp, err := client.Do(req)
		if err != nil {
			return false, err
		}
		defer resp.Body.Close()
		b, err := io.ReadAll(io.LimitReader(resp.Body, 1<<20))
		if err != nil {
			return false, err
		}
		if resp.StatusCode < 200 || resp.StatusCode >= 300 {
			return false, fmt.Errorf("outbox mirror HTTP %d: %s", resp.StatusCode, string(b))
		}
		var receipt map[string]any
		if json.Unmarshal(b, &receipt) != nil {
			return false, fmt.Errorf("outbox mirror invalid receipt")
		}
		switch receipt["receipt_status"] {
		case "ACCEPTED", "DUPLICATE":
			return true, nil
		default:
			return false, fmt.Errorf("outbox mirror unexpected receipt %v", receipt["receipt_status"])
		}
	}
}
