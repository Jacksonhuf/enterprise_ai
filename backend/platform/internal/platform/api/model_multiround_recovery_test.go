package api_test

import (
	"crypto/sha256"
	"encoding/json"
	"fmt"
	"net/http"
	"net/http/httptest"
	"sync/atomic"
	"testing"

	app "github.com/Tencent/WeKnora/internal/platform/applications"
)

func TestContinuationRecoversExecutionRequestedBeforeInterruption(t *testing.T) {
	f, loss, provider, id, _ := continuationFixture(t, false, false)
	provider.fail.Store(false)
	session := f.store.Read().Sessions[id]
	if session.PendingToolTurn == nil || session.PendingToolTurn.Continuation == nil {
		t.Fatal("missing first model boundary")
	}
	body := map[string]any{
		"service_ref": map[string]string{"service_id": "replenishment-gap", "version": "v1.1"},
		"channel":     "INTERNAL_APPLICATION",
		"arguments":   map[string]any{"order_id": "SO1002", "target_quantity": 360},
	}
	request, _ := json.Marshal(body)
	receipt := app.ToolCallReceipt{
		ID:              "model-second-call",
		ToolName:        "cognitive_call_service",
		Operation:       "SERVICE_EXECUTION",
		IdempotencyKey:  "model-second-call",
		RequestDigest:   fmt.Sprintf("sha256:%x", sha256.Sum256(request)),
		ResourceType:    "SERVICE",
		ResourceID:      "replenishment-gap",
		RecoveryRequest: request,
		State:           "RESPONSE_RECEIVED",
	}
	if err := f.store.Update(func(st *app.State) error {
		current := st.Sessions[id]
		pending := *current.PendingToolTurn
		pending.Calls = append(append([]app.ToolCallReceipt(nil), pending.Calls...), receipt)
		current.PendingToolTurn = &pending
		st.Sessions[id] = current
		return nil
	}); err != nil {
		t.Fatal(err)
	}

	var lookups atomic.Int32
	upstream := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path != "/internal/v1/execution-requests/lookup" {
			t.Errorf("unexpected recovery request: %s", r.URL.Path)
			w.WriteHeader(500)
			return
		}
		lookups.Add(1)
		w.Header().Set("Content-Type", "application/json")
		fmt.Fprint(w, `{
		  "operation":"SERVICE_EXECUTION",
		  "state":"COMPLETED",
		  "service_execution_id":"svc-second",
		  "service_result":{
		    "service_execution_id":"svc-second",
		    "status":"SUCCESS",
		    "service_ref":{"service_id":"replenishment-gap","version":"v1.1"},
		    "dependency_snapshot_ref":"snapshot-second",
		    "result":{"summary":"second execution"},
		    "step_executions":[{"step_id":"s1","execution_id":"exe-second","status":"SUCCESS"}],
		    "error":null
		  }
		}`)
	}))
	defer upstream.Close()
	f.client.BaseURL = upstream.URL

	before := loss.serviceCalls.Load()
	out := decode(t, f.request(
		"demo-user",
		"POST",
		"/api/v1/sessions/"+id+"/recover",
		map[string]any{},
		200,
	))
	if out["state"] != "COMPLETED" || out["reasoning_resumed"] != true || out["tools_enabled"] != false {
		t.Fatal(out)
	}
	if lookups.Load() != 1 || loss.serviceCalls.Load() != before {
		t.Fatalf("recovery re-executed business: lookups=%d service_calls=%d", lookups.Load(), loss.serviceCalls.Load())
	}
	current := f.store.Read().Sessions[id]
	if current.PendingToolTurn != nil || current.ActiveTurnID != "" || len(current.Messages) != 2 {
		t.Fatalf("recovered turn not completed once: %+v", current)
	}
	if current.Messages[1].ExecutionID != "exe-second" {
		t.Fatalf("recovered answer used wrong execution: %+v", current.Messages[1])
	}
}
