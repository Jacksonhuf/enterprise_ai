package applications

import (
	"context"
	"crypto/rand"
	"database/sql"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"
	"strings"
	"sync"
	"time"
)

func ID(prefix string) string {
	b := make([]byte, 12)
	if _, err := rand.Read(b); err != nil {
		panic(err)
	}
	return prefix + "_" + hex.EncodeToString(b)
}
func Now() string { return time.Now().UTC().Format(time.RFC3339Nano) }

// ValidationOnlyModelID keeps the deterministic fixture path that skips LLM
// intent organization. Use it only in tests or explicit demo switches.
const ValidationOnlyModelID = "validation-only"

// DefaultPublishedModelID is the seed/runtime default for published acceptance
// apps. Pre-production and formal hosts should resolve this against models.json.
const DefaultPublishedModelID = "deepseek-chat"

type Basic struct {
	Name        string `json:"name"`
	Description string `json:"description"`
}
type ModelPrompt struct {
	ModelID string `json:"model_id"`
	Prompt  string `json:"prompt"`
}
type AssetRef struct {
	AssetID string `json:"asset_id"`
}
type ServiceRef struct {
	ServiceID string `json:"service_id"`
	Version   string `json:"version"`
}
type MCPToolRef struct {
	ServiceID string `json:"service_id"`
	ToolName  string `json:"tool_name"`
}

func (r MCPToolRef) Valid() bool {
	return strings.TrimSpace(r.ServiceID) == r.ServiceID && len(r.ServiceID) > 0 && len(r.ServiceID) <= 64 &&
		strings.TrimSpace(r.ToolName) == r.ToolName && len(r.ToolName) > 0 && len(r.ToolName) <= 128
}

type CapabilityRefs struct {
	MCPTools    []MCPToolRef `json:"mcp_tools,omitempty"`
	AssetRefs   []AssetRef   `json:"asset_refs"`
	ServiceRefs []ServiceRef `json:"service_refs"`
	ToolNames   []string     `json:"tool_names"`
}
type ConversationDefaults struct {
	Welcome            string   `json:"welcome"`
	SuggestedQuestions []string `json:"suggested_questions"`
}
type Config struct {
	Basic                Basic                `json:"basic"`
	ModelPrompt          ModelPrompt          `json:"model_prompt"`
	CapabilityRefs       CapabilityRefs       `json:"capability_refs"`
	ConversationDefaults ConversationDefaults `json:"conversation_defaults"`
}
type Release struct {
	ID          string `json:"release_id"`
	AppID       string `json:"app_id"`
	Config      Config `json:"config_snapshot"`
	Note        string `json:"release_note"`
	PublishedAt string `json:"published_at"`
	PublishedBy string `json:"published_by"`
}
type App struct {
	ID               string    `json:"app_id"`
	AgentID          string    `json:"agent_id"`
	TenantID         string    `json:"tenant_id"`
	OwnerID          string    `json:"owner_id"`
	Draft            Config    `json:"draft"`
	Revision         string    `json:"draft_revision"`
	CurrentReleaseID *string   `json:"current_release_id"`
	Releases         []Release `json:"releases"`
	UpdatedAt        string    `json:"updated_at"`
}
type ResourceUse struct {
	Type   string `json:"type"`
	ID     string `json:"id"`
	Action string `json:"action"`
}
type ContextSummary struct {
	AssetID                string   `json:"asset_id"`
	Completeness           string   `json:"completeness,omitempty"`
	ContentFamilies        []string `json:"content_families,omitempty"`
	MissingContentFamilies []string `json:"missing_content_families,omitempty"`
	Limits                 []string `json:"limits,omitempty"`
	Warnings               []string `json:"warnings,omitempty"`
	Truncated              bool     `json:"truncated,omitempty"`
	ToolCallID             string   `json:"tool_call_id,omitempty"`
}

