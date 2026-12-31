package runtime

import (
	"context"
	"encoding/json"
	"fmt"
	"strings"
	"time"

	app "github.com/Tencent/WeKnora/internal/platform/applications"
	"github.com/Tencent/WeKnora/internal/platform/llm/chat"
)

type continuationModel struct {
	check              func(context.Context) error
	inner              chat.Chat
	tool               *serviceTool
	save               func(context.Context, *app.ModelContinuation) error
	unsupportedHistory bool
}

func (m *continuationModel) checkpoint(ctx context.Context, messages []chat.Message) error {
	if m.check != nil {
		if err := m.check(ctx); err != nil {
			return err
		}
	}
	m.tool.mu.Lock()
	defer m.tool.mu.Unlock()
	if m.tool.failure != nil {
		return fmt.Errorf("controlled tool or model checkpoint failed: %w", m.tool.failure)
	}
	if m.tool.receiptCalls == 0 && m.tool.plan == nil {
		return nil
	}
	if m.save == nil {
		return nil
	}
	raw, err := json.Marshal(messages)
	if err != nil {
		return err
	}
	c := &app.ModelContinuation{
		Version: 1, Messages: raw, Result: append(json.RawMessage(nil), m.tool.last...),
		ExecutionID: m.tool.executionID, ExecutionIDs: append([]string(nil), m.tool.executionIDs...),
		CallCount: m.tool.receiptCalls, Plan: app.CloneExecutionPlan(m.tool.plan),
		ContextSummaries: append([]app.ContextSummary(nil), m.tool.contexts...),
		ToolOutcomes:     append([]app.ToolOutcome(nil), m.tool.outcomes...),
	}
	for _, r := range m.tool.resources {
		c.Resources = append(c.Resources, r)
	}
	for _, r := range m.tool.historyResources {
		c.HistoryResources = append(c.HistoryResources, r)
	}
	// Opaque reasoning/signatures and multimodal state need their own reviewed protocol.
	if _, err = ContinuationMessages(*c); err != nil || m.unsupportedHistory {
		c = nil
	}
	if err = m.save(ctx, c); err != nil {
		m.tool.failure = err
		return fmt.Errorf("model boundary could not be persisted: %w", err)
	}
	return nil
}

// ContinuationExecutionCallIDs returns only tools that create durable execution
// receipts. Discovery and context reads may share the transcript without being
// mistaken for business execution calls. Soft-rejected execution attempts stay
// in the model loop without a receipt and must not count here.
func ContinuationExecutionCallIDs(c app.ModelContinuation) ([]string, error) {
	calls, err := continuationExecutionCalls(c)
	if err != nil {
		return nil, err
	}
	var ids []string
	for _, call := range calls {
		ids = append(ids, call.ID)
	}
	return ids, nil
}

type executionToolOutcome struct {
	Status     string `json:"status"`
	HTTPStatus int    `json:"http_status,omitempty"`
	Code       string `json:"code,omitempty"`
}

type checkpointedExecutionCall struct {
	ID, Name string
	Outcome  executionToolOutcome
}

func continuationExecutionCalls(c app.ModelContinuation) ([]checkpointedExecutionCall, error) {
	messages, err := ContinuationMessages(c)
	if err != nil {
		return nil, err
	}
	results := map[string]string{}
	for _, message := range messages {
		if message.Role == "tool" && message.ToolCallID != "" {
			results[message.ToolCallID] = message.Content
		}
	}
	var calls []checkpointedExecutionCall
	for _, message := range messages {
		for _, call := range message.ToolCalls {
			switch call.Function.Name {
			case "cognitive_call_service", "cognitive_execute", "cognitive_execute_relational", "cognitive_execute_task":
				var outcome executionToolOutcome
				if json.Unmarshal([]byte(results[call.ID]), &outcome) != nil ||
					!knownExecutionResultStatus(outcome.Status) && (outcome.Status != "REJECTED" || !validToolRejection(outcome.HTTPStatus, outcome.Code)) {
					continue
				}
				calls = append(calls, checkpointedExecutionCall{ID: call.ID, Name: call.Function.Name, Outcome: outcome})
			}
		}
	}
	if len(calls) == 0 {
		if c.Plan != nil {
			return nil, nil
		}
		return nil, fmt.Errorf("continuation has no execution tool call")
	}
	return calls, nil
}

