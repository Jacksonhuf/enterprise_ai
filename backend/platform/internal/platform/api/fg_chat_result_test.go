package api

import (
	"strings"
	"testing"
)

func TestProjectChatServiceResultSupportsTerminalBusinessStatuses(t *testing.T) {
	cases := []struct {
		name     string
		raw      string
		want     string
		wantExec string
	}{
		{
			name:     "success",
			raw:      `{"status":"SUCCESS","result":{"summary":"芯片缺口 276.6"},"step_executions":[{"execution_id":"exec-1"}],"error":null}`,
			want:     "芯片缺口 276.6",
			wantExec: "exec-1",
		},
		{
			name: "empty",
			raw:  `{"status":"EMPTY","result":null,"step_executions":[],"error":null}`,
			want: "本次查询未返回满足条件的数据。",
		},
		{
			name:     "partial",
			raw:      `{"status":"PARTIAL","result":{"summary":"已返回部分物料"},"step_executions":[{"execution_id":"exec-2"}],"partial_reason":"第二步超时","error":{"code":"EXECUTION_TIMEOUT","message":"第二步超时","retryable":true}}`,
			want:     "已返回部分物料\n\n结果不完整：第二步超时。",
			wantExec: "exec-2",
		},
	}
	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			got, err := projectChatServiceResult([]byte(tc.raw))
			if err != nil {
				t.Fatal(err)
			}
			if !strings.HasPrefix(got.Content, tc.want) {
				t.Fatalf("content=%q want prefix %q", got.Content, tc.want)
			}
			if got.ExecutionID != tc.wantExec {
				t.Fatalf("execution_id=%q want %q", got.ExecutionID, tc.wantExec)
			}
		})
	}
}

func TestProjectChatServiceResultRejectsNonBusinessResults(t *testing.T) {
	for _, raw := range []string{
		`{"status":"FAILED","result":null,"error":{"code":"EXECUTION_ERROR","message":"failed","retryable":true}}`,
		`{"status":"PARTIAL","result":{},"partial_reason":"","error":{}}`,
		`{"status":"SUCCESS","result":{},"error":null}`,
		`{"status":"UNKNOWN","result":{},"error":null}`,
		`{`,
	} {
		if _, err := projectChatServiceResult([]byte(raw)); err == nil {
			t.Fatalf("expected rejection for %s", raw)
		}
	}
}
