package runtime

import (
	"context"
	"crypto/sha256"
	"encoding/json"
	"errors"
	"fmt"
	"net/http"
	"strings"
	"time"

	app "github.com/Tencent/WeKnora/internal/platform/applications"
	"github.com/Tencent/WeKnora/internal/platform/connectors/cognitive"
)

type uncertainDispatchError struct {
	cause error
}

func (e *uncertainDispatchError) Error() string { return e.cause.Error() }
func (e *uncertainDispatchError) Unwrap() error { return e.cause }

type ToolRejectedError struct {
	Status int
	Code   string
}

func (e *ToolRejectedError) Error() string {
	return fmt.Sprintf("controlled tool request rejected with status %d", e.Status)
}

func terminalRemoteRejection(status int) bool {
	return status >= 400 && status < 500 && status != http.StatusRequestTimeout && status != http.StatusTooManyRequests
}

func remoteToolRejection(remote *cognitive.RemoteError) *ToolRejectedError {
	if !terminalRemoteRejection(remote.Status) {
		return nil
	}
	var payload struct {
		Error struct {
			Code      string `json:"code"`
			Retryable bool   `json:"retryable"`
		} `json:"error"`
	}
	code := "TOOL_REJECTED"
	if json.Unmarshal([]byte(remote.Body), &payload) == nil {
		if payload.Error.Retryable || ambiguousRejectionCode(payload.Error.Code) {
			return nil
		}
		switch payload.Error.Code {
		case "INVALID_REQUEST", "AUTHENTICATION_REQUIRED", "AUTHORIZATION_DENIED", "ASSET_UNAVAILABLE", "VERSION_INCOMPATIBLE", "IDEMPOTENCY_CONFLICT", "CAPABILITY_UNAVAILABLE":
			code = payload.Error.Code
		}
	}
	// An unclassified conflict might be an in-flight or already-accepted
	// request, not a definitive rejection of this attempt.
	if remote.Status == http.StatusConflict && code == "TOOL_REJECTED" {
		return nil
	}
	return &ToolRejectedError{Status: remote.Status, Code: code}
}

func ambiguousRejectionCode(code string) bool {
	switch code {
	case "REFERENCE_NOT_READY", "EXECUTION_TIMEOUT", "EXECUTION_ERROR", "INTERNAL_ERROR", "RESOURCE_LIMIT_EXCEEDED":
		return true
	}
	return false
}

func validToolRejection(status int, code string) bool {
	if !terminalRemoteRejection(status) {
		return false
	}
	switch code {
	case "INVALID_REQUEST", "AUTHENTICATION_REQUIRED", "AUTHORIZATION_DENIED", "ASSET_UNAVAILABLE", "VERSION_INCOMPATIBLE", "IDEMPOTENCY_CONFLICT", "CAPABILITY_UNAVAILABLE", "TOOL_REJECTED":
		return true
	}
	return false
}

// IsTerminalToolRejection distinguishes a checkpointed denial from outcomes
// for which the caller must still reconcile the original idempotency key.
func IsTerminalToolRejection(call app.ToolCallReceipt) bool {
	return call.State == "REJECTED" && validToolRejection(call.ResponseStatus, call.ErrorCode)
}

func knownExecutionResultStatus(status string) bool {
	switch status {
	case "SUCCESS", "EMPTY", "PARTIAL", "FAILED":
		return true
	}
	return false
}

func planStepStatusForExecution(status string) string {
	switch status {
	case "SUCCESS":
		return app.PlanStepSucceeded
	case "EMPTY":
		return app.PlanStepEmpty
	case "PARTIAL":
		return app.PlanStepPartial
	default:
		return app.PlanStepFailed
	}
}

func directExecutionAnswer(assetID, executionID, status string, result json.RawMessage) json.RawMessage {
	answer, _ := json.Marshal(map[string]any{
		"status": status, "result": result, "target_asset_id": assetID,
		"step_executions": []map[string]string{{"execution_id": executionID}},
	})
	return answer
}

// ExecutionReceiptStatus identifies verified typed 2xx outcomes. Older
// successful receipts predate the status marker and have neither field set.
func ExecutionReceiptStatus(call app.ToolCallReceipt) string {
	if call.State != "RESPONSE_RECEIVED" {
		return ""
	}
	if call.ResponseStatus == 0 && call.ErrorCode == "" {
		return "SUCCESS"
	}
	if call.ResponseStatus == http.StatusOK && knownExecutionResultStatus(call.ErrorCode) && call.ErrorCode != "SUCCESS" {
		return call.ErrorCode
	}
	return ""
}

