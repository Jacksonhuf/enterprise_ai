package cognitive

import (
	"bytes"
	"context"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"strings"
	"time"

	"github.com/Tencent/WeKnora/internal/platform/applications"
	"github.com/Tencent/WeKnora/internal/platform/governance"
)

// B2ExecutionTimeoutMS is D's maximum budget for a direct metric or rule call.
const B2ExecutionTimeoutMS = 30000

type Client struct {
	BaseURL                 string
	ServiceToken            string
	SigningKey              []byte
	HTTP                    *http.Client
	ContractCaptureProvider string
}
type RemoteError struct {
	Status int
	Body   string
}

func (e *RemoteError) Error() string { return fmt.Sprintf("认知服务返回状态 %d", e.Status) }

type requestIDKey struct{}

// WithRequestID carries a gateway-issued request ID across the trusted hop.
func WithRequestID(ctx context.Context, id string) context.Context {
	return context.WithValue(ctx, requestIDKey{}, id)
}

func (c *Client) Do(ctx context.Context, p governance.Principal, method, path string, body any, key string) (json.RawMessage, error) {
	if strings.TrimSpace(c.ServiceToken) == "" || len(c.SigningKey) == 0 {
		return nil, fmt.Errorf("认知服务认证配置不可用")
	}
	var data []byte
	var err error
	if body != nil {
		data, err = json.Marshal(body)
		if err != nil {
			return nil, err
		}
	}
	req, err := http.NewRequestWithContext(ctx, method, strings.TrimRight(c.BaseURL, "/")+path, bytes.NewReader(data))
	if err != nil {
		return nil, err
	}
	req.Header.Set("Content-Type", "application/json")
	req.Header.Set("Authorization", "Bearer "+c.ServiceToken)
	req.Header.Set("X-Delegation-Token", governance.Sign(p, c.SigningKey))
	id, _ := ctx.Value(requestIDKey{}).(string)
	if id == "" {
		id = applications.ID("request")
	}
	req.Header.Set("X-Request-ID", id)
	req.Header.Set("X-Invocation-Purpose", p.Purpose)
	if key != "" {
		req.Header.Set("Idempotency-Key", key)
	}
	h := http.Client{Timeout: 15 * time.Second}
	if c.HTTP != nil {
		h = *c.HTTP
	} else if task, ok := body.(map[string]any); ok && path == "/internal/v1/executions" {
		switch task["capability_type"] {
		case "BASIC_METRIC", "BASIC_RULE":
			// Allow D's 30s budget plus transport and receipt handling.
			h.Timeout = B2ExecutionTimeoutMS*time.Millisecond + 5*time.Second
		}
	}
	// Service credentials and signed delegation are scoped to the configured provider.
	h.CheckRedirect = func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse }
	resp, err := h.Do(req)
	if err != nil {
		return nil, err
	}
	defer resp.Body.Close()
	var requestBody any
	if len(data) > 0 {
		_ = json.Unmarshal(data, &requestBody)
	}
	if resp.StatusCode >= 300 && resp.StatusCode < 400 {
		recordContractCapture(c.ContractCaptureProvider, method, path, requestBody, resp.StatusCode, nil)
		return nil, &RemoteError{Status: resp.StatusCode}
	}
	b, err := io.ReadAll(io.LimitReader(resp.Body, 1<<20+1))
	if err != nil {
		return nil, err
	}
	if len(b) > 1<<20 {
		return nil, fmt.Errorf("认知服务响应超过限制")
	}
	recordContractCapture(c.ContractCaptureProvider, method, path, requestBody, resp.StatusCode, decodeJSONBody(b))
	if resp.StatusCode < 200 || resp.StatusCode >= 300 {
		return nil, &RemoteError{resp.StatusCode, string(b)}
	}
	if !json.Valid(b) {
		return nil, fmt.Errorf("认知服务响应格式错误")
	}
	return b, nil
}