// ToolOutcome records how one controlled tool call ended. It carries no
// provider text. Only a verified direct execution names its asset, which is
// already listed in the message resources and binds evidence authorization.
type ToolOutcome struct {
	Kind        string `json:"kind"`
	Status      string `json:"status"`
	ExecutionID string `json:"execution_id,omitempty"`
	AssetID     string `json:"asset_id,omitempty"`
}

type Message struct {
	ToolOutcomes         []ToolOutcome       `json:"tool_outcomes,omitempty"`
	HistoryResources     []ResourceUse       `json:"history_resource_uses,omitempty"`
	Resources            []ResourceUse       `json:"resource_uses,omitempty"`
	ContextSummaries     []ContextSummary    `json:"context_summaries,omitempty"`
	AuthorizationProfile int                 `json:"authorization_profile,omitempty"`
	ContentRedacted      bool                `json:"content_redacted,omitempty"`
	ID                   string              `json:"id"`
	SessionID            string              `json:"session_id"`
	Role                 string              `json:"role"`
	Content              string              `json:"content"`
	Answer               *AnswerPresentation `json:"answer,omitempty"`
	CreatedAt            string              `json:"created_at"`
	ReleaseID            string              `json:"application_release_id,omitempty"`
	TurnID               string              `json:"turn_id,omitempty"`
	ExecutionID          string              `json:"execution_id,omitempty"`
	ExecutionIDs         []string            `json:"execution_ids,omitempty"`
	PlanID               string              `json:"plan_id,omitempty"`
	PlanRevision         int                 `json:"plan_revision,omitempty"`
	Result               json.RawMessage     `json:"result,omitempty"`
	Completed            bool                `json:"is_completed"`
}

// AnswerPresentation accompanies the assistant's Markdown in Message.Content.
type AnswerPresentation struct {
	Kind             string `json:"kind"`
	IncludeToolTable bool   `json:"include_tool_table"`
}

// PendingServiceTurn is a trusted recovery receipt saved before sending a service call.
// It never authorizes replaying the business request.
type PendingServiceTurn struct {
	TurnID             string  `json:"turn_id"`
	ReleaseID          string  `json:"application_release_id"`
	IdempotencyKey     string  `json:"idempotency_key"`
	RequestDigest      string  `json:"request_digest"`
	ServiceID          string  `json:"service_id"`
	UserMessage        Message `json:"user_message"`
	AssistantMessageID string  `json:"assistant_message_id"`
	DisableTitle       bool    `json:"disable_title,omitempty"`
}

