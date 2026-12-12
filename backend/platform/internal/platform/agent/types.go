// Package agent implements Cognara's minimal, policy-controlled tool loop.
//
// The package never discovers tools by itself. The caller supplies one
// immutable registry derived from the published application release and G1
// authorization scope.
package agent

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"time"
)

type Mode string

const (
	ModeRead  Mode = "read"
	ModeWrite Mode = "write"
)

var (
	ErrUnknownTool       = errors.New("agent: tool is not registered")
	ErrInvalidToolCall   = errors.New("agent: invalid tool call")
	ErrDuplicateCallID   = errors.New("agent: duplicate tool call id")
	ErrToolBudget        = errors.New("agent: tool call budget exceeded")
	ErrMaxRounds         = errors.New("agent: maximum model rounds exceeded")
	ErrToolOutcomeUnknown = errors.New("agent: write tool outcome is unknown")
)

type FailureKind string

const (
	FailureExecutor FailureKind = "EXECUTOR"
	FailureTimeout  FailureKind = "TIMEOUT"
	FailurePanic    FailureKind = "PANIC"
)

type ToolCall struct {
	ID        string          `json:"id"`
	Name      string          `json:"name"`
	Arguments json.RawMessage `json:"arguments"`
}

type Message struct {
	Role       string     `json:"role"`
	Content    string     `json:"content"`
	Name       string     `json:"name,omitempty"`
	ToolCallID string     `json:"tool_call_id,omitempty"`
	ToolCalls  []ToolCall `json:"tool_calls,omitempty"`
}

type ModelRequest struct {
	Messages []Message
	Tools    []ToolDefinition
	Round    int
}

type ModelResponse struct {
	Content      string
	ToolCalls    []ToolCall
	FinishReason string
}

type ModelClient interface {
	Chat(context.Context, ModelRequest) (ModelResponse, error)
}

type ToolDefinition struct {
	Name           string
	Description    string
	Parameters     json.RawMessage
	Mode           Mode
	Timeout        time.Duration
	MaxResultBytes int
}

type ToolResult struct {
	ModelContent  string
	IsError       bool
	OutcomeUnknown bool
	Evidence      json.RawMessage
}

type ToolExecutor interface {
	Execute(context.Context, ToolCall) (ToolResult, error)
}

type ExecutorFunc func(context.Context, ToolCall) (ToolResult, error)

func (f ExecutorFunc) Execute(ctx context.Context, call ToolCall) (ToolResult, error) {
	return f(ctx, call)
}

type Tool struct {
	Definition ToolDefinition
	Executor   ToolExecutor
}

type ExecutionRecord struct {
	Call      ToolCall
	Mode      Mode
	Result    ToolResult
	Failure   FailureKind
	Duration  time.Duration
}

type Config struct {
	MaxRounds          int
	MaxToolCalls       int
	MaxParallelReadOnly int
	ToolTimeout        time.Duration
	MaxResultBytes     int
	MaxArgumentBytes   int
}

func (c Config) normalize() Config {
	if c.MaxRounds <= 0 {
		c.MaxRounds = 8
	}
	if c.MaxToolCalls <= 0 {
		c.MaxToolCalls = 32
	}
	if c.MaxParallelReadOnly <= 0 {
		c.MaxParallelReadOnly = 4
	}
	if c.ToolTimeout <= 0 {
		c.ToolTimeout = 60 * time.Second
	}
	if c.MaxResultBytes <= 0 {
		c.MaxResultBytes = 32 << 10
	}
	if c.MaxArgumentBytes <= 0 {
		c.MaxArgumentBytes = 16 << 10
	}
	return c
}

type RunResult struct {
	Messages   []Message
	Executions []ExecutionRecord
	Final      ModelResponse
	Rounds     int
}

func invalidCall(format string, args ...any) error {
	return fmt.Errorf("%w: %s", ErrInvalidToolCall, fmt.Sprintf(format, args...))
}
