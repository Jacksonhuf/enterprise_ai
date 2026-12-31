package runtime

import (
	"errors"
	"net/http"
	"slices"

	app "github.com/Tencent/WeKnora/internal/platform/applications"
	"github.com/Tencent/WeKnora/internal/platform/connectors/abc"
)

const (
	outcomeDiscovery = "DISCOVERY"
	outcomeContext   = "CONTEXT"
	outcomeExecution = "EXECUTION"
	outcomeService   = "SERVICE"
)

func (t *serviceTool) noteOutcome(kind, status, executionID string) {
	t.addOutcome(app.ToolOutcome{Kind: kind, Status: status, ExecutionID: executionID})
}

func (t *serviceTool) noteExecution(assetID, status, executionID string) {
	t.addOutcome(app.ToolOutcome{Kind: outcomeExecution, Status: status, ExecutionID: executionID, AssetID: assetID})
}

func (t *serviceTool) addOutcome(next app.ToolOutcome) {
	t.mu.Lock()
	defer t.mu.Unlock()
	for _, seen := range t.outcomes {
		if seen == next {
			return
		}
	}
	t.outcomes = append(t.outcomes, next)
}

// clearNoMatch drops an earlier empty search once a later one finds assets.
func (t *serviceTool) clearNoMatch() {
	t.mu.Lock()
	defer t.mu.Unlock()
	t.outcomes = slices.DeleteFunc(t.outcomes, func(o app.ToolOutcome) bool { return o.Status == app.OutcomeNoMatch })
}

func (t *serviceTool) refuse(kind, status, message string) (*ToolResult, error) {
	t.noteOutcome(kind, status, "")
	return &ToolResult{Success: false, Output: message}, nil
}

// refuseA4 classifies a failed A4 read. Invalid model arguments are left to the model loop.
func (t *serviceTool) refuseA4(kind string, err error, message string) (*ToolResult, error) {
	if errors.Is(err, abc.ErrInvalidContextOptions) {
		return &ToolResult{Success: false, Output: message}, nil
	}
	status := app.OutcomeFailure
	var remote *abc.RemoteError
	if errors.As(err, &remote) {
		switch remote.Status {
		case http.StatusBadRequest, http.StatusRequestEntityTooLarge:
			return &ToolResult{Success: false, Output: message}, nil
		case http.StatusUnauthorized, http.StatusForbidden:
			status = app.OutcomeDenied
		case http.StatusNotFound:
			status = app.OutcomeUnavailable
		case http.StatusConflict:
			status = app.OutcomeConflict
		}
	}
	return t.refuse(kind, status, message)
}

func rejectionOutcome(status int, code string) string {
	switch {
	case status == http.StatusUnauthorized || status == http.StatusForbidden ||
		code == "AUTHORIZATION_DENIED" || code == "AUTHENTICATION_REQUIRED":
		return app.OutcomeDenied
	case status == http.StatusNotFound || code == "ASSET_UNAVAILABLE":
		return app.OutcomeUnavailable
	case status == http.StatusConflict:
		return app.OutcomeConflict
	case code == "CAPABILITY_UNAVAILABLE":
		return app.OutcomeNotReady
	}
	return app.OutcomeRejected
}

func (t *serviceTool) noteRejection(kind string, err error) {
	var rejection *ToolRejectedError
	if errors.As(err, &rejection) {
		t.noteOutcome(kind, rejectionOutcome(rejection.Status, rejection.Code), "")
	}
}

func receiptKind(call app.ToolCallReceipt) string {
	if call.Operation == "SERVICE_EXECUTION" {
		return outcomeService
	}
	return outcomeExecution
}

func RecoveredRejection(call app.ToolCallReceipt) app.ToolOutcome {
	return app.ToolOutcome{Kind: receiptKind(call), Status: rejectionOutcome(call.ResponseStatus, call.ErrorCode)}
}

func RecoveredOutcome(call app.ToolCallReceipt, status, executionID string) app.ToolOutcome {
	out := app.ToolOutcome{Kind: receiptKind(call), Status: status, ExecutionID: executionID}
	if out.Kind == outcomeExecution {
		out.AssetID = call.ResourceID
	}
	return out
}
