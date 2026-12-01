package runtime

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"github.com/Tencent/WeKnora/internal/platform/connectors/cognitive"
	"github.com/Tencent/WeKnora/internal/platform/governance"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"sync"
	"sync/atomic"
	"testing"
	"time"
)

func TestR16ConfigValidationAndSecretFileRotation(t *testing.T) {
	t.Setenv("SSRF_WHITELIST", "127.0.0.1")

	badConfigs := [][]ModelConfig{
		{{ID: "m1", Name: "missing-cred-ref", Model: "gpt", BaseURL: "https://api.example.com/v1"}},
		{{ID: "m1", Name: "dup-prev", Model: "gpt", BaseURL: "https://api.example.com/v1", APIKeyEnv: "KEY_A", PreviousAPIKeyEnv: "KEY_A"}},
		{{ID: "m1", Name: "bad-prev", Model: "gpt", BaseURL: "https://api.example.com/v1", APIKeyEnv: "KEY_A", PreviousAPIKeyEnv: "bad_lower"}},
		{{ID: "m1", Name: "bad-file-env", Model: "gpt", BaseURL: "https://api.example.com/v1", APIKeyFileEnv: "123BAD"}},
		{{ID: "m1", Name: "neg-timeout", Model: "gpt", BaseURL: "https://api.example.com/v1", APIKeyEnv: "KEY_A", TestTimeoutSeconds: -1}},
		{{ID: "m1", Name: "huge-timeout", Model: "gpt", BaseURL: "https://api.example.com/v1", APIKeyEnv: "KEY_A", TestTimeoutSeconds: 121}},
	}
	for i, cfgs := range badConfigs {
		if _, err := New(cfgs); err == nil {
			t.Fatalf("case %d: expected invalid model config to be rejected", i)
		}
	}

	// Unknown JSON field must remain rejected by Load.
	badJSON := filepath.Join(t.TempDir(), "bad.json")
	if err := os.WriteFile(badJSON, []byte(`[{"id":"m1","name":"n","model":"m","base_url":"https://api.example.com/v1","api_key_env":"KEY_A","api_key":"plaintext-forbidden"}]`), 0600); err != nil {
		t.Fatal(err)
	}
	if _, err := Load(badJSON); err == nil {
		t.Fatal("unknown plaintext api_key field accepted")
	}

	// File-mounted secret rotation without restarting Registry.
	secretFile := filepath.Join(t.TempDir(), "model_api_key")
	secretV1 := "sk-file-secret-version-1-do-not-leak"
	secretV2 := "sk-file-secret-version-2-do-not-leak"
	if err := os.WriteFile(secretFile, []byte(secretV1+"\n"), 0600); err != nil {
		t.Fatal(err)
	}
	t.Setenv("COGNARA_R16_KEY_FILE", secretFile)

	var (
		mu       sync.Mutex
		seenAuth []string
		calls    atomic.Int32
	)
	host := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		calls.Add(1)
		mu.Lock()
		seenAuth = append(seenAuth, r.Header.Get("Authorization"))
		mu.Unlock()
		w.Header().Set("Content-Type", "application/json")
		fmt.Fprint(w, `{"choices":[{"message":{"role":"assistant","content":"OK"},"finish_reason":"stop"}],"usage":{"prompt_tokens":9,"completion_tokens":2,"total_tokens":11}}`)
	}))
	defer host.Close()

	reg, err := New([]ModelConfig{{
		ID:            "file-rot",
		Name:          "File Rotation Model",
		Model:         "gpt-rot",
		BaseURL:       host.URL + "/v1",
		APIKeyFileEnv: "COGNARA_R16_KEY_FILE",
		HTTP:          host.Client(),
	}})
	if err != nil {
		t.Fatal(err)
	}

	probe1, err := reg.TestWithResult(context.Background(), "file-rot")
	if err != nil || probe1.Status != "VERIFIED" || probe1.Usage.Status != UsageStatusReported {
		t.Fatalf("v1 probe failed: %+v %v", probe1, err)
	}

	// Rotate secret on disk without rebuilding Registry.
	if err := os.WriteFile(secretFile, []byte("  "+secretV2+"\r\n"), 0600); err != nil {
		t.Fatal(err)
	}
	probe2, err := reg.TestWithResult(context.Background(), "file-rot")
	if err != nil || probe2.Status != "VERIFIED" {
		t.Fatalf("v2 probe failed: %+v %v", probe2, err)
	}

	mu.Lock()
	gotAuth := append([]string(nil), seenAuth...)
	mu.Unlock()
	if len(gotAuth) != 2 || gotAuth[0] != "Bearer "+secretV1 || gotAuth[1] != "Bearer "+secretV2 {
		t.Fatalf("unexpected auth rotation sequence: %v", gotAuth)
	}

	// Oversized secret file (> 4 KiB) must be treated as missing credential with zero outbound calls.
	beforeCalls := calls.Load()
	if err := os.WriteFile(secretFile, []byte(strings.Repeat("x", maxSecretFileBytes+16)), 0600); err != nil {
		t.Fatal(err)
	}
	probe3, err := reg.TestWithResult(context.Background(), "file-rot")
	var me *ModelError
	if !errors.As(err, &me) || me.Kind != ModelErrorMissingCredential || probe3.Status != "MISSING_CREDENTIAL" {
		t.Fatalf("expected MISSING_CREDENTIAL for oversize secret file, got %+v %v", probe3, err)
	}
	if calls.Load() != beforeCalls {
		t.Fatalf("oversize/missing credential made outbound HTTP call: before=%d after=%d", beforeCalls, calls.Load())
	}

	// ModelView must never leak secret values, env var names, or file paths.
	rawList, _ := json.Marshal(reg.List())
	for _, forbidden := range []string{secretV1, secretV2, secretFile, "COGNARA_R16_KEY_FILE"} {
		if strings.Contains(string(rawList), forbidden) {
			t.Fatalf("ModelView leaked sensitive material %q: %s", forbidden, rawList)
		}
	}
}

