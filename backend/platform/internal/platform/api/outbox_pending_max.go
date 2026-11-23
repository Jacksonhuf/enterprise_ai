package api

import (
	"os"
	"strconv"
)

func (s *Server) outboxPendingLimit() (max int, enabled bool) {
	raw := os.Getenv("COGNARA_OUTBOX_PENDING_MAX")
	if raw == "" {
		return 0, false
	}
	n, err := strconv.Atoi(raw)
	if err != nil || n < 0 {
		return 0, false
	}
	return n, true
}