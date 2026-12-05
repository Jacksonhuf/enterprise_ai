package applications

import (
	"bytes"
	"crypto/sha256"
	"encoding/json"
	"fmt"
	"regexp"
	"strings"
	"time"
)

const (
	PlanStatusPlanning     = "PLANNING"
	PlanStatusReady        = "READY"
	PlanStatusRunning      = "RUNNING"
	PlanStatusWaitingInput = "WAITING_INPUT"
	PlanStatusPartial      = "PARTIAL"
	PlanStatusFailed       = "FAILED"
	PlanStatusCanceled     = "CANCELED"
	PlanStatusCompleted    = "COMPLETED"

	PlanStepPending      = "PENDING"
	PlanStepReady        = "READY"
	PlanStepRunning      = "RUNNING"
	PlanStepSucceeded    = "SUCCEEDED"
	PlanStepEmpty        = "EMPTY"
	PlanStepPartial      = "PARTIAL"
	PlanStepWaitingInput = "WAITING_INPUT"
	PlanStepFailed       = "FAILED"
	PlanStepSkipped      = "SKIPPED"
	PlanStepCanceled     = "CANCELED"
	PlanStepUncertain    = "UNCERTAIN"
)

var planToken = regexp.MustCompile(`^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$`)

var planCapabilities = map[string]bool{
	"ASSET_DISCOVERY":           true,
	"ASSET_CONTEXT":             true,
	"RELATIONAL_SEMANTIC_QUERY": true,
	"BASIC_METRIC":              true,
	"BASIC_RULE":                true,
	"GRAPH_QUERY":               true,
	"DOCUMENT_RETRIEVAL":        true,
	"SERVICE_EXECUTION":         true,
}

var forbiddenPlanInputKeys = map[string]bool{
	"sql": true, "sparql": true, "cypher": true, "script": true, "url": true,
	"token": true, "authorization": true, "password": true, "secret": true,
	"config": true, "config_ref": true, "mapping": true, "mapping_id": true,
	"version": true, "asset_version": true, "release_id": true,
	"application_release_id": true, "tenant": true, "tenant_id": true,
	"principal": true, "principal_id": true, "actor_user_id": true, "user_id": true,
	"scope": true, "scope_ref": true, "idempotency": true, "idempotency_key": true,
}

type PlanBudget struct {
	MaxSteps        int `json:"max_steps"`
	MaxToolCalls    int `json:"max_tool_calls"`
	MaxModelRounds  int `json:"max_model_rounds"`
	MaxRevisions    int `json:"max_revisions"`
	DeadlineSeconds int `json:"deadline_seconds"`
}

type PlanUsage struct {
	StepsStarted int `json:"steps_started"`
	ToolCalls    int `json:"tool_calls"`
	ModelRounds  int `json:"model_rounds"`
	Revisions    int `json:"revisions"`
}

type PlanStep struct {
	ID             string          `json:"step_id"`
	Key            string          `json:"key"`
	Title          string          `json:"title"`
	CapabilityType string          `json:"capability_type"`
	AssetID        string          `json:"asset_id,omitempty"`
	DependsOn      []string        `json:"depends_on"`
	InputRefs      []string        `json:"input_refs,omitempty"`
	LogicalInputs  json.RawMessage `json:"logical_inputs,omitempty"`
	Status         string          `json:"status"`
	Attempt        int             `json:"attempt"`
	ToolCallID     string          `json:"tool_call_id,omitempty"`
	ExecutionID    string          `json:"execution_id,omitempty"`
	EvidenceRef    string          `json:"evidence_ref,omitempty"`
	ResultRef      string          `json:"result_ref,omitempty"`
	ResultDigest   string          `json:"result_digest,omitempty"`
	ResultSummary  string          `json:"result_summary,omitempty"`
	ErrorCode      string          `json:"error_code,omitempty"`
}

