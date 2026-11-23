package applications

// IngressReceiptKey is the state.Receipts key for a producer G audit mirror.
func IngressReceiptKey(eventID string) string {
	return "42:audit-events:G:" + eventID
}

// IngressReceiptForAudit reports whether event_id has an ingress receipt (mirror delivered).
func IngressReceiptForAudit(st State, eventID string) (present bool) {
	if eventID == "" {
		return false
	}
	digest, ok := st.Receipts[IngressReceiptKey(eventID)]
	return ok && digest != ""
}