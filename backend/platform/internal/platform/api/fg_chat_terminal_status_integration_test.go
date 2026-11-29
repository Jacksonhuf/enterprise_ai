package api_test

import (
	"bytes"
	"fmt"
	"net/http"
	"net/http/httptest"
	"testing"
)

func TestFGChatProjectsEmptyAndPartialServiceResults(t *testing.T) {
	cases := []struct {
		name          string
		response      string
		wantContent   string
		wantStatus    string
		wantReason    string
		wantExecution string
	}{
		{
			name: "empty",
			response: `{
				"service_execution_id":"svc-empty",
				"status":"EMPTY",
				"service_ref":{"service_id":"replenishment-gap","version":"v1.1"},
				"dependency_snapshot_ref":"snapshot-empty",
				"result":null,
				"step_executions":[{"step_id":"gap","execution_id":"exec-empty","status":"EMPTY"}],
				"error":null
			}`,
			wantContent:   "本次查询未返回满足条件的数据",
			wantStatus:    "EMPTY",
			wantExecution: "exec-empty",
		},
		{
			name: "partial",
			response: `{
				"service_execution_id":"svc-partial",
				"status":"PARTIAL",
				"service_ref":{"service_id":"replenishment-gap","version":"v1.1"},
				"dependency_snapshot_ref":"snapshot-partial",
				"result":{"summary":"已返回部分物料","type":"TABLE","columns":[],"rows":[]},
				"step_executions":[{"step_id":"gap","execution_id":"exec-partial","status":"PARTIAL"}],
				"partial_reason":"第二步计算超时",
				"error":{"code":"EXECUTION_TIMEOUT","message":"第二步计算超时","retryable":true}
			}`,
			wantContent:   "结果不完整：第二步计算超时",
			wantStatus:    "PARTIAL",
			wantReason:    "第二步计算超时",
			wantExecution: "exec-partial",
		},
	}
	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			f := setup(t)
			de := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
				if r.Method != http.MethodPost || r.URL.Path != "/internal/v1/service-executions" {
					t.Errorf("unexpected D/E route %s %s", r.Method, r.URL.Path)
					http.Error(w, "unexpected route", http.StatusNotFound)
					return
				}
				if r.Header.Get("Idempotency-Key") == "" {
					t.Error("missing idempotency key")
					http.Error(w, "missing idempotency key", http.StatusBadRequest)
					return
				}
				w.Header().Set("Content-Type", "application/json")
				fmt.Fprint(w, tc.response)
			}))
			defer de.Close()
			f.client.BaseURL = de.URL
			id := f.session()
			out := f.request(
				"demo-user",
				"POST",
				"/api/v1/agent-chat/"+id,
				map[string]string{"query": "SO1002需求增加到350后，有多少物料缺口？"},
				200,
			)
			if !bytes.Contains(out, []byte(tc.wantContent)) {
				t.Fatalf("SSE did not expose %q: %s", tc.wantContent, out)
			}
			answer := f.store.Read().Sessions[id].Messages[1]
			if answer.Result == nil || answer.ExecutionID != tc.wantExecution {
				t.Fatalf("assistant result not persisted: execution=%s result=%s", answer.ExecutionID, answer.Result)
			}
			result := decode(t, answer.Result)
			if result["status"] != tc.wantStatus {
				t.Fatalf("status=%v want %s", result["status"], tc.wantStatus)
			}
			if tc.wantReason != "" && result["partial_reason"] != tc.wantReason {
				t.Fatalf("partial_reason=%v want %s", result["partial_reason"], tc.wantReason)
			}
			// This fixture isolates terminal-status projection. It deliberately does not
			// impersonate D/E usage callbacks; callback accounting is covered by the
			// real mock-AE integration tests.
		})
	}
}