type ExecutionPlan struct {
	Version        int                  `json:"version"`
	ID             string               `json:"plan_id"`
	Revision       int                  `json:"revision"`
	TenantID       string               `json:"tenant_id"`
	OwnerID        string               `json:"owner_id"`
	ApplicationID  string               `json:"application_id"`
	ReleaseID      string               `json:"application_release_id"`
	TurnID         string               `json:"turn_id"`
	QueryDigest    string               `json:"query_digest"`
	Status         string               `json:"status"`
	RevisionReason string               `json:"revision_reason,omitempty"`
	Steps          []PlanStep           `json:"steps"`
	Budget         PlanBudget           `json:"budget"`
	Usage          PlanUsage            `json:"usage"`
	CreatedAt      string               `json:"created_at"`
	UpdatedAt      string               `json:"updated_at"`
	Revisions      []PlanRevisionRecord `json:"revisions,omitempty"`
}

// PlanRevisionRecord preserves the immutable checkpoint of a superseded
// revision. It intentionally excludes nested history to avoid recursive plan
// growth.
type PlanRevisionRecord struct {
	Revision  int        `json:"revision"`
	Reason    string     `json:"revision_reason,omitempty"`
	Status    string     `json:"status"`
	Steps     []PlanStep `json:"steps"`
	Usage     PlanUsage  `json:"usage"`
	CreatedAt string     `json:"created_at"`
	UpdatedAt string     `json:"updated_at"`
}

type PlanStepDraft struct {
	Key            string          `json:"key"`
	Title          string          `json:"title"`
	CapabilityType string          `json:"capability_type"`
	AssetID        string          `json:"asset_id,omitempty"`
	DependsOn      []string        `json:"depends_on,omitempty"`
	InputRefs      []string        `json:"input_refs,omitempty"`
	LogicalInputs  json.RawMessage `json:"logical_inputs,omitempty"`
}

type PlanRevisionDraft struct {
	ExpectedRevision int             `json:"expected_revision"`
	Reason           string          `json:"reason"`
	Steps            []PlanStepDraft `json:"steps"`
}

func DefaultPlanBudget() PlanBudget {
	return PlanBudget{
		MaxSteps: 8, MaxToolCalls: 8, MaxModelRounds: 5,
		MaxRevisions: 3, DeadlineSeconds: 180,
	}
}

func CloneExecutionPlan(plan *ExecutionPlan) *ExecutionPlan {
	if plan == nil {
		return nil
	}
	raw, _ := json.Marshal(plan)
	var cloned ExecutionPlan
	if json.Unmarshal(raw, &cloned) != nil {
		return nil
	}
	return &cloned
}

func PlanStepTerminal(status string) bool {
	switch status {
	case PlanStepSucceeded, PlanStepEmpty, PlanStepPartial, PlanStepFailed,
		PlanStepSkipped, PlanStepCanceled, PlanStepUncertain:
		return true
	default:
		return false
	}
}

func PlanStepSuccessful(status string) bool {
	return status == PlanStepSucceeded || status == PlanStepEmpty || status == PlanStepPartial
}

func SkipPlanStepDependents(plan *ExecutionPlan, failedKey string) {
	if plan == nil {
		return
	}
	changed := true
	for changed {
		changed = false
		for index := range plan.Steps {
			step := &plan.Steps[index]
			if step.Status != PlanStepPending {
				continue
			}
			for _, dependency := range step.DependsOn {
				if dependency == failedKey || !planStepDependencySafe(plan, dependency) {
					step.Status = PlanStepSkipped
					changed = true
					break
				}
			}
		}
	}
}

func planStepDependencySafe(plan *ExecutionPlan, key string) bool {
	for index := range plan.Steps {
		if plan.Steps[index].Key == key {
			status := plan.Steps[index].Status
			return PlanStepSuccessful(status) || status == PlanStepPending || status == PlanStepReady
		}
	}
	return false
}

