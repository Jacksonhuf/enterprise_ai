package applications

import (
	"strings"
	"time"
)

func auditPresent(st *State, eventID string) bool {
	for _, ev := range st.Audit {
		if ev.ID == eventID {
			return true
		}
	}
	return false
}

// FlushOutboxEntries applies pending deliveries (R13 seed). audit.mirror completes when audit row exists.
func FlushOutboxEntries(st *State, now time.Time) int {
	if len(st.Outbox) == 0 {
		return 0
	}
	delivered := 0
	nowStamp := now.UTC().Format(time.RFC3339Nano)
	for i := range st.Outbox {
		e := &st.Outbox[i]
		if e.Status != "PENDING" {
			continue
		}
		if e.NextAttemptAt != "" {
			if t, err := time.Parse(time.RFC3339Nano, strings.ToUpper(e.NextAttemptAt)); err == nil && t.After(now) {
				continue
			}
		}
		switch e.Kind {
		case "audit.mirror":
			if auditPresent(st, e.RefEventID) {
				e.Status = "DELIVERED"
				e.NextAttemptAt = nowStamp
				delivered++
				continue
			}
		}
		e.Attempts++
		backoff := time.Duration(min(60, 1<<min(e.Attempts, 6))) * time.Second
		e.NextAttemptAt = now.Add(backoff).UTC().Format(time.RFC3339Nano)
	}
	return delivered
}