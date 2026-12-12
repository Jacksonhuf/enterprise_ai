// Package runtime adapts pinned WeKnora model clients and its ReAct engine to the product contract.
package runtime

import (
	"context"
	"encoding/json"
	"fmt"
	chat "github.com/Tencent/WeKnora/internal/platform/llm/chat"
	"net/http"
	"net/url"
	"os"
	"regexp"
	"strings"
	"sync"
	"time"
)

type ModelConfig struct {
	ID                 string `json:"id"`
	Name               string `json:"name"`
	BaseURL            string `json:"base_url"`
	Model              string `json:"model"`
	APIKeyEnv          string `json:"api_key_env,omitempty"`
	PreviousAPIKeyEnv  string `json:"previous_api_key_env,omitempty"`
	APIKeyFileEnv      string `json:"api_key_file_env,omitempty"`
	TestTimeoutSeconds int    `json:"test_timeout_seconds,omitempty"`
	IncludeStreamUsage bool   `json:"include_stream_usage,omitempty"`
	// HTTP is dependency injection for local protocol tests; never loaded from JSON.
	HTTP *http.Client `json:"-"`
}
type ModelView struct {
	ID          string      `json:"id"`
	Name        string      `json:"name"`
	Configured  bool        `json:"credential_configured"`
	Status      string      `json:"status"`
	UsageStatus UsageStatus `json:"usage_status,omitempty"`
}
type Registry struct {
	mu          sync.Mutex
	configs     []ModelConfig
	status      map[string]string
	usageStatus map[string]UsageStatus
}

var modelID = regexp.MustCompile(`^[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}$`)
var envID = regexp.MustCompile(`^[A-Z][A-Z0-9_]{0,127}$`)