// MarkPlanStepUncertain converts a dispatched step with no trusted response
// into a terminal reconciliation state. Dependents are skipped and can only
// continue through a new plan revision.
func MarkPlanStepUncertain(plan *ExecutionPlan, toolCallID, errorCode string) bool {
	if plan == nil || toolCallID == "" {
		return false
	}
	for index := range plan.Steps {
		step := &plan.Steps[index]
		if step.ToolCallID != toolCallID || step.Status != PlanStepRunning {
			continue
		}
		step.Status = PlanStepUncertain
		step.ErrorCode = errorCode
		SkipPlanStepDependents(plan, step.Key)
		RecomputePlanStatus(plan)
		return true
	}
	return false
}

// CompletePlanStepFromResult reconciles a durably acknowledged execution that
// was persisted after the model boundary but before its plan status update.
func CompletePlanStepFromResult(
	plan *ExecutionPlan,
	toolCallID, executionID, evidenceID string,
	result json.RawMessage,
) bool {
	if plan == nil || toolCallID == "" || executionID == "" {
		return false
	}
	for index := range plan.Steps {
		step := &plan.Steps[index]
		if step.ToolCallID != toolCallID || step.Status != PlanStepRunning {
			continue
		}
		step.Status = PlanStepSucceeded
		step.ExecutionID = executionID
		step.EvidenceRef = evidenceID
		step.ErrorCode = ""
		if len(result) > 0 {
			sum := sha256.Sum256(result)
			step.ResultDigest = fmt.Sprintf("sha256:%x", sum[:])
		}
		RecomputePlanStatus(plan)
		return true
	}
	return false
}

func RecomputePlanStatus(plan *ExecutionPlan) {
	if plan == nil {
		return
	}
	started := false
	completed := true
	partial := false
	failed := false
	running := false
	waiting := false
	for index := range plan.Steps {
		step := &plan.Steps[index]
		switch step.Status {
		case PlanStepRunning:
			running = true
			started = true
			completed = false
		case PlanStepUncertain:
			started = true
			partial = true
			completed = false
		case PlanStepSucceeded:
			started = true
		case PlanStepEmpty:
			started = true
			partial = true
		case PlanStepPartial:
			started = true
			partial = true
		case PlanStepWaitingInput:
			waiting = true
			completed = false
		case PlanStepFailed:
			started = true
			failed = true
			completed = false
		case PlanStepSkipped, PlanStepCanceled:
			partial = true
			completed = false
		default:
			completed = false
		}
	}
	switch {
	case failed:
		plan.Status = PlanStatusFailed
	case running:
		plan.Status = PlanStatusRunning
	case waiting:
		plan.Status = PlanStatusWaitingInput
	case !started:
		plan.Status = PlanStatusReady
	case partial:
		plan.Status = PlanStatusPartial
	case completed:
		plan.Status = PlanStatusCompleted
	default:
		plan.Status = PlanStatusRunning
	}
}

type PlanEvidenceStep struct {
	Revision       int    `json:"revision"`
	StepID         string `json:"step_id"`
	Key            string `json:"key"`
	Title          string `json:"title"`
	CapabilityType string `json:"capability_type"`
	AssetID        string `json:"asset_id,omitempty"`
	Status         string `json:"status"`
	ExecutionID    string `json:"execution_id,omitempty"`
	EvidenceRef    string `json:"evidence_ref,omitempty"`
	ResultDigest   string `json:"result_digest,omitempty"`
	ResultSummary  string `json:"result_summary,omitempty"`
	ErrorCode      string `json:"error_code,omitempty"`
}

type PlanEvidenceAggregate struct {
	PlanID          string               `json:"plan_id"`
	PlanRevision    int                  `json:"plan_revision"`
	Status          string               `json:"status"`
	Steps           []PlanEvidenceStep   `json:"steps"`
	Revisions       []PlanRevisionRecord `json:"revisions,omitempty"`
	Complete        bool                 `json:"complete"`
	MissingEvidence []string             `json:"missing_evidence,omitempty"`
}

