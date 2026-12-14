package api

import (
	"encoding/json"
	"io"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func TestModuleTraceRecordsAgentChatInputAndResult(t *testing.T) {
	path := filepath.Join(t.TempDir(), "trace.jsonl")
	t.Setenv("COGNARA_MODULE_TRACE_LOG", path)
	query := strings.Repeat("private-text", 8192)
	request := httptest.NewRequest("POST", "/api/v1/agent-chat/session_1", strings.NewReader(query))
	request.Header.Set("X-Request-ID", "untrusted-id")
	w := httptest.NewRecorder()
	s := &Server{}
	s.trace(s.moduleTrace(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		body, err := io.ReadAll(r.Body)
		if err != nil || string(body) != query {
			t.Fatal("tracing altered the request body")
		}
		w.(http.Flusher).Flush()
	}))).ServeHTTP(w, request)
	raw, err := os.ReadFile(path)
	if err != nil {
		t.Fatal(err)
	}
	var entry map[string]any
	if err = json.Unmarshal(raw, &entry); err != nil {
		t.Fatal(err)
	}
	id := w.Header().Get("X-Request-ID")
	if id == "" || id == "untrusted-id" || entry["module"] != "F/G" || entry["result"] != "OK" || entry["request_id"] != id || entry["trace_id"] != id {
		t.Fatalf("unexpected trace entry: %+v", entry)
	}
	input, _ := entry["input"].(map[string]any)
	if input["session_id"] != "session_1" || strings.Contains(string(raw), "private-text") {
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
