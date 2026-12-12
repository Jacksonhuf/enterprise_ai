package runtime

import (
	"context"
	"crypto/sha256"
	"encoding/json"
	"errors"
	"fmt"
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
	return status >= 400 && status < 500 && status != 408 && status != 429
}

func remoteRejectionCode(body string) string {
	var payload struct {
		Error struct {
			Code string `json:"code"`
		} `json:"error"`
	}
	if json.Unmarshal([]byte(body), &payload) == nil {
		code := strings.TrimSpace(payload.Error.Code)
		if code != "" && len(code) <= 64 {
			return code
		}
	}
	return "TOOL_REJECTED"
}

func uncertainDispatch(err error) bool {
	var typed *uncertainDispatchError
	return errors.As(err, &typed)
}

// Only execution operations are journaled. Catalog/context reads remain read-only.
func (t *serviceTool) dispatchExecution(ctx context.Context, operation, kind, resourceID, path string, body any, key, toolName string) (json.RawMessage, error) {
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
		t.receiptCalls++
	}
	raw, dispatchErr := t.client.Do(ctx, t.request.Principal, "POST", path, body, key)
	if t.recordCall != nil {
		record.State = "RESPONSE_RECEIVED"
		if dispatchErr != nil {
			var remote *cognitive.RemoteError
			if errors.As(dispatchErr, &remote) && terminalRemoteRejection(remote.Status) {
				record.State = "REJECTED"
				record.ResponseStatus = remote.Status
				record.ErrorCode = remoteRejectionCode(remote.Body)
			} else {
				record.State = "UNCERTAIN"
			}
		}
		// Cancellation of HTTP reception cannot erase the outcome checkpoint.
		saved, cancel := context.WithTimeout(context.WithoutCancel(ctx), 5*time.Second)
		defer cancel()
		if err = t.recordCall(saved, record); err != nil {
			return nil, fmt.Errorf("tool outcome could not be persisted: %w", err)
		}
	}
	if dispatchErr != nil {
		var remote *cognitive.RemoteError
		if !errors.As(dispatchErr, &remote) {
			dispatchErr = &uncertainDispatchError{cause: dispatchErr}
		}
	}
	return raw, dispatchErr
}