// ToolCallReceipt keeps request identity. RecoveryRequest carries only the
// encrypted, bounded request needed to reconcile an already dispatched call.
type ToolCallReceipt struct {
	ID              string          `json:"tool_call_id"`
	ToolName        string          `json:"tool_name,omitempty"`
	Operation       string          `json:"operation"`
	IdempotencyKey  string          `json:"idempotency_key"`
	RequestDigest   string          `json:"request_digest"`
	ResourceType    string          `json:"resource_type"`
	ResourceID      string          `json:"resource_id"`
	RecoveryRequest json.RawMessage `json:"recovery_request,omitempty"`
	State           string          `json:"state"`
	ResponseStatus  int             `json:"response_status,omitempty"`
	ErrorCode       string          `json:"error_code,omitempty"`
}
type ModelContinuation struct {
	Version          int              `json:"version"`
	Messages         json.RawMessage  `json:"messages"`
	Result           json.RawMessage  `json:"result"`
	ExecutionID      string           `json:"execution_id"`
	ExecutionIDs     []string         `json:"execution_ids,omitempty"`
	Resources        []ResourceUse    `json:"resources"`
	HistoryResources []ResourceUse    `json:"history_resources,omitempty"`
	ContextSummaries []ContextSummary `json:"context_summaries,omitempty"`
	ToolOutcomes     []ToolOutcome    `json:"tool_outcomes,omitempty"`
	CallCount        int              `json:"call_count"`
	Plan             *ExecutionPlan   `json:"plan,omitempty"`
}
type PendingToolTurn struct {
	ResumeLeaseID      string             `json:"resume_lease_id,omitempty"`
	ResumeLeaseUntil   int64              `json:"resume_lease_until_unix_ms,omitempty"`
	Continuation       *ModelContinuation `json:"continuation,omitempty"`
	ResumeAttempts     int                `json:"resume_attempts,omitempty"`
	PreparedAnswer     *Message           `json:"prepared_answer,omitempty"`
	HistoryResources   []ResourceUse      `json:"history_resources,omitempty"`
	ReadOnlyEvidence   bool               `json:"read_only_evidence,omitempty"`
	DisableTitle       bool               `json:"disable_title,omitempty"`
	TurnID             string             `json:"turn_id"`
	ReleaseID          string             `json:"application_release_id"`
	AssistantMessageID string             `json:"assistant_message_id"`
	UserMessage        Message            `json:"user_message"`
	Calls              []ToolCallReceipt  `json:"calls"`
}
type Session struct {
	RunLeaseID         string              `json:"run_lease_id,omitempty"`
	RunLeaseUntil      int64               `json:"run_lease_until_unix_ms,omitempty"`
	PendingToolTurn    *PendingToolTurn    `json:"pending_tool_turn,omitempty"`
	PendingServiceTurn *PendingServiceTurn `json:"pending_service_turn,omitempty"`
	CreatedAt          string              `json:"created_at,omitempty"`
	UpdatedAt          string              `json:"updated_at,omitempty"`
	Revision           string              `json:"revision,omitempty"`
	TitleCustomized    bool                `json:"title_customized,omitempty"`
	ID                 string              `json:"session_id"`
	AppID              string              `json:"app_id"`
	TenantID           string              `json:"tenant_id"`
	OwnerID            string              `json:"owner_id"`
	Title              string              `json:"title"`
	ActiveTurnID       string              `json:"active_turn_id,omitempty"`
	ActivePlan         *ExecutionPlan      `json:"active_plan,omitempty"`
	Messages           []Message           `json:"messages"`
}
type Check struct {
	ID           string    `json:"check_id"`
	AppID        string    `json:"app_id"`
	Revision     string    `json:"draft_revision"`
	UserID       string    `json:"user_id"`
	ExpiresAt    time.Time `json:"expires_at"`
	ValidationID string    `json:"validation_id"`
}
type Grant struct {
	ID           string `json:"grant_id"`
	TenantID     string `json:"tenant_id"`
	SubjectType  string `json:"subject_type"`
	SubjectID    string `json:"subject_id"`
	ResourceType string `json:"resource_type"`
	ResourceID   string `json:"resource_id"`
	Action       string `json:"action"`
	Scope        string `json:"scope"`
	Active       bool   `json:"active"`
}
type Event struct {
	TenantID    string `json:"tenant_id,omitempty"`
	ID          string `json:"event_id"`
	OccurredAt  string `json:"occurred_at"`
	ActorID     string `json:"actor_user_id"`
	ClientID    string `json:"client_id"`
	Action      string `json:"action"`
	ResourceID  string `json:"resource_id"`
	Outcome     string `json:"outcome"`
	RequestID   string `json:"request_id"`
	ExecutionID string `json:"execution_id,omitempty"`
}
type State struct {
	Apps             map[string]App             `json:"apps"`
	Sessions         map[string]Session         `json:"sessions"`
	Checks           map[string]Check           `json:"checks"`
	Grants           []Grant                    `json:"grants"`
	Audit            []Event                    `json:"audit"`
	Usage            []map[string]any           `json:"usage"`
	Receipts         map[string]string          `json:"receipts"`
	Settings         map[string]json.RawMessage `json:"settings"`
	SettingRevisions map[string]string          `json:"setting_revisions"`
	Exceptions       []map[string]any           `json:"exceptions"`
	Outbox           []OutboxEntry              `json:"outbox,omitempty"`
}
type Store struct {
	dialect string
	db      *sql.DB
	mu      sync.Mutex
	path    string
	state   State
}

