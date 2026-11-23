package applications

import (
	"encoding/json"
	"testing"
)

func TestOutboxLayoutRoundTrip(t *testing.T) {
	entry := OutboxEntry{
		ID: "outbox-test-1", TenantID: "42", Kind: "audit.mirror", TargetPath: "/internal/v1/audit-events",
		RefEventID: "event-1", Payload: json.RawMessage(`{"event_id":"event-1"}`),
		Status: "PENDING", Attempts: 0, NextAttemptAt: Now(), CreatedAt: Now(),
	}
	rawEntry, _ := json.Marshal(entry)
	root, _ := json.Marshal(map[string]any{
		"receipts": []any{},
		"outbox":   []json.RawMessage{rawEntry},
	})
	if err := verifyOutboxLayout(root); err != nil {
		t.Fatal(err)
	}
	layout, err := splitOutboxLayout(root)
	if err != nil || len(layout.Outbox) != 1 {
		t.Fatal(layout, err)
	}
	rebuilt, err := joinOutboxLayout(layout)
	if err != nil || !equalApplicationJSON(root, rebuilt) {
		t.Fatal(err, equalApplicationJSON(root, rebuilt))
	}
}