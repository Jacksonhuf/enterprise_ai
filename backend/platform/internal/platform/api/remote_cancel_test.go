package api

import "testing"

func TestProjectRemoteCancelStatus(t *testing.T) {
	for _, status := range []string{"ACCEPTED", "CANCELED", "ALREADY_TERMINAL", "NOT_SUPPORTED"} {
		if got := projectRemoteCancelResponse([]byte(`{"status":"` + status + `"}`), "exec-1").Status; got != status {
			t.Fatalf("status=%q want %q", got, status)
		}
	}
	for _, raw := range [][]byte{
		[]byte(`{"status":"CANCEL_ACCEPTED"}`),
		[]byte(`{"status":"UNEXPECTED"}`),
		[]byte(`{"status":`),
	} {
		if got := projectRemoteCancelResponse(raw, "exec-1").Status; got != "UNKNOWN" {
			t.Fatalf("malformed/legacy cancellation must remain UNKNOWN, got %q", got)
		}
	}
}

func TestProjectRemoteCancelCorrelation(t *testing.T) {
	projection := projectRemoteCancelResponse(
		[]byte(`{"status":"ACCEPTED","cancel_request_id":"cancel_request_1","target_id":"exec-1"}`),
		"exec-1",
	)
	if projection.Status != "ACCEPTED" ||
		projection.CancelRequestID != "cancel_request_1" ||
		projection.TargetID != "exec-1" {
		t.Fatalf("unexpected projection: %+v", projection)
	}

	mismatch := projectRemoteCancelResponse(
		[]byte(`{"status":"ACCEPTED","cancel_request_id":"cancel_request_1","target_id":"other-exec"}`),
		"exec-1",
	)
	if mismatch.Status != "UNKNOWN" ||
		mismatch.CancelRequestID != "" ||
		mismatch.TargetID != "" {
		t.Fatalf("target mismatch must fail closed: %+v", mismatch)
	}
}