// AggregatePlanEvidence returns the compact, owner-visible evidence chain for
// every executed step across revisions. It deduplicates unchanged completed
// steps by step_id while preserving superseded steps that were replaced.
func AggregatePlanEvidence(plan *ExecutionPlan) PlanEvidenceAggregate {
	aggregate := PlanEvidenceAggregate{}
	if plan == nil {
		return aggregate
	}
	aggregate.PlanID = plan.ID
	aggregate.PlanRevision = plan.Revision
	aggregate.Status = plan.Status
	aggregate.Revisions = append([]PlanRevisionRecord(nil), plan.Revisions...)
	byID := map[string]PlanEvidenceStep{}
	order := []string{}
	add := func(revision int, step PlanStep) {
		entry, exists := byID[step.ID]
		if !exists {
			order = append(order, step.ID)
		}
		entry = PlanEvidenceStep{
			Revision: revision, StepID: step.ID, Key: step.Key, Title: step.Title,
			CapabilityType: step.CapabilityType, AssetID: step.AssetID,
			Status: step.Status, ExecutionID: step.ExecutionID,
			EvidenceRef: step.EvidenceRef, ResultDigest: step.ResultDigest,
			ResultSummary: step.ResultSummary, ErrorCode: step.ErrorCode,
		}
		byID[step.ID] = entry
	}
	for _, record := range plan.Revisions {
		for _, step := range record.Steps {
			if !PlanStepTerminal(step.Status) {
				continue
			}
			add(record.Revision, step)
		}
	}
	for _, step := range plan.Steps {
		add(plan.Revision, step)
	}
	aggregate.Steps = make([]PlanEvidenceStep, 0, len(order))
	for _, id := range order {
		aggregate.Steps = append(aggregate.Steps, byID[id])
	}
	terminal := true
	for _, step := range aggregate.Steps {
		if !PlanStepTerminal(step.Status) {
			terminal = false
		}
		if !PlanStepSuccessful(step.Status) {
			continue
		}
		if step.ResultDigest == "" {
			aggregate.MissingEvidence = append(aggregate.MissingEvidence, step.StepID+":result_digest")
			continue
		}
		if planCapabilityRequiresReceipt(step.CapabilityType) &&
			(step.ExecutionID == "" || step.EvidenceRef == "") {
			aggregate.MissingEvidence = append(aggregate.MissingEvidence, step.StepID+":execution_evidence")
		}
	}
	aggregate.Complete = terminal && len(aggregate.MissingEvidence) == 0
	return aggregate
}

func planCapabilityRequiresReceipt(capability string) bool {
	switch capability {
	case "RELATIONAL_SEMANTIC_QUERY", "BASIC_METRIC", "BASIC_RULE", "GRAPH_QUERY",
		"DOCUMENT_RETRIEVAL", "SERVICE_EXECUTION":
		return true
	default:
		return false
	}
}

func CancelPlan(plan *ExecutionPlan) {
	if plan == nil || plan.Status == PlanStatusCompleted || plan.Status == PlanStatusFailed ||
		plan.Status == PlanStatusCanceled {
		return
	}
	for index := range plan.Steps {
		switch plan.Steps[index].Status {
		case PlanStepPending:
			plan.Steps[index].Status = PlanStepSkipped
		case PlanStepReady:
			plan.Steps[index].Status = PlanStepCanceled
		case PlanStepWaitingInput:
			plan.Steps[index].Status = PlanStepCanceled
		}
	}
	RecomputePlanStatus(plan)
	switch plan.Status {
	case PlanStatusReady:
		plan.Status = PlanStatusCanceled
	case PlanStatusRunning:
		plan.Status = PlanStatusPartial
	}
}