func TestR16SecretRotationGraceFallbackAndZeroLeak(t *testing.T) {
	t.Setenv("SSRF_WHITELIST", "127.0.0.1")
	primarySecret := "sk-primary-expired-998877"
	previousSecret := "sk-previous-valid-112233"
	t.Setenv("COGNARA_R16_PRIMARY", primarySecret)
	t.Setenv("COGNARA_R16_PREVIOUS", previousSecret)

	var (
		mu       sync.Mutex
		seenAuth []string
	)
	host := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		auth := r.Header.Get("Authorization")
		mu.Lock()
		seenAuth = append(seenAuth, auth)
		mu.Unlock()
		if auth == "Bearer "+primarySecret {
			// Hostile upstream echoes the bearer secret in its 401 error body.
			w.WriteHeader(http.StatusUnauthorized)
			fmt.Fprintf(w, `{"error":{"message":"rejected credential %s"}}`, primarySecret)
			return
		}
		if auth == "Bearer "+previousSecret {
			w.Header().Set("Content-Type", "application/json")
			fmt.Fprint(w, `{"choices":[{"message":{"role":"assistant","content":"OK"},"finish_reason":"stop"}]}`)
			return
		}
		w.WriteHeader(http.StatusUnauthorized)
		fmt.Fprintf(w, `{"error":{"message":"unknown key %s"}}`, auth)
	}))
	defer host.Close()

	reg, err := New([]ModelConfig{{
		ID:                "rot-grace",
		Name:              "Grace Rotation Model",
		Model:             "gpt-grace",
		BaseURL:           host.URL + "/v1",
		APIKeyEnv:         "COGNARA_R16_PRIMARY",
		PreviousAPIKeyEnv: "COGNARA_R16_PREVIOUS",
		HTTP:              host.Client(),
	}})
	if err != nil {
		t.Fatal(err)
	}

	// Primary returns 401 -> automatically falls back once to previous key and succeeds.
	// Provider omits usage -> must explicitly classify usage as UNKNOWN (never 0-reported).
	probe, err := reg.TestWithResult(context.Background(), "rot-grace")
	if err != nil || probe.Status != "VERIFIED" {
		t.Fatalf("expected fallback rotation probe to succeed, got %+v %v", probe, err)
	}
	if probe.Usage.Status != UsageStatusUnknown || probe.Usage.PromptTokens != nil || probe.Usage.CompletionTokens != nil || probe.Usage.TotalTokens != nil {
		t.Fatalf("omitted provider usage must be explicit UNKNOWN with nil counters, got %+v", probe.Usage)
	}
	mu.Lock()
	if len(seenAuth) != 2 || seenAuth[0] != "Bearer "+primarySecret || seenAuth[1] != "Bearer "+previousSecret {
		mu.Unlock()
		t.Fatalf("expected primary then previous auth attempt, got %v", seenAuth)
	}
	mu.Unlock()

	// List must reflect UsageStatus=UNKNOWN after probe.
	var found *ModelView
	for _, item := range reg.List() {
		if item.ID == "rot-grace" {
			v := item
			found = &v
		}
	}
	if found == nil || found.Status != "VERIFIED" || found.UsageStatus != UsageStatusUnknown {
		t.Fatalf("expected VERIFIED + UNKNOWN usage status in List, got %+v", found)
	}

	// Now revoke previous key too -> both fail 401 with echoed secrets; verify zero secret leakage.
	badPrev := "sk-revoked-prev-445566"
	t.Setenv("COGNARA_R16_PREVIOUS", badPrev)
	probeFail, err := reg.TestWithResult(context.Background(), "rot-grace")
	var me *ModelError
	if !errors.As(err, &me) || me.Kind != ModelErrorAuthFailed || me.HTTPStatus != 401 || me.Retryable {
		t.Fatalf("expected non-retryable AUTH_FAILED (401), got %+v %v", probeFail, err)
	}
	probeJSON, _ := json.Marshal(probeFail)
	combined := err.Error() + " " + string(probeJSON)
	for _, secret := range []string{primarySecret, previousSecret, badPrev} {
		if strings.Contains(combined, secret) {
			t.Fatalf("secret %q leaked into failure output: %s", secret, combined)
		}
	}
}