func ContinuationBudget(c app.ModelContinuation) (rounds, calls int, err error) {
	messages, err := ContinuationMessages(c)
	if err != nil {
		return 0, 0, err
	}
	for _, message := range messages {
		if message.Role == "assistant" && len(message.ToolCalls) > 0 {
			rounds++
		}
		calls += len(message.ToolCalls)
	}
	if rounds < 1 || rounds > 5 || calls < 1 || calls > 8 {
		return 0, 0, fmt.Errorf("continuation exceeds model or tool budget")
	}
	return rounds, calls, nil
}

// ValidateContinuationReceipts binds the model transcript to the durable tool
// journal. Read-only discovery/context calls are allowed; every execution call
// must match the same ordered receipt and resource authorization.
func ValidateContinuationReceipts(c app.ModelContinuation, calls []app.ToolCallReceipt) error {
	transcript, err := continuationExecutionCalls(c)
	if err != nil || c.CallCount != len(transcript) || len(calls) != len(transcript) {
		return fmt.Errorf("continuation execution calls do not match receipts")
	}
	if len(transcript) == 0 {
		return nil
	}
	resources := map[app.ResourceUse]bool{}
	for _, resource := range c.Resources {
		resources[resource] = true
	}
	for i, call := range calls {
		observed := transcript[i]
		if call.ID == "" || call.ID != observed.ID || call.IdempotencyKey != call.ID || call.ToolName != observed.Name ||
			call.RequestDigest == "" || call.ResourceID == "" {
			return fmt.Errorf("continuation receipt is incomplete or out of order")
		}
		if observed.Outcome.Status == "REJECTED" {
			if !IsTerminalToolRejection(call) || call.ResponseStatus != observed.Outcome.HTTPStatus || call.ErrorCode != observed.Outcome.Code {
				return fmt.Errorf("continuation rejection does not match receipt")
			}
		} else if ExecutionReceiptStatus(call) != observed.Outcome.Status {
			return fmt.Errorf("continuation execution outcome does not match receipt")
		}
		switch {
		case call.Operation == "SERVICE_EXECUTION" && call.ResourceType == "SERVICE":
			if !resources[app.ResourceUse{Type: "SERVICE", ID: call.ResourceID, Action: "service.invoke"}] {
				return fmt.Errorf("continuation service resource is not bound")
			}
		case call.Operation == "DIRECT_EXECUTION" && call.ResourceType == "ASSET":
			if !resources[app.ResourceUse{Type: "ASSET", ID: call.ResourceID, Action: "execution.invoke"}] ||
				!resources[app.ResourceUse{Type: "ASSET", ID: call.ResourceID, Action: "asset.context.read"}] {
				return fmt.Errorf("continuation asset resources are not bound")
			}
		default:
			return fmt.Errorf("continuation receipt has unsupported operation")
		}
	}
	return nil
}

func (m *continuationModel) ChatStream(ctx context.Context, messages []chat.Message, opts *chat.ChatOptions) (<-chan chat.StreamResponse, error) {
	if err := m.checkpoint(ctx, messages); err != nil {
		return nil, err
	}
	return m.inner.ChatStream(ctx, messages, opts)
}

func (m *continuationModel) Chat(ctx context.Context, messages []chat.Message, opts *chat.ChatOptions) (*chat.ChatResponse, error) {
	if err := m.checkpoint(ctx, messages); err != nil {
		return nil, err
	}
	return m.inner.Chat(ctx, messages, opts)
}
func (m *continuationModel) GetModelID() string   { return m.inner.GetModelID() }
func (m *continuationModel) GetModelName() string { return m.inner.GetModelName() }