func Open(path string) (*Store, error) {
	s := &Store{path: path}
	if b, e := os.ReadFile(path); e == nil {
		if e = json.Unmarshal(b, &s.state); e != nil {
			return nil, fmt.Errorf("invalid state: %w", e)
		}
	} else if !os.IsNotExist(e) {
		return nil, e
	}
	s.init()
	if len(s.state.Apps) == 0 {
		s.seed()
		// JSON stores are local/test fixtures: keep chat deterministic unless a
		// test explicitly republishes onto DefaultPublishedModelID.
		UseValidationOnlyFixture(&s.state)
	}
	return s, nil
}
func (s *Store) init() { initializeState(&s.state) }
func initializeState(state *State) {
	if state.Apps == nil {
		state.Apps = map[string]App{}
	}
	if state.Sessions == nil {
		state.Sessions = map[string]Session{}
	}
	if state.Checks == nil {
		state.Checks = map[string]Check{}
	}
	if state.Settings == nil {
		state.Settings = map[string]json.RawMessage{}
	}
	if state.SettingRevisions == nil {
		state.SettingRevisions = map[string]string{}
	}
	if state.Receipts == nil {
		state.Receipts = map[string]string{}
	}
	if state.Outbox == nil {
		state.Outbox = []OutboxEntry{}
	}
}
func (s *Store) Dialect() string { return s.dialect }

// SQLDB returns the underlying SQL handle and normalized dialect ("sqlite",
// "mysql", or "postgres") when the store is SQL-backed, or (nil, "") for
// JSON/memory stores.
func (s *Store) SQLDB() (*sql.DB, string) {
	if s == nil || s.db == nil {
		return nil, ""
	}
	if s.dialect == "" {
		return s.db, "sqlite"
	}
	return s.db, s.dialect
}
func clone(v State) State {
	b, _ := json.Marshal(v)
	var out State
	_ = json.Unmarshal(b, &out)
	return out
}
func (s *Store) Read() State { return s.read(true) }

// ReadOperational excludes historical audit rows on MySQL v2. Use audit queries for history.
func (s *Store) ReadOperational() State { return s.read(false) }
func (s *Store) read(includeAudit bool) State {
	if s.db != nil {
		// SQL stores already get a consistent snapshot from their read-only
		// transaction. Keeping the process-wide mutation mutex here serialized
		// independent readers and made message-history concurrency a queue.
		st, err := s.readSQLContextAudit(context.Background(), includeAudit)
		if err != nil {
			return State{}
		}
		return st
	}
	s.mu.Lock()
	defer s.mu.Unlock()
	return clone(s.state)
}

// A mutation commits an isolated copy only after durable atomic replacement succeeds.
func (s *Store) Update(fn func(*State) error) error { return s.UpdateContext(context.Background(), fn) }
func (s *Store) UpdateContext(ctx context.Context, fn func(*State) error) error {
	return s.updateContext(ctx, fn, false)
}

