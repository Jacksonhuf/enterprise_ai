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

// BuildAuditMirrorInboundEvent maps a committed F/G audit row to FGX-10 ingress (producer G).
func BuildAuditMirrorInboundEvent(ev Event) map[string]any {
	correlation := map[string]any{}
	if ev.ExecutionID != "" {
		correlation["execution_id"] = ev.ExecutionID
	}
	if ev.RequestID != "" {
		correlation["turn_id"] = ev.RequestID
	}
	body := map[string]any{
		"event_id":    ev.ID,
		"event_type":  "application.turn.completed",
		"occurred_at": ev.OccurredAt,
		"producer":    "G",
		"subject": map[string]any{
			"tenant_id":     ev.TenantID,
			"actor_user_id": ev.ActorID,
			"client_id":     ev.ClientID,
		},
		"resource": map[string]any{"type": "APPLICATION", "id": ev.ResourceID},
		"action":   ev.Action,
		"outcome":  ev.Outcome,
	}
	if len(correlation) > 0 {
		body["correlation"] = correlation
	} else {
		body["correlation"] = map[string]any{}
	}
	return body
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