// ContinuationMessages accepts only complete, plain-text tool transcripts. No reasoning artifacts are stored.
func ContinuationMessages(c app.ModelContinuation) ([]chat.Message, error) {
	bad := func() ([]chat.Message, error) { return nil, fmt.Errorf("unsupported or incomplete continuation") }
	planOnly := c.Plan != nil
	if c.Version != 1 || c.CallCount < 0 || c.CallCount > 8 || len(c.Messages) == 0 || len(c.Messages) > 2<<20 ||
		(!planOnly && (c.CallCount < 1 || len(c.Resources) == 0)) {
		return bad()
	}
	if planOnly && (c.Plan.ID == "" || c.Plan.Revision < 1 || c.Plan.TurnID == "" ||
		c.Plan.TenantID == "" || c.Plan.OwnerID == "" || c.Plan.ApplicationID == "" || c.Plan.ReleaseID == "") {
		return bad()
	}
	for _, executionID := range c.ExecutionIDs {
		if executionID == "" {
			return bad()
		}
	}
	var messages []chat.Message
	if json.Unmarshal(c.Messages, &messages) != nil || len(messages) < 4 || len(messages) > 128 || messages[0].Role != "system" || messages[len(messages)-1].Role != "tool" {
		return bad()
	}
	pending := map[string]bool{}
	seen := map[string]bool{}
	for _, m := range messages {
		if m.ReasoningContent != "" || m.ReasoningSignature != "" || len(m.ReasoningMetadata) > 0 || len(m.Images) > 0 || len(m.MultiContent) > 0 {
			return bad()
		}
		if m.Role != "system" && m.Role != "user" && m.Role != "assistant" && m.Role != "tool" {
			return bad()
		}
		if m.Role == "tool" {
			if !pending[m.ToolCallID] || strings.TrimSpace(m.Content) == "" {
				return bad()
			}
			delete(pending, m.ToolCallID)
		} else if len(pending) > 0 {
			return bad()
		}
		for _, call := range m.ToolCalls {
			if m.Role != "assistant" || call.ID == "" || seen[call.ID] || call.Type != "function" || len(call.ProviderMetadata) > 0 || !json.Valid([]byte(call.Function.Arguments)) {
				return bad()
			}
			switch call.Function.Name {
			case "cognitive_call_service", "cognitive_execute", "cognitive_execute_relational", "cognitive_execute_task", "cognitive_get_asset_context", "cognitive_discover_assets", "cognitive_update_plan":
			default:
				return bad()
			}
			pending[call.ID] = true
			seen[call.ID] = true
		}
	}
	if len(pending) > 0 || len(seen) == 0 {
		return bad()
	}
	return messages, nil
}

// ExplainContinuation is a single tool-free completion, never a restarted AgentEngine.
func (e *Engine) ExplainContinuation(ctx context.Context, modelID string, c app.ModelContinuation) (string, error) {
	ctx, cancel := context.WithTimeout(ctx, 60*time.Second)
	defer cancel()
	messages, err := ContinuationMessages(c)
	if err != nil {
		return "", err
	}
	model, _, err := e.resolveModel(ctx, modelID)
	if err != nil {
		return "", err
	}
	stream, err := model.ChatStream(ctx, messages, &chat.ChatOptions{MaxCompletionTokens: 8192, ToolChoice: "none", RuntimeNotice: "原工具执行已结束。当前是恢复后的最终说明阶段，只根据已保存结果作答；禁止请求新工具或假造缺失数据。" + answerFormatPrompt})
	if err != nil {
		return "", err
	}
	var answer strings.Builder
	finished := false
	for chunk := range stream {
		if chunk.ResponseType == chat.ResponseTypeError || len(chunk.ToolCalls) > 0 || chunk.FinishReason == "tool_calls" || chunk.FinishReason == "length" {
			return "", fmt.Errorf("continuation requested more work or was truncated")
		}
		if chunk.ResponseType == chat.ResponseTypeAnswer {
			answer.WriteString(chunk.Content)
		}
		if chunk.Done && chunk.FinishReason == "stop" {
			finished = true
		}
		if answer.Len() > 256<<10 {
			return "", fmt.Errorf("continuation answer too large")
		}
	}
	if ctx.Err() != nil || !finished || strings.TrimSpace(answer.String()) == "" {
		return "", fmt.Errorf("continuation did not complete")
	}
	return answer.String(), nil
}
