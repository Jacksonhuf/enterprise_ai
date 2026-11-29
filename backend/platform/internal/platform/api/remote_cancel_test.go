package api

import "testing"

func TestProjectRemoteCancelStatus(t *testing.T) {
	for _, status := range []string{"ACCEPTED", "CANCELED", "ALREADY_TERMINAL", "NOT_SUPPORTED"} {
		if got := projectRemoteCancelStatus([]byte(`{"status":"` + status + `"}`)); got != status {
			t.Fatalf("status=%q want %q", got, status)
		}
	}
	for _, raw := range [][]byte{
		[]byte(`{"status":"CANCEL_ACCEPTED"}`),
		[]byte(`{"status":"UNEXPECTED"}`),
		[]byte(`{"status":`),
	} {
		if got := projectRemoteCancelStatus(raw); got != "UNKNOWN" {
			t.Fatalf("malformed/legacy cancellation must remain UNKNOWN, got %q", got)
		}
	}
}
