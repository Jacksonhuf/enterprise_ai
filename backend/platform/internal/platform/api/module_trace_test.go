package api

import (
	"context"
	"encoding/json"
	"net/http/httptest"
	"os"
	"path/filepath"
	"testing"
)

func TestModuleTraceRecordsAgentChatInputAndResult(t *testing.T) {
	path := filepath.Join(t.TempDir(), "trace.jsonl")
	t.Setenv("COGNARA_MODULE_TRACE_LOG", path)
	request := httptest.NewRequest("POST", "/api/v1/agent-chat/session_1", nil)
	request = request.WithContext(context.WithValue(request.Context(), requestIDKey{}, "request_1"))
	writeModuleTrace(request, 200, map[string]any{"session_id": "session_1", "query": "SO1002 目标350"})
	raw, err := os.ReadFile(path)
	if err != nil {
		t.Fatal(err)
	}
	var entry map[string]any
	if err = json.Unmarshal(raw, &entry); err != nil {
		t.Fatal(err)
	}
	if entry["module"] != "F/G" || entry["result"] != "OK" || entry["request_id"] != "request_1" {
		t.Fatalf("unexpected trace entry: %+v", entry)
	}
	input, _ := entry["input"].(map[string]any)
	if input["session_id"] != "session_1" || input["query"] != "SO1002 目标350" {
		t.Fatalf("unexpected input: %+v", input)
	}
	output, _ := entry["output"].(map[string]any)
	if output["http_status"] != float64(200) {
		t.Fatalf("unexpected output: %+v", output)
	}
}

func TestModuleTraceResultClassification(t *testing.T) {
	for status, want := range map[int]string{
		200: "OK", 400: "INVALID", 403: "DENIED", 404: "NOT_FOUND", 503: "ERROR",
	} {
		if got := moduleTraceResult(status); got != want {
			t.Fatalf("moduleTraceResult(%d)=%q want %q", status, got, want)
		}
	}
}
