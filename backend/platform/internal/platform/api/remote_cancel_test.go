package api

import (
	"errors"
	"net/url"
	"testing"
)

func TestProjectRemoteCancelStatus(t *testing.T) {
	for _, status := range []string{"ACCEPTED", "CANCELED", "ALREADY_TERMINAL", "NOT_SUPPORTED"} {
		if got := projectRemoteCancelResponse([]byte(`{"status":"`+status+`"}`), "exec-1").Status; got != status {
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

func TestRemoteCancelRecoveryClassification(t *testing.T) {
	for _, status := range []string{"ACCEPTED", "NOT_SUPPORTED", "UNKNOWN", "UNREACHABLE", "future_status"} {
		if !remoteCancelNeedsRecovery(status) {
			t.Fatalf("%s must preserve recovery state", status)
		}
	}
	for _, status := range []string{"CANCELED", "ALREADY_TERMINAL"} {
		if remoteCancelNeedsRecovery(status) {
			t.Fatalf("%s is terminal and must not require recovery", status)
		}
	}
}

func TestRemoteCancelFailureClassification(t *testing.T) {
	if got := remoteCancelFailureStatus(errors.New("malformed response")); got != "UNKNOWN" {
		t.Fatalf("response received with invalid body=%s", got)
	}
	if got := remoteCancelFailureStatus(&url.Error{Op: "Post", URL: "http://remote", Err: errors.New("connection refused")}); got != "UNREACHABLE" {
		t.Fatalf("transport failure=%s", got)
	}
}
