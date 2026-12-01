package api_test

import (
	"bytes"
	"context"
	"encoding/json"
	"fmt"
	agentruntime "github.com/Tencent/WeKnora/internal/platform/adapters/runtime"
	app "github.com/Tencent/WeKnora/internal/platform/applications"
	"io"
	"net/http"
	"net/http/httptest"
	"strings"
	"sync/atomic"
	"testing"
	"time"
)

func TestR16ModelsTestUsageRotationAndErrorClassificationHTTP(t *testing.T) {
	t.Setenv("SSRF_WHITELIST", "127.0.0.1")
	primaryKey := "sk-http-primary-secret-alpha"
	previousKey := "sk-http-previous-secret-beta"
	t.Setenv("COGNARA_HTTP_R16_KEY", primaryKey)
	t.Setenv("COGNARA_HTTP_R16_PREV", previousKey)

	var mode atomic.Int32
	// mode 0: 200 with usage; mode 1: 200 without usage (UNKNOWN);
	// mode 2: 429 rate-limit echoing secret + Retry-After: 9;
	// mode 3: 401 echoing secret unless previousKey is used;
	// mode 4: 401 for every key echoing secret;
	// mode 5: hang until ctx deadline (timeout).
	releaseSlow := make(chan struct{})
	provider := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		switch mode.Load() {
		case 0:
			w.Header().Set("Content-Type", "application/json")
			fmt.Fprint(w, `{"choices":[{"message":{"role":"assistant","content":"OK"},"finish_reason":"stop"}],"usage":{"prompt_tokens":14,"completion_tokens":3,"total_tokens":17}}`)
		case 1:
			w.Header().Set("Content-Type", "application/json")
			fmt.Fprint(w, `{"choices":[{"message":{"role":"assistant","content":"OK"},"finish_reason":"stop"}]}`)
		case 2:
			w.Header().Set("Retry-After", "9")
			w.WriteHeader(http.StatusTooManyRequests)
			fmt.Fprintf(w, `{"error":{"message":"rate limited key %s"}}`, primaryKey)
		case 3:
			if r.Header.Get("Authorization") == "Bearer "+previousKey {
				w.Header().Set("Content-Type", "application/json")
				fmt.Fprint(w, `{"choices":[{"message":{"role":"assistant","content":"OK"},"finish_reason":"stop"}]}`)
				return
			}
			w.WriteHeader(http.StatusUnauthorized)
			fmt.Fprintf(w, `{"error":{"message":"expired key %s"}}`, primaryKey)
		case 4:
			w.WriteHeader(http.StatusUnauthorized)
			fmt.Fprintf(w, `{"error":{"message":"revoked %s / %s"}}`, primaryKey, previousKey)
		case 5:
			select {
			case <-r.Context().Done():
			case <-releaseSlow:
			}
		}
	}))
	defer func() {
		close(releaseSlow)
		provider.Close()
	}()

	f := setup(t)
	models, err := agentruntime.New([]agentruntime.ModelConfig{{
		ID:                 "r16-commercial",
		Name:               "Commercial Model Probe",
		Model:              "commercial-1",
		BaseURL:            provider.URL + "/v1",
		APIKeyEnv:          "COGNARA_HTTP_R16_KEY",
		PreviousAPIKeyEnv:  "COGNARA_HTTP_R16_PREV",
		TestTimeoutSeconds: 1,
		HTTP:               provider.Client(),
	}})
	if err != nil {
		t.Fatal(err)
	}
	f.server.Models = models

	// 1. Provider reports usage -> 200 with usage.status=REPORTED and exact token counts.
	mode.Store(0)
	respReported := decode(t, f.request("demo-admin", "POST", "/api/v1/cognitive/models/r16-commercial/test", map[string]any{}, 200))
	if respReported["status"] != "VERIFIED" {
		t.Fatalf("expected VERIFIED, got %v", respReported)
	}
	usageReported := respReported["usage"].(map[string]any)
	if usageReported["status"] != "REPORTED" || usageReported["prompt_tokens"] != float64(14) || usageReported["completion_tokens"] != float64(3) || usageReported["total_tokens"] != float64(17) {
		t.Fatalf("unexpected reported usage: %v", usageReported)
	}

	// 2. Provider omits usage -> 200 with explicit usage.status=UNKNOWN and zero fabricated fields.
	mode.Store(1)
	rawUnknown := f.request("demo-admin", "POST", "/api/v1/cognitive/models/r16-commercial/test", map[string]any{}, 200)
	respUnknown := decode(t, rawUnknown)
	usageUnknown := respUnknown["usage"].(map[string]any)
	if usageUnknown["status"] != "UNKNOWN" {
		t.Fatalf("expected UNKNOWN usage status, got %v", usageUnknown)
	}
	if _, hasPrompt := usageUnknown["prompt_tokens"]; hasPrompt {
		t.Fatalf("UNKNOWN usage must not fabricate prompt_tokens: %s", rawUnknown)
	}

	// GET /api/v1/cognitive/models reflects usage_status=UNKNOWN and never leaks secrets/env names.
	catalogRaw := f.request("demo-admin", "GET", "/api/v1/cognitive/models", nil, 200)
	for _, forbidden := range []string{primaryKey, previousKey, "COGNARA_HTTP_R16_KEY", "COGNARA_HTTP_R16_PREV"} {
		if bytes.Contains(catalogRaw, []byte(forbidden)) {
			t.Fatalf("catalog response leaked %q: %s", forbidden, catalogRaw)
		}
	}
	if !bytes.Contains(catalogRaw, []byte(`"usage_status":"UNKNOWN"`)) {
		t.Fatalf("expected usage_status=UNKNOWN in catalog: %s", catalogRaw)
	}

	// 3. Upstream 429 rate limit -> HTTP 429 + Retry-After header + zero secret leakage.
	mode.Store(2)
	req429, _ := http.NewRequest("POST", f.host.URL+"/api/v1/cognitive/models/r16-commercial/test", bytes.NewBufferString(`{}`))
	req429.Header.Set("Authorization", "Bearer demo-admin")
	req429.Header.Set("Content-Type", "application/json")
	res429, err := http.DefaultClient.Do(req429)
	if err != nil {
		t.Fatal(err)
	}
	body429, _ := io.ReadAll(res429.Body)
	res429.Body.Close()
	if res429.StatusCode != 429 || res429.Header.Get("Retry-After") != "9" {
		t.Fatalf("expected 429 with Retry-After=9, got status=%d retry-after=%q body=%s", res429.StatusCode, res429.Header.Get("Retry-After"), body429)
	}
	if bytes.Contains(body429, []byte(primaryKey)) || bytes.Contains(body429, []byte(previousKey)) {
		t.Fatalf("secret leaked in 429 body: %s", body429)
	}

	// 4. Primary 401 -> automatic fallback to previousKey succeeds cleanly.
	mode.Store(3)
	respFallback := decode(t, f.request("demo-admin", "POST", "/api/v1/cognitive/models/r16-commercial/test", map[string]any{}, 200))
	if respFallback["status"] != "VERIFIED" {
		t.Fatalf("expected fallback rotation to succeed, got %v", respFallback)
	}

	// 5. All keys 401 with hostile secret echo -> 503 CAPABILITY_UNAVAILABLE, zero secret in body/audit/exceptions.
	mode.Store(4)
	body401 := f.request("demo-admin", "POST", "/api/v1/cognitive/models/r16-commercial/test", map[string]any{}, 503)
	stateBytes, _ := json.Marshal(f.store.Read())
	for _, forbidden := range []string{primaryKey, previousKey} {
		if bytes.Contains(body401, []byte(forbidden)) {
			t.Fatalf("secret leaked in 503 response: %s", body401)
		}
		if bytes.Contains(stateBytes, []byte(forbidden)) {
			t.Fatalf("secret leaked into persisted audit/exception state")
		}
	}

	// 6. Upstream timeout -> HTTP 504 EXECUTION_TIMEOUT.
	mode.Store(5)
	bodyTimeout := f.request("demo-admin", "POST", "/api/v1/cognitive/models/r16-commercial/test", map[string]any{}, 504)
	envTimeout := decode(t, bodyTimeout)
	errObj, ok := envTimeout["error"].(map[string]any)
	if !ok || errObj["code"] != "EXECUTION_TIMEOUT" {
		t.Fatalf("expected error.code=EXECUTION_TIMEOUT on 504, got %v", envTimeout)
	}
}