func ValidatePlanRevisionDraft(draft PlanRevisionDraft) error {
	if draft.ExpectedRevision < 0 || draft.ExpectedRevision > 3 ||
		len(draft.Steps) < 1 || len(draft.Steps) > 8 || strings.TrimSpace(draft.Reason) == "" ||
		len([]rune(draft.Reason)) > 200 {
		return fmt.Errorf("invalid plan revision")
	}
	keys := map[string]bool{}
	for _, step := range draft.Steps {
		if !planToken.MatchString(step.Key) || !planCapabilities[step.CapabilityType] ||
			strings.TrimSpace(step.Title) == "" || len([]rune(step.Title)) > 160 ||
			len(step.DependsOn) > 8 || len(step.InputRefs) > 8 ||
			len(step.LogicalInputs) > 16<<10 || (len(step.LogicalInputs) > 0 &&
			(!json.Valid(step.LogicalInputs) || forbiddenPlanInput(step.LogicalInputs))) {
			return fmt.Errorf("invalid plan step")
		}
		if keys[step.Key] {
			return fmt.Errorf("duplicate plan step key")
		}
		keys[step.Key] = true
	}
	for _, step := range draft.Steps {
		for _, dependency := range step.DependsOn {
			if dependency == step.Key || !keys[dependency] {
				return fmt.Errorf("invalid plan dependency")
			}
		}
	}
	visiting, visited := map[string]bool{}, map[string]bool{}
	byKey := map[string]PlanStepDraft{}
	for _, step := range draft.Steps {
		byKey[step.Key] = step
	}
	var visit func(string) bool
	visit = func(key string) bool {
		if visiting[key] {
			return false
		}
		if visited[key] {
			return true
		}
		visiting[key] = true
		for _, dependency := range byKey[key].DependsOn {
			if !visit(dependency) {
				return false
			}
		}
		delete(visiting, key)
		visited[key] = true
		return true
	}
	for key := range byKey {
		if !visit(key) {
			return fmt.Errorf("plan dependency cycle")
		}
	}
	return nil
}

func forbiddenPlanInput(raw json.RawMessage) bool {
	var value any
	if json.Unmarshal(raw, &value) != nil {
		return true
	}
	var inspect func(any) bool
	inspect = func(current any) bool {
		switch typed := current.(type) {
		case map[string]any:
			for key, child := range typed {
				if forbiddenPlanInputKeys[strings.ToLower(strings.TrimSpace(key))] || inspect(child) {
					return true
				}
			}
		case []any:
			for _, child := range typed {
				if inspect(child) {
					return true
				}
			}
		}
		return false
	}
	return inspect(value)
}

// ContainsForbiddenPlanInput reports whether a structured payload tries to
// supply execution authority owned by the server.
func ContainsForbiddenPlanInput(raw json.RawMessage) bool {
	if len(raw) == 0 {
		return false
	}
	if !json.Valid(raw) {
		return true
	}
	return forbiddenPlanInput(raw)
}

