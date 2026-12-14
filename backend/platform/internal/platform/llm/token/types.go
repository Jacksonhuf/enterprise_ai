// Package token estimates model context usage without depending on a host
// session, database or model client.
package token

import "encoding/json"

type Metadata map[string]json.RawMessage

type ContentPart struct {
	Type     string
	Text     string
	ImageURL *string
}

type FunctionCall struct {
	Name      string `json:"name"`
	Arguments string `json:"arguments"`
}

type ToolCall struct {
	ID               string
	Function         FunctionCall
	ProviderMetadata Metadata
}

type Tool struct {
	Function struct {
		Name        string
		Description string
		Parameters  json.RawMessage
	}
}

type Message struct {
	Role               string
	Content            string
	Name               string
	ToolCallID         string
	ToolCalls          []ToolCall
	MultiContent       []ContentPart
	Images             []string
	ReasoningContent   string
	ReasoningSignature string
	ReasoningMetadata  Metadata
	Kind               string
	TurnID             string
	// Preserve marks evidence, authorization and other exactly-once context.
	// Compaction must carry these messages through verbatim and may fail closed
	// if they alone exceed the budget.
	Preserve bool
}