func Load(path string) (*Registry, error) {
	if path == "" {
		return New(nil)
	}
	b, e := os.ReadFile(path)
	if e != nil {
		return nil, e
	}
	var configs []ModelConfig
	d := json.NewDecoder(strings.NewReader(string(b)))
	d.DisallowUnknownFields()
	if e = d.Decode(&configs); e != nil {
		return nil, fmt.Errorf("invalid model registry JSON")
	}
	return New(configs)
}
func New(configs []ModelConfig) (*Registry, error) {
	seen := map[string]bool{}
	for _, c := range configs {
		u, e := url.Parse(c.BaseURL)
		if e != nil || u.Host == "" || u.User != nil || u.RawQuery != "" || u.Fragment != "" || (u.Scheme != "https" && u.Scheme != "http") || !modelID.MatchString(c.ID) || c.ID == "validation-only" || seen[c.ID] || c.Name == "" || c.Model == "" {
			return nil, fmt.Errorf("invalid or duplicate model configuration")
		}
		if c.APIKeyEnv == "" && c.APIKeyFileEnv == "" {
			return nil, fmt.Errorf("invalid or duplicate model configuration")
		}
		if c.APIKeyEnv != "" && !envID.MatchString(c.APIKeyEnv) {
			return nil, fmt.Errorf("invalid or duplicate model configuration")
		}
		if c.APIKeyFileEnv != "" && !envID.MatchString(c.APIKeyFileEnv) {
			return nil, fmt.Errorf("invalid or duplicate model configuration")
		}
		if c.PreviousAPIKeyEnv != "" && (!envID.MatchString(c.PreviousAPIKeyEnv) || c.PreviousAPIKeyEnv == c.APIKeyEnv || c.PreviousAPIKeyEnv == c.APIKeyFileEnv) {
			return nil, fmt.Errorf("invalid or duplicate model configuration")
		}
		if c.TestTimeoutSeconds < 0 || c.TestTimeoutSeconds > maxTestTimeoutSecond {
			return nil, fmt.Errorf("invalid or duplicate model configuration")
		}
		seen[c.ID] = true
	}
	return &Registry{
		configs:     append([]ModelConfig(nil), configs...),
		status:      map[string]string{},
		usageStatus: map[string]UsageStatus{},
	}, nil
}
func (r *Registry) List() []ModelView {
	out := []ModelView{{ID: "validation-only", Name: "确定性验证 · 不调用模型", Configured: false, Status: "VALIDATION"}}
	if r == nil {
		return out
	}
	r.mu.Lock()
	defer r.mu.Unlock()
	for _, c := range r.configs {
		status := r.status[c.ID]
		if status == "" {
			status = "NOT_TESTED"
		}
		configured := len(resolveSecrets(c)) > 0
		usageStatus := r.usageStatus[c.ID]
		if !configured {
			status = "MISSING_CREDENTIAL"
		}
		out = append(out, ModelView{ID: c.ID, Name: c.Name, Configured: configured, Status: status, UsageStatus: usageStatus})
	}
	return out
}
func (r *Registry) lookupConfig(id string) (ModelConfig, bool) {
	if r == nil {
		return ModelConfig{}, false
	}
	for _, c := range r.configs {
		if c.ID == id {
			return c, true
		}
	}
	return ModelConfig{}, false
}
func (r *Registry) Client(id string) (chat.Chat, error) {
	client, _, err := r.clientWithUsage(id)
	return client, err
}
func (r *Registry) clientWithUsage(id string) (chat.Chat, *usageAccumulator, error) {
	c, ok := r.lookupConfig(id)
	if !ok {
		return nil, nil, &ModelError{Kind: ModelErrorUpstream}
	}
	if len(resolveSecrets(c)) == 0 {
		return nil, nil, &ModelError{Kind: ModelErrorMissingCredential}
	}
	tracker := &usageAccumulator{}
	return &managedChat{cfg: c, tracker: tracker}, tracker, nil
}
func (r *Registry) TestWithResult(ctx context.Context, id string) (ModelProbeResult, error) {
	c, ok := r.lookupConfig(id)
	if !ok {
		me := &ModelError{Kind: ModelErrorUpstream}
		return ModelProbeResult{Status: "FAILED", Usage: ProviderUsage{Status: UsageStatusUnknown}, FailureReason: me.Kind}, me
	}
	client, _, err := r.clientWithUsage(id)
	timeout := defaultTestTimeout
	if c.TestTimeoutSeconds > 0 {
		timeout = time.Duration(c.TestTimeoutSeconds) * time.Second
	}
	probeCtx, cancel := context.WithTimeout(ctx, timeout)
	defer cancel()
	var response *chat.ChatResponse
	if err == nil {
		response, err = client.Chat(probeCtx, []chat.Message{{Role: "user", Content: "Reply with OK."}}, &chat.ChatOptions{})
		if err == nil && (response == nil || strings.TrimSpace(response.Content) == "") {
			err = &ModelError{Kind: ModelErrorEmptyResponse}
		}
	}
	if err != nil {
		me := ClassifyModelError(probeCtx, err)
		status := "FAILED"
		if me.Kind == ModelErrorMissingCredential {
			status = "MISSING_CREDENTIAL"
		}
		if r != nil {
			r.mu.Lock()
			r.status[id] = status
			r.mu.Unlock()
		}
		return ModelProbeResult{
			Status:        status,
			Usage:         ProviderUsage{Status: UsageStatusUnknown},
			FailureReason: me.Kind,
			RetryAfterSec: me.RetryAfterSeconds(),
		}, me
	}
	usage := UsageFromTokenUsage(response.Usage)
	if r != nil {
		r.mu.Lock()
		r.status[id] = "VERIFIED"
		r.usageStatus[id] = usage.Status
		r.mu.Unlock()
	}
	return ModelProbeResult{
		Status: "VERIFIED",
		Usage:  usage,
	}, nil
}
func (r *Registry) Test(ctx context.Context, id string) error {
	_, err := r.TestWithResult(ctx, id)
	if err != nil {
		return fmt.Errorf("model connection test failed: %w", err)
	}
	return nil
}