// VerifiedExecutionResultStatus checks the terminal response shape before it
// can be checkpointed or used as model evidence. A JSON body alone is not proof.
func VerifiedExecutionResultStatus(raw json.RawMessage, operation string) string {
	var execution struct {
		Status    string `json:"status"`
		ID        string `json:"execution_id"`
		ServiceID string `json:"service_execution_id"`
		Steps     []struct {
			ID string `json:"execution_id"`
		} `json:"step_executions"`
		PartialReason string `json:"partial_reason"`
		Error         *struct {
			Code string `json:"code"`
		} `json:"error"`
	}
	if json.Unmarshal(raw, &execution) != nil || !knownExecutionResultStatus(execution.Status) {
		return ""
	}
	switch operation {
	case "DIRECT_EXECUTION":
		if strings.TrimSpace(execution.ID) == "" {
			return ""
		}
	case "SERVICE_EXECUTION":
		if len(execution.Steps) == 0 && (execution.Status == "SUCCESS" || strings.TrimSpace(execution.ServiceID) == "") {
			return ""
		}
		for _, step := range execution.Steps {
			if strings.TrimSpace(step.ID) == "" {
				return ""
			}
		}
	default:
		return ""
	}
	switch execution.Status {
	case "EMPTY":
		if execution.Error != nil {
			return ""
		}
	case "PARTIAL":
		if strings.TrimSpace(execution.PartialReason) == "" && (execution.Error == nil || strings.TrimSpace(execution.Error.Code) == "") {
			return ""
		}
	case "FAILED":
		if execution.Error == nil || strings.TrimSpace(execution.Error.Code) == "" {
			return ""
		}
	}
	return execution.Status
}

func (t *serviceTool) rejectedExecutionResult(err error, kind, resourceID string) *ToolResult {
	var rejection *ToolRejectedError
	if uncertainDispatch(err) || !errors.As(err, &rejection) {
		return nil
	}
	t.mu.Lock()
	defer t.mu.Unlock()
	if t.failure != nil {
		return nil
	}
	if t.resources == nil {
		t.resources = map[string]ResourceCheck{}
	}
	actions := []string{"service.invoke"}
	if kind == "ASSET" {
		actions = []string{"execution.invoke", "asset.context.read"}
	}
	for _, action := range actions {
		t.resources[kind+":"+resourceID+":"+action] = ResourceCheck{Type: kind, ID: resourceID, Action: action}
	}
	// Do not give provider text or data to the model. This result is a denial,
	// not business evidence. A later verified success can still supply evidence.
	output, _ := json.Marshal(executionToolOutcome{Status: "REJECTED", HTTPStatus: rejection.Status, Code: rejection.Code})
	return &ToolResult{Success: false, Output: string(output)}
}

func uncertainDispatch(err error) bool {
	var typed *uncertainDispatchError
	return errors.As(err, &typed)
}

// Only execution operations are journaled. Catalog/context reads remain read-only.
func (t *serviceTool) dispatchExecution(ctx context.Context, operation, kind, resourceID, path string, body any, key, toolName string) (json.RawMessage, error) {
	// Set the budget before the digest so recovery replays the same request.
	if task, ok := body.(map[string]any); ok && operation == "DIRECT_EXECUTION" {
		switch task["capability_type"] {
		case "BASIC_METRIC", "BASIC_RULE":
			if opts, ok := task["execution_options"].(map[string]int); ok && opts != nil {
				if _, set := opts["timeout_ms"]; !set {
					opts["timeout_ms"] = cognitive.B2ExecutionTimeoutMS
				}
			}
		}
	}
	data, err := json.Marshal(body)
	if err != nil {
		return nil, err
	}
	record := app.ToolCallReceipt{ID: key, ToolName: toolName, Operation: operation, IdempotencyKey: key,
		RequestDigest: fmt.Sprintf("sha256:%x", sha256.Sum256(data)), ResourceType: kind, ResourceID: resourceID,
		RecoveryRequest: append(json.RawMessage(nil), data...), State: "STARTED"}
	if t.recordCall != nil {
		if err = t.recordCall(ctx, record); err != nil {
			return nil, fmt.Errorf("tool receipt could not be persisted: %w", err)
		}
		t.mu.Lock()
		t.receiptCalls++
		t.mu.Unlock()
	}
	raw, dispatchErr := t.client.Do(ctx, t.request.Principal, "POST", path, body, key)
	status := ""
	if dispatchErr == nil {
		status = VerifiedExecutionResultStatus(raw, operation)
		if status == "" {
			dispatchErr = fmt.Errorf("tool response lacked a verified execution result")
		}
	}
	var rejection *ToolRejectedError
	var remote *cognitive.RemoteError
	if errors.As(dispatchErr, &remote) {
		rejection = remoteToolRejection(remote)
	}
	if t.recordCall != nil {
		record.State = "RESPONSE_RECEIVED"
		if status != "" && status != "SUCCESS" {
			record.ResponseStatus = http.StatusOK
			record.ErrorCode = status
		}
		if dispatchErr != nil {
			if rejection != nil {
				record.State = "REJECTED"
				record.ResponseStatus = rejection.Status
				record.ErrorCode = rejection.Code
			} else {
				record.State = "UNCERTAIN"
			}
		}
		// Cancellation of HTTP reception cannot erase the outcome checkpoint.
		saved, cancel := context.WithTimeout(context.WithoutCancel(ctx), 5*time.Second)
		defer cancel()
		if err = t.recordCall(saved, record); err != nil {
			return nil, &uncertainDispatchError{cause: fmt.Errorf("tool outcome could not be persisted: %w", err)}
		}
	}
	if rejection != nil {
		return nil, rejection
	}
	if dispatchErr != nil {
		return nil, &uncertainDispatchError{cause: dispatchErr}
	}
	return raw, nil
}
