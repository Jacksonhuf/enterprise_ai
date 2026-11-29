package api

import (
	"encoding/json"
	"errors"
	"net/url"
)

type remoteCancelResponse struct {
	Status          string `json:"status"`
	CancelRequestID string `json:"cancel_request_id"`
	TargetID        string `json:"target_id"`
}

type remoteCancelProjection struct {
	Status          string
	CancelRequestID string
	TargetID        string
}

func remoteCancelNeedsRecovery(status string) bool {
	switch status {
	case "CANCELED", "ALREADY_TERMINAL":
		return false
	case "ACCEPTED", "NOT_SUPPORTED", "UNKNOWN", "UNREACHABLE":
		return true
	default:
		return true
	}
}

func remoteCancelFailureStatus(err error) string {
	var transportError *url.Error
	if errors.As(err, &transportError) {
		return "UNREACHABLE"
	}
	// A response was received but could not be projected. This is unknown,
	// not proof that the remote service was unreachable.
	return "UNKNOWN"
}

func projectRemoteCancelResponse(raw []byte, executionID string) remoteCancelProjection {
	var response remoteCancelResponse
	if json.Unmarshal(raw, &response) == nil {
		switch response.Status {
		case "ACCEPTED", "CANCELED", "ALREADY_TERMINAL", "NOT_SUPPORTED":
			projection := remoteCancelProjection{Status: response.Status}
			if response.CancelRequestID != "" &&
				validRequestID.MatchString(response.CancelRequestID) {
				projection.CancelRequestID = response.CancelRequestID
			}
			if response.TargetID != "" {
				if response.TargetID != executionID {
					return remoteCancelProjection{Status: "UNKNOWN"}
				}
				projection.TargetID = response.TargetID
			}
			return projection
		}
	}
	return remoteCancelProjection{Status: "UNKNOWN"}
}
