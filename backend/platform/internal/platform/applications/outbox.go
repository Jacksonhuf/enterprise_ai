package applications

import "encoding/json"

// OutboxEntry is a durable pending delivery created in the same commit as business state (R13 seed).
type OutboxEntry struct {
	ID            string          `json:"outbox_id"`
	TenantID      string          `json:"tenant_id"`
	Kind          string          `json:"kind"`
	TargetPath    string          `json:"target_path"`
	RefEventID    string          `json:"ref_event_id"`
	Payload       json.RawMessage `json:"payload"`
	Status        string          `json:"status"`
	Attempts      int             `json:"attempts"`
	NextAttemptAt string          `json:"next_attempt_at"`
	CreatedAt     string          `json:"created_at"`
}

// EnqueueAuditMirror records a pending forward for a committed audit row (JSON store path).
func EnqueueAuditMirror(st *State, ev Event, targetPath string) {
	if st.Outbox == nil {
		st.Outbox = []OutboxEntry{}
	}
	payload, _ := json.Marshal(map[string]string{
		"event_id":     ev.ID,
		"action":       ev.Action,
		"resource_id":  ev.ResourceID,
		"execution_id": ev.ExecutionID,
		"outcome":      ev.Outcome,
	})
	st.Outbox = append(st.Outbox, OutboxEntry{
		ID:            ID("outbox"),
		TenantID:      ev.TenantID,
		Kind:          "audit.mirror",
		TargetPath:    targetPath,
		RefEventID:    ev.ID,
		Payload:       payload,
		Status:        "PENDING",
		Attempts:      0,
		NextAttemptAt: Now(),
		CreatedAt:     Now(),
	})
}