func TestR16ChatModelRateLimitTimeoutAndCancelClosedLoop(t *testing.T) {
	t.Setenv("SSRF_WHITELIST", "127.0.0.1")
	secret := "sk-chat-r16-secret-xyz"
	t.Setenv("COGNARA_CHAT_R16_KEY", secret)

	var mode atomic.Int32
	// mode 0: 429 rate-limit echoing secret
	// mode 1: mid-stream hang until client cancels
	firstChunk := make(chan struct{})
	releaseStream := make(chan struct{})
	var firstChunkOnce atomic.Bool

	provider := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		switch mode.Load() {
		case 0:
			w.Header().Set("Retry-After", "5")
			w.WriteHeader(http.StatusTooManyRequests)
			fmt.Fprintf(w, `{"error":{"message":"quota hit for %s"}}`, secret)
		case 1:
			w.Header().Set("Content-Type", "text/event-stream")
			flusher, _ := w.(http.Flusher)
			fmt.Fprint(w, "data: {\"choices\":[{\"index\":0,\"delta\":{\"content\":\"开始分析\"},\"finish_reason\":null}]}\n\n")
			if flusher != nil {
				flusher.Flush()
			}
			if firstChunkOnce.CompareAndSwap(false, true) {
				close(firstChunk)
			}
			select {
			case <-r.Context().Done():
			case <-releaseStream:
			}
		}
	}))
	defer func() {
		close(releaseStream)
		provider.Close()
	}()

	f := setup(t)
	models, err := agentruntime.New([]agentruntime.ModelConfig{{
		ID:        "r16-chat-model",
		Name:      "R16 Chat Model",
		Model:     "r16-chat",
		BaseURL:   provider.URL + "/v1",
		APIKeyEnv: "COGNARA_CHAT_R16_KEY",
		HTTP:      provider.Client(),
	}})
	if err != nil {
		t.Fatal(err)
	}
	f.server.Models = models
	if err := f.store.Update(func(st *app.State) error {
		a := st.Apps["channel-replenishment"]
		rel, _ := app.Current(a)
		rel.ID = "r16-chat-release"
		rel.Config.ModelPrompt.ModelID = "r16-chat-model"
		a.Releases = append(a.Releases, rel)
		a.CurrentReleaseID = &rel.ID
		st.Apps[a.ID] = a
		return nil
	}); err != nil {
		t.Fatal(err)
	}

	sessionID := f.session()

	// 1. Upstream 429 -> HTTP 429 + Retry-After + zero secret leak + zero business usage + turn unlocked.
	mode.Store(0)
	req, _ := http.NewRequest("POST", f.host.URL+"/api/v1/agent-chat/"+sessionID, strings.NewReader(`{"query":"核查SO1002增加到350的缺口"}`))
	req.Header.Set("Authorization", "Bearer demo-user")
	req.Header.Set("Content-Type", "application/json")
	resp, err := http.DefaultClient.Do(req)
	if err != nil {
		t.Fatal(err)
	}
	raw, _ := io.ReadAll(resp.Body)
	resp.Body.Close()
	if resp.StatusCode != 429 || resp.Header.Get("Retry-After") != "5" {
		t.Fatalf("expected 429 Retry-After=5, got status=%d retry-after=%q body=%s", resp.StatusCode, resp.Header.Get("Retry-After"), raw)
	}
	if bytes.Contains(raw, []byte(secret)) {
		t.Fatalf("secret leaked in chat 429 body: %s", raw)
	}
	stAfter429 := f.store.Read()
	if len(stAfter429.Usage) != 0 || stAfter429.Sessions[sessionID].ActiveTurnID != "" || len(stAfter429.Sessions[sessionID].Messages) != 0 {
		t.Fatalf("429 left stale state or created usage: usage=%d active=%q msgs=%d", len(stAfter429.Usage), stAfter429.Sessions[sessionID].ActiveTurnID, len(stAfter429.Sessions[sessionID].Messages))
	}

	// 2. Client cancels mid-stream -> request exits promptly, turn lock released cleanly, zero business usage.
	mode.Store(1)
	ctx, cancel := context.WithCancel(context.Background())
	go func() {
		<-firstChunk
		cancel()
	}()
	reqCancel, _ := http.NewRequestWithContext(ctx, "POST", f.host.URL+"/api/v1/agent-chat/"+sessionID, strings.NewReader(`{"query":"核查SO1002增加到350的缺口"}`))
	reqCancel.Header.Set("Authorization", "Bearer demo-user")
	reqCancel.Header.Set("Content-Type", "application/json")
	start := time.Now()
	respCancel, err := http.DefaultClient.Do(reqCancel)
	if respCancel != nil {
		respCancel.Body.Close()
	}
	if err == nil {
		t.Fatal("expected canceled HTTP request error")
	}
	if time.Since(start) > 3*time.Second {
		t.Fatalf("mid-stream cancel hung for %s", time.Since(start))
	}
	// Wait briefly for server defer cleanup to release ActiveTurnID.
	deadline := time.Now().Add(3 * time.Second)
	for time.Now().Before(deadline) {
		cur := f.store.Read()
		if cur.Sessions[sessionID].ActiveTurnID == "" {
			break
		}
		time.Sleep(20 * time.Millisecond)
	}
	stAfterCancel := f.store.Read()
	if stAfterCancel.Sessions[sessionID].ActiveTurnID != "" || len(stAfterCancel.Usage) != 0 || len(stAfterCancel.Sessions[sessionID].Messages) != 0 {
		t.Fatalf("mid-stream cancel left turn locked or polluted state: active=%q usage=%d msgs=%d", stAfterCancel.Sessions[sessionID].ActiveTurnID, len(stAfterCancel.Usage), len(stAfterCancel.Sessions[sessionID].Messages))
	}
}
