package applications

import (
	"strings"
	"time"
)

// OutboxDeliverFunc attempts HTTP (or other) delivery for a pending outbox row.
type OutboxDeliverFunc func(entry OutboxEntry, audit Event) (delivered bool, err error)

func auditByID(st *State, eventID string) (Event, bool) {
	for _, ev := range st.Audit {
		if ev.ID == eventID {
			return ev, true
		}
	}
	return Event{}, false
}

// FlushOutboxEntries applies pending deliveries (R13). When deliver is nil, audit.mirror
// completes locally once the referenced audit row exists (validation mode).
func FlushOutboxEntries(st *State, now time.Time, deliver OutboxDeliverFunc) int {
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
			ev, ok := auditByID(st, e.RefEventID)
			if !ok {
				e.Attempts++
				backoff := time.Duration(min(60, 1<<min(e.Attempts, 6))) * time.Second
				e.NextAttemptAt = now.Add(backoff).UTC().Format(time.RFC3339Nano)
				continue
			}
			okDeliver := false
			if deliver != nil {
				var err error
				okDeliver, err = deliver(*e, ev)
				if err != nil {
					e.Attempts++
					backoff := time.Duration(min(60, 1<<min(e.Attempts, 6))) * time.Second
					e.NextAttemptAt = now.Add(backoff).UTC().Format(time.RFC3339Nano)
					continue
				}
			} else {
				okDeliver = true
			}
			if okDeliver {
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