func TestR16RateLimitTimeoutAndStreamFailureClassification(t *testing.T) {
	t.Setenv("SSRF_WHITELIST", "127.0.0.1")
	secret := "sk-classify-secret-778899"
	t.Setenv("COGNARA_R16_CLASSIFY", secret)

	t.Run("429_rate_limit_with_retry_after_and_secret_echo", func(t *testing.T) {
		var calls atomic.Int32
		t.Setenv("COGNARA_R16_CLASSIFY_PREV", "sk-unused-fallback-000")
		host := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
			calls.Add(1)
			w.Header().Set("Retry-After", "7")
			w.WriteHeader(http.StatusTooManyRequests)
			fmt.Fprintf(w, `{"error":{"message":"rate limit exceeded for %s"}}`, secret)
		}))
		defer host.Close()

		reg, err := New([]ModelConfig{{
			ID:                "rl-model",
			Name:              "Rate Limit Model",
			Model:             "gpt-rl",
			BaseURL:           host.URL + "/v1",
			APIKeyEnv:         "COGNARA_R16_CLASSIFY",
			PreviousAPIKeyEnv: "COGNARA_R16_CLASSIFY_PREV",
			HTTP:              host.Client(),
		}})
		if err != nil {
			t.Fatal(err)
		}
		probe, err := reg.TestWithResult(context.Background(), "rl-model")
		var me *ModelError
		if !errors.As(err, &me) || me.Kind != ModelErrorRateLimited || me.HTTPStatus != 429 || !me.Retryable || probe.RetryAfterSec != 7 {
			t.Fatalf("expected RATE_LIMITED 429 retry_after=7, got probe=%+v err=%v", probe, err)
		}
		// Must NOT retry fallback key on 429 (only 401 triggers credential fallback).
		if calls.Load() != 1 {
			t.Fatalf("expected exactly 1 call on 429 (no fallback retry), got %d", calls.Load())
		}
		if strings.Contains(err.Error(), secret) {
			t.Fatalf("secret leaked in 429 error: %s", err.Error())
		}
	})

	t.Run("timeout_classification", func(t *testing.T) {
		release := make(chan struct{})
		host := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
			select {
			case <-r.Context().Done():
			case <-release:
			}
		}))
		defer func() {
			close(release)
			host.Close()
		}()

		reg, err := New([]ModelConfig{{
			ID:                 "slow-model",
			Name:               "Slow Model",
			Model:              "gpt-slow",
			BaseURL:            host.URL + "/v1",
			APIKeyEnv:          "COGNARA_R16_CLASSIFY",
			TestTimeoutSeconds: 1,
			HTTP:               host.Client(),
		}})
		if err != nil {
			t.Fatal(err)
		}
		ctx, cancel := context.WithTimeout(context.Background(), 200*time.Millisecond)
		defer cancel()
		probe, err := reg.TestWithResult(ctx, "slow-model")
		var me *ModelError
		if !errors.As(err, &me) || me.Kind != ModelErrorTimeout || !me.Retryable || probe.FailureReason != ModelErrorTimeout {
			t.Fatalf("expected TIMEOUT, got probe=%+v err=%v", probe, err)
		}
	})

	t.Run("mid_stream_cancel_stops_promptly_without_tool_dispatch", func(t *testing.T) {
		firstChunkSent := make(chan struct{})
		serverReleased := make(chan struct{})
		host := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
			w.Header().Set("Content-Type", "text/event-stream")
			flusher, _ := w.(http.Flusher)
			fmt.Fprint(w, "data: {\"choices\":[{\"index\":0,\"delta\":{\"content\":\"正在分析...\"},\"finish_reason\":null}]}\n\n")
			if flusher != nil {
				flusher.Flush()
			}
			close(firstChunkSent)
			select {
			case <-r.Context().Done():
			case <-serverReleased:
			}
		}))
		defer func() {
			close(serverReleased)
			host.Close()
		}()

		reg, err := New([]ModelConfig{{
			ID:        "fixture-model",
			Name:      "Stream Cancel Model",
			Model:     "gpt-stream",
			BaseURL:   host.URL + "/v1",
			APIKeyEnv: "COGNARA_R16_CLASSIFY",
			HTTP:      host.Client(),
		}})
		if err != nil {
			t.Fatal(err)
		}
		ctx, cancel := context.WithCancel(context.Background())
		go func() {
			<-firstChunkSent
			cancel()
		}()

		engine := &Engine{
			Models: reg,
			Client: &cognitive.Client{BaseURL: "http://127.0.0.1:1", ServiceToken: "fixture-service", SigningKey: []byte("fixture-key")},
			Authorize: func(governance.Principal, string, string, string) bool {
				t.Error("mid-stream canceled turn must not authorize or dispatch tools")
				return false
			},
		}
		start := time.Now()
		_, err = engine.Run(ctx, runtimeRequest(t))
		elapsed := time.Since(start)
		var me *ModelError
		if !errors.As(err, &me) || me.Kind != ModelErrorCanceled {
			t.Fatalf("expected CANCELED on mid-stream abort, got err=%v", err)
		}
		if elapsed > 3*time.Second {
			t.Fatalf("mid-stream cancel took too long: %s", elapsed)
		}
	})

	t.Run("mid_stream_error_event_scrubs_echoed_secret", func(t *testing.T) {
		host := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
			w.Header().Set("Content-Type", "text/event-stream")
			fmt.Fprintf(w, "data: {\"error\":{\"message\":\"upstream rejected %s\"}}\n\n", secret)
		}))
		defer host.Close()

		reg, err := New([]ModelConfig{{
			ID:        "fixture-model",
			Name:      "Stream Error Model",
			Model:     "gpt-err",
			BaseURL:   host.URL + "/v1",
			APIKeyEnv: "COGNARA_R16_CLASSIFY",
			HTTP:      host.Client(),
		}})
		if err != nil {
			t.Fatal(err)
		}
		client, err := reg.Client("fixture-model")
		if err != nil {
			t.Fatal(err)
		}
		ch, err := client.ChatStream(context.Background(), nil, nil)
		if err != nil {
			t.Fatal(err)
		}
		sawErrChunk := false
		for chunk := range ch {
			if strings.Contains(chunk.Content, secret) {
				t.Fatalf("secret leaked in stream error chunk: %s", chunk.Content)
			}
			if chunk.ResponseType == "error" {
				sawErrChunk = true
			}
		}
		if !sawErrChunk {
			t.Fatal("expected sanitized error chunk from stream error event")
		}
	})
}