func BuildPlanRevision(
	existing *ExecutionPlan,
	draft PlanRevisionDraft,
	tenantID, ownerID, applicationID, releaseID, turnID, queryDigest string,
) (*ExecutionPlan, error) {
	if err := ValidatePlanRevisionDraft(draft); err != nil {
		return nil, err
	}
	now := time.Now().UTC().Format(time.RFC3339Nano)
	if existing == nil {
		if draft.ExpectedRevision != 0 {
			return nil, fmt.Errorf("new plan revision must start at zero")
		}
		existing = &ExecutionPlan{
			Version: 1, ID: ID("plan"), Revision: 1,
			TenantID: tenantID, OwnerID: ownerID, ApplicationID: applicationID,
			ReleaseID: releaseID, TurnID: turnID, QueryDigest: queryDigest,
			Status: PlanStatusReady, RevisionReason: draft.Reason,
			Budget: DefaultPlanBudget(), Usage: PlanUsage{Revisions: 1},
			CreatedAt: now, UpdatedAt: now,
		}
	} else {
		if existing.TenantID != tenantID || existing.OwnerID != ownerID ||
			existing.ApplicationID != applicationID || existing.ReleaseID != releaseID ||
			existing.TurnID != turnID || existing.Revision != draft.ExpectedRevision {
			return nil, fmt.Errorf("plan revision is stale or cross-scope")
		}
		for _, step := range existing.Steps {
			if step.Status == PlanStepRunning || step.Status == PlanStepUncertain {
				return nil, fmt.Errorf("plan cannot be revised before running steps are reconciled")
			}
		}
		if existing.Revision >= existing.Budget.MaxRevisions {
			return nil, fmt.Errorf("plan revision budget exhausted")
		}
		next := CloneExecutionPlan(existing)
		next.Revisions = append(next.Revisions, snapshotPlanRevision(existing))
		next.Revision++
		next.RevisionReason = draft.Reason
		next.Usage.Revisions++
		next.UpdatedAt = now
		existing = next
	}
	previous := map[string]PlanStep{}
	if existing.Revision > 1 {
		for _, record := range existing.Revisions {
			if record.Revision != existing.Revision-1 {
				continue
			}
			for _, step := range record.Steps {
				previous[step.Key] = step
			}
			break
		}
	}
	candidates := map[string]PlanStep{}
	for _, step := range draft.Steps {
		preserved, ok := previous[step.Key]
		if ok && PlanStepTerminal(preserved.Status) && PlanStepSuccessful(preserved.Status) &&
			planStepDefinitionMatchesDraft(preserved, step) {
			candidates[step.Key] = preserved
		}
	}
	preservable := map[string]PlanStep{}
	changed := true
	for changed {
		changed = false
		for key, candidate := range candidates {
			if _, ok := preservable[key]; ok {
				continue
			}
			dependenciesSafe := true
			for _, dependency := range candidate.DependsOn {
				if _, ok := preservable[dependency]; !ok {
					dependenciesSafe = false
					break
				}
			}
			if dependenciesSafe {
				preservable[key] = candidate
				changed = true
			}
		}
	}
	existing.Steps = make([]PlanStep, 0, len(draft.Steps))
	for _, step := range draft.Steps {
		if preserved, ok := preservable[step.Key]; ok {
			existing.Steps = append(existing.Steps, clonePlanStep(preserved))
			continue
		}
		status := PlanStepPending
		if len(step.DependsOn) == 0 {
			status = PlanStepReady
		}
		existing.Steps = append(existing.Steps, PlanStep{
			ID: ID("step"), Key: step.Key, Title: step.Title,
			CapabilityType: step.CapabilityType, AssetID: step.AssetID,
			DependsOn:     append([]string(nil), step.DependsOn...),
			InputRefs:     append([]string(nil), step.InputRefs...),
			LogicalInputs: append(json.RawMessage(nil), step.LogicalInputs...),
			Status:        status,
		})
	}
	RecomputePlanStatus(existing)
	return existing, nil
}

func snapshotPlanRevision(plan *ExecutionPlan) PlanRevisionRecord {
	steps := make([]PlanStep, len(plan.Steps))
	for index, step := range plan.Steps {
		steps[index] = clonePlanStep(step)
	}
	return PlanRevisionRecord{
		Revision: plan.Revision, Reason: plan.RevisionReason, Status: plan.Status,
		Steps: steps, Usage: plan.Usage, CreatedAt: plan.CreatedAt, UpdatedAt: plan.UpdatedAt,
	}
}

func clonePlanStep(step PlanStep) PlanStep {
	step.DependsOn = append([]string(nil), step.DependsOn...)
	step.InputRefs = append([]string(nil), step.InputRefs...)
	step.LogicalInputs = append(json.RawMessage(nil), step.LogicalInputs...)
	return step
}

func planStepDefinitionMatchesDraft(step PlanStep, draft PlanStepDraft) bool {
	if step.Key != draft.Key || step.Title != draft.Title ||
		step.CapabilityType != draft.CapabilityType || step.AssetID != draft.AssetID ||
		!equalStrings(step.DependsOn, draft.DependsOn) ||
		!equalStrings(step.InputRefs, draft.InputRefs) {
		return false
	}
	return bytes.Equal(step.LogicalInputs, draft.LogicalInputs)
}

func equalStrings(left, right []string) bool {
	if len(left) != len(right) {
		return false
	}
	for index := range left {
		if left[index] != right[index] {
			return false
		}
	}
	return true
}
