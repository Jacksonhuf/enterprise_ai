package applications

import (
	"encoding/json"
	"testing"
)

func TestOutboxDeliveryPatchOnly(t *testing.T) {
	before := OutboxEntry{ID: "ob1", TenantID: "42", Kind: "audit.mirror", Status: "PENDING", Attempts: 0, RefEventID: "ev1", TargetPath: "/internal/v1/audit-events", CreatedAt: Now()}
	after := before
	after.Status = "DELIVERED"
	after.Attempts = 1
	after.NextAttemptAt = Now()
	bRaw, _ := json.Marshal(before)
	aRaw, _ := json.Marshal(after)
	if !outboxDeliveryPatchOnly(bRaw, aRaw) {
		t.Fatal("expected delivery-only patch")
	}
	after.Kind = "other"
	aRaw, _ = json.Marshal(after)
	if outboxDeliveryPatchOnly(bRaw, aRaw) {
		t.Fatal("kind change must not be patch-only")
	}
}