func TestR16EngineStreamingUsageReportedVsUnknown(t *testing.T) {
	t.Setenv("SSRF_WHITELIST", "127.0.0.1")
	t.Setenv("COGNARA_R16_USAGE_KEY", "sk-usage-key-123")

	serviceHost := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "application/json")
		fmt.Fprint(w, `{"status":"SUCCESS","result":{"summary":"原始缺口276.6"},"step_executions":[{"execution_id":"exec-usage-1"}]}`)
	}))
	defer serviceHost.Close()

	runCase := func(t *testing.T, emitUsageRound1, emitUsageRound2 bool) (Result, bool) {
		t.Helper()
		var sawIncludeUsage atomic.Bool
		modelHost := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
			var req struct {
				StreamOptions map[string]any   `json:"stream_options"`
				Messages      []map[string]any `json:"messages"`
			}
			_ = json.NewDecoder(r.Body).Decode(&req)
			if req.StreamOptions != nil && req.StreamOptions["include_usage"] == true {
				sawIncludeUsage.Store(true)
			}
			hasTool := false
			for _, m := range req.Messages {
				if m["role"] == "tool" {
					hasTool = true
				}
			}
			w.Header().Set("Content-Type", "text/event-stream")
			if !hasTool {
				fmt.Fprint(w, `data: {"choices":[{"index":0,"delta":{"tool_calls":[{"index":0,"id":"call-1","type":"function","function":{"name":"cognitive_call_service","arguments":"{\"service_id\":\"replenishment-gap\",\"arguments\":{\"order_id\":\"SO1002\",\"target_quantity\":350}}"}}]},"finish_reason":"tool_calls"}]}`+"\n\n")
				if emitUsageRound1 {
					fmt.Fprint(w, `data: {"choices":[],"usage":{"prompt_tokens":100,"completion_tokens":20,"total_tokens":120}}`+"\n\n")
				}
			} else {
				fmt.Fprint(w, `data: {"choices":[{"index":0,"delta":{"content":"芯片原始缺口为276.6，不承诺交期。"},"finish_reason":"stop"}]}`+"\n\n")
				if emitUsageRound2 {
					fmt.Fprint(w, `data: {"choices":[],"usage":{"prompt_tokens":140,"completion_tokens":35,"total_tokens":175}}`+"\n\n")
				}
			}
			fmt.Fprint(w, "data: [DONE]\n\n")
		}))
		defer modelHost.Close()

		reg, err := New([]ModelConfig{{
			ID:                 "fixture-model",
			Name:               "Usage Model",
			Model:              "gpt-usage",
			BaseURL:            modelHost.URL + "/v1",
			APIKeyEnv:          "COGNARA_R16_USAGE_KEY",
			IncludeStreamUsage: true,
			HTTP:               modelHost.Client(),
		}})
		if err != nil {
			t.Fatal(err)
		}
		engine := &Engine{
			Models:    reg,
			Client:    &cognitive.Client{BaseURL: serviceHost.URL, ServiceToken: "fixture-service", SigningKey: []byte("fixture-key")},
			Authorize: func(governance.Principal, string, string, string) bool { return true },
		}
		res, err := engine.Run(context.Background(), runtimeRequest(t))
		if err != nil {
			t.Fatalf("engine run failed: %v", err)
		}
		return res, sawIncludeUsage.Load()
	}

	t.Run("all_rounds_reported_sums_tokens", func(t *testing.T) {
		res, sawOpt := runCase(t, true, true)
		if !sawOpt {
			t.Fatal("expected stream_options.include_usage=true when IncludeStreamUsage is enabled")
		}
		u := res.ModelUsage
		if u.Status != UsageStatusReported || u.Rounds != 2 || u.ReportedRounds != 2 {
			t.Fatalf("expected REPORTED across 2 rounds, got %+v", u)
		}
		if u.PromptTokens == nil || *u.PromptTokens != 240 || u.CompletionTokens == nil || *u.CompletionTokens != 55 || u.TotalTokens == nil || *u.TotalTokens != 295 {
			t.Fatalf("unexpected summed tokens: %+v", u)
		}
	})

	t.Run("partial_or_missing_provider_usage_explicitly_unknown", func(t *testing.T) {
		resPartial, _ := runCase(t, true, false)
		if resPartial.ModelUsage.Status != UsageStatusUnknown || resPartial.ModelUsage.Rounds != 2 || resPartial.ModelUsage.ReportedRounds != 1 {
			t.Fatalf("partial usage must be UNKNOWN (not partial sum), got %+v", resPartial.ModelUsage)
		}
		if resPartial.ModelUsage.PromptTokens != nil || resPartial.ModelUsage.CompletionTokens != nil || resPartial.ModelUsage.TotalTokens != nil {
			t.Fatalf("UNKNOWN usage must not populate token counters: %+v", resPartial.ModelUsage)
		}

		resNone, _ := runCase(t, false, false)
		if resNone.ModelUsage.Status != UsageStatusUnknown || resNone.ModelUsage.Rounds != 2 || resNone.ModelUsage.ReportedRounds != 0 {
			t.Fatalf("missing usage must be UNKNOWN, got %+v", resNone.ModelUsage)
		}
		raw, _ := json.Marshal(resNone.ModelUsage)
		if strings.Contains(string(raw), "prompt_tokens") || strings.Contains(string(raw), "total_tokens") {
			t.Fatalf("UNKNOWN usage JSON must not fabricate zero token fields: %s", raw)
		}
	})
}

func TestR16RedactSecrets(t *testing.T) {
	in := "upstream 401 for Bearer sk-abc123 and raw sk-abc123 and fallback sk-old999"
	got := RedactSecrets(in, "sk-abc123", "sk-old999", "")
	if strings.Contains(got, "sk-abc123") || strings.Contains(got, "sk-old999") {
		t.Fatalf("secret not redacted: %s", got)
	}
	if !strings.Contains(got, "Bearer [REDACTED]") {
		t.Fatalf("expected Bearer redaction marker: %s", got)
	}
}