// Operational callbacks receive only a NEW audit event buffer on MySQL v2.
// Existing audit records are never exposed or replaced through this path.
func (s *Store) UpdateOperational(fn func(*State) error) error {
	return s.UpdateOperationalContext(context.Background(), fn)
}
func (s *Store) UpdateOperationalContext(ctx context.Context, fn func(*State) error) error {
	return s.updateContext(ctx, fn, true)
}
func (s *Store) updateContext(ctx context.Context, fn func(*State) error, operational bool) error {
	s.mu.Lock()
	defer s.mu.Unlock()
	if err := ctx.Err(); err != nil {
		return err
	}
	if s.db != nil {
		return s.updateSQLContext(ctx, fn, operational)
	}
	next := clone(s.state)
	if err := fn(&next); err != nil {
		return err
	}
	if err := ctx.Err(); err != nil {
		return err
	}
	if s.path != "" {
		if err := os.MkdirAll(filepath.Dir(s.path), 0700); err != nil {
			return err
		}
		b, err := json.MarshalIndent(next, "", "  ")
		if err != nil {
			return err
		}
		f, err := os.CreateTemp(filepath.Dir(s.path), ".state-*")
		if err != nil {
			return err
		}
		tmp := f.Name()
		defer os.Remove(tmp)
		if err = f.Chmod(0600); err == nil {
			_, err = f.Write(b)
		}
		if err == nil {
			err = f.Sync()
		}
		ce := f.Close()
		if err == nil {
			err = ce
		}
		if err != nil {
			return err
		}
		if err = os.Rename(tmp, s.path); err != nil {
			return err
		}
	}
	s.state = next
	return nil
}
func (s *Store) seed() {
	cfg := Config{
		Basic: Basic{
			Name:        "渠道补货助手",
			Description: "核对订单需求变化、库存及物料原始缺口，并提供可核查依据。",
		},
		ModelPrompt: ModelPrompt{
			ModelID: DefaultPublishedModelID,
			Prompt:  "先理解业务意图，仅在已授权能力内组织结构化执行：优先 cognitive_execute / BASIC_METRIC 与 A4 资产上下文；指标不可用时再调用已授权补货服务。数据不足明确说明，所有结论附依据，不承诺交期。",
		},
		CapabilityRefs: CapabilityRefs{
			AssetRefs:   []AssetRef{{"inventory-policy"}, {"chip-gap-metric"}},
			ServiceRefs: []ServiceRef{{"replenishment-gap", "v1.1"}},
			ToolNames: []string{
				"cognitive_execute",
				"cognitive_call_service",
				"cognitive_discover_assets",
				"cognitive_get_asset_context",
				"cognitive_update_plan",
			},
		},
		ConversationDefaults: ConversationDefaults{
			Welcome: "我可以协助核对订单需求变化和补货缺口。",
			SuggestedQuestions: []string{
				"SO1002需求增加到350后，有多少物料缺口？",
				"查看本次计算的来源与限制",
			},
		},
	}
	rel := Release{"release-seed-1", "channel-replenishment", cfg, "初始验证场景", Now(), "demo-admin"}
	rid := rel.ID
	s.state.Apps["channel-replenishment"] = App{"channel-replenishment", "agent-validation", "42", "demo-engineer", cfg, "draft-1", &rid, []Release{rel}, Now()}
	s.state.Grants = []Grant{
		{"grant-metric-context", "42", "APPLICATION", "channel-replenishment", "ASSET", "chip-gap-metric", "asset.context.read", "east", true},
		{"grant-app", "42", "GROUP", "all-users", "APPLICATION", "channel-replenishment", "application.use", "east", true},
		{"grant-service", "42", "APPLICATION", "channel-replenishment", "SERVICE", "replenishment-gap", "service.invoke", "east", true},
		{"grant-asset-1", "42", "APPLICATION", "channel-replenishment", "ASSET", "inventory-policy", "asset.context.read", "east", true},
		{"grant-asset-2", "42", "APPLICATION", "channel-replenishment", "ASSET", "chip-gap-metric", "execution.invoke", "east", true},
		{"grant-rule-context", "42", "APPLICATION", "channel-replenishment", "ASSET", "b2b2b2b2b2b2b2b2b2b2b2b2b2b2b2b2", "asset.context.read", "east", true},
		{"grant-rule-execution", "42", "APPLICATION", "channel-replenishment", "ASSET", "b2b2b2b2b2b2b2b2b2b2b2b2b2b2b2b2", "execution.invoke", "east", true},
	}
}

// UseValidationOnlyFixture switches the seeded acceptance app onto the
// deterministic validation-only chat branch for tests and explicit demos.
func UseValidationOnlyFixture(st *State) {
	if st == nil {
		return
	}
	application, ok := st.Apps["channel-replenishment"]
	if !ok {
		return
	}
	application.Draft.ModelPrompt.ModelID = ValidationOnlyModelID
	for index := range application.Releases {
		application.Releases[index].Config.ModelPrompt.ModelID = ValidationOnlyModelID
	}
	st.Apps[application.ID] = application
}
func Current(a App) (Release, bool) {
	if a.CurrentReleaseID == nil {
		return Release{}, false
	}
	for _, r := range a.Releases {
		if r.ID == *a.CurrentReleaseID {
			return r, true
		}
	}
	return Release{}, false
}
