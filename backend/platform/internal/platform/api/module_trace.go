package api

import (
	"bytes"
	"encoding/json"
	"io"
	"net/http"
	"os"
	"strings"
	"sync"
	"time"
)

var moduleTraceMu sync.Mutex

// moduleTracePath is deliberately opt-in: local stacks can point the F/G and
// D/E processes at the same JSONL file without creating logs in production.
func moduleTracePath() string {
	path := strings.TrimSpace(os.Getenv("COGNARA_MODULE_TRACE_LOG"))
	if path == "" {
		path = strings.TrimSpace(os.Getenv("DE_MODULE_TRACE_LOG"))
	}
	return path
}

type traceResponseWriter struct {
	http.ResponseWriter
	status int
}

func (w *traceResponseWriter) WriteHeader(status int) {
	if w.status == 0 {
		w.status = status
	}
	w.ResponseWriter.WriteHeader(status)
}

func (w *traceResponseWriter) Write(data []byte) (int, error) {
	if w.status == 0 {
		w.status = http.StatusOK
	}
	return w.ResponseWriter.Write(data)
}

func (w *traceResponseWriter) Flush() {
	if flusher, ok := w.ResponseWriter.(http.Flusher); ok {
		flusher.Flush()
	}
}

func (w *traceResponseWriter) Unwrap() http.ResponseWriter { return w.ResponseWriter }

func moduleTraceResult(status int) string {
	switch {
	case status == 401 || status == 403:
		return "DENIED"
	case status == 404:
		return "NOT_FOUND"
	case status >= 500:
		return "ERROR"
	case status >= 400:
		return "INVALID"
	default:
		return "OK"
	}
}

func writeModuleTrace(r *http.Request, status int, input map[string]any) {
	path := moduleTracePath()
	if path == "" {
		return
	}
	entry := map[string]any{
		"at":        time.Now().UTC().Format("2006-01-02T15:04:05.000Z"),
		"module":    "F/G",
		"action":    "agent_chat",
		"input":     input,
		"output":    map[string]any{"http_status": status},
		"result":    moduleTraceResult(status),
		"request_id": requestID(r),
	}
	if entry["request_id"] == "" {
		entry["request_id"] = r.Header.Get("X-Request-ID")
	}
	raw, err := json.Marshal(entry)
	if err != nil {
		return
	}
	moduleTraceMu.Lock()
	defer moduleTraceMu.Unlock()
	file, err := os.OpenFile(path, os.O_WRONLY|os.O_CREATE|os.O_APPEND, 0o600)
	if err != nil {
		return
	}
	defer file.Close()
	_, _ = file.Write(append(raw, '\n'))
}

// moduleTrace wraps only the browser chat turn at the F/G boundary. It records
// the effective query and final HTTP result while leaving the request body
// readable for the real handler.
func (s *Server) moduleTrace(next http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.Method != http.MethodPost || !strings.HasPrefix(r.URL.Path, "/api/v1/agent-chat/") {
			next.ServeHTTP(w, r)
			return
		}
		input := map[string]any{"session_id": strings.TrimPrefix(r.URL.Path, "/api/v1/agent-chat/")}
		body, err := io.ReadAll(io.LimitReader(r.Body, 64<<10))
		if err == nil {
			r.Body = io.NopCloser(bytes.NewReader(body))
			var request struct {
				Query string `json:"query"`
			}
			if json.Unmarshal(body, &request) == nil && request.Query != "" {
				query := []rune(request.Query)
				if len(query) > 300 {
					query = query[:300]
				}
				input["query"] = string(query)
			}
		}
		writer := &traceResponseWriter{ResponseWriter: w}
		next.ServeHTTP(writer, r)
		status := writer.status
		if status == 0 {
			status = http.StatusOK
		}
		writeModuleTrace(r, status, input)
	})
}
