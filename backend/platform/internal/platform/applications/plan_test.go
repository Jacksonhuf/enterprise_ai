package applications

import (
	"encoding/json"
	"testing"
)

func planFixtureDraft() PlanRevisionDraft {
	return PlanRevisionDraft{
		ExpectedRevision: 0, Reason: "initial",
		Steps: []PlanStepDraft{
			{Key: "discover", Title: "发现", CapabilityType: "ASSET_DISCOVERY"},
			{Key: "query", Title: "查询", CapabilityType: "RELATIONAL_SEMANTIC_QUERY", DependsOn: []string{"discover"}},
			{Key: "metric", Title: "指标", CapabilityType: "BASIC_METRIC", DependsOn: []string{"query"}},
		},
	}
}

func TestBuildPlanRevisionValidatesGraphAndScope(t *testing.T) {
	plan, err := BuildPlanRevision(nil, planFixtureDraft(), "42", "user", "app", "release", "turn", "sha256:query")
	if err != nil {
		t.Fatal(err)
	}
	if plan.ID == "" || plan.Revision != 1 || plan.Status != PlanStatusReady ||
		len(plan.Steps) != 3 || plan.Steps[0].Status != PlanStepReady ||
		plan.Steps[1].Status != PlanStepPending || plan.Steps[1].ID == "" {
		t.Fatalf("unexpected plan: %+v", plan)
	}
	revision := planFixtureDraft()
	revision.ExpectedRevision = 1
	revision.Reason = "clarified"
	revised, err := BuildPlanRevision(plan, revision, "42", "user", "app", "release", "turn", "sha256:query")
	if err != nil || revised.Revision != 2 || revised.Usage.Revisions != 2 {
		t.Fatalf("revision=%+v err=%v", revised, err)
	}
	revised.Steps[0].Status = PlanStepRunning
	revision.ExpectedRevision = 2
	if _, err := BuildPlanRevision(revised, revision, "42", "user", "app", "release", "turn", "sha256:query"); err == nil {
		t.Fatal("revision after execution started was accepted")
	}
	if _, err := BuildPlanRevision(nil, planFixtureDraft(), "43", "user", "app", "release", "turn", "sha256:query"); err != nil {
		t.Fatal(err)
	}
}

func TestPlanRevisionRejectsCyclesAndForbiddenInputs(t *testing.T) {
	cycle := planFixtureDraft()
	cycle.Steps[0].DependsOn = []string{"metric"}
	if err := ValidatePlanRevisionDraft(cycle); err == nil {
		t.Fatal("plan cycle accepted")
	}
	forbidden := planFixtureDraft()
	forbidden.Steps[1].LogicalInputs = json.RawMessage(`{"sql":"select * from orders"}`)
	if err := ValidatePlanRevisionDraft(forbidden); err == nil {
		t.Fatal("forbidden plan input accepted")
	}
	identity := planFixtureDraft()
	identity.Steps[1].LogicalInputs = json.RawMessage(`{"nested":{"tenant_id":"43"}}`)
	if err := ValidatePlanRevisionDraft(identity); err == nil {
		t.Fatal("identity override accepted")
	}
}

func TestPlanRevisionRejectsStaleOrCrossScopeUpdates(t *testing.T) {
	plan, err := BuildPlanRevision(nil, planFixtureDraft(), "42", "user", "app", "release", "turn", "sha256:query")
	if err != nil {
		t.Fatal(err)
	}
	draft := planFixtureDraft()
	draft.ExpectedRevision = 2
	if _, err := BuildPlanRevision(plan, draft, "42", "user", "app", "release", "turn", "sha256:query"); err == nil {
		t.Fatal("stale revision accepted")
	}
	draft.ExpectedRevision = 1
	if _, err := BuildPlanRevision(plan, draft, "43", "user", "app", "release", "turn", "sha256:query"); err == nil {
		t.Fatal("cross-tenant update accepted")
	}
}

func TestPlanRevisionPreservesCompletedStepsAndHistory(t *testing.T) {
	plan, err := BuildPlanRevision(nil, planFixtureDraft(), "42", "user", "app", "release", "turn", "sha256:query")
	if err != nil {
		t.Fatal(err)
	}
	completedID := plan.Steps[0].ID
	plan.Steps[0].Status = PlanStepSucceeded
	plan.Steps[0].ExecutionID = "execution-discover"
	plan.Steps[0].EvidenceRef = "evidence-discover"
	plan.Steps[0].ResultDigest = "sha256:result"
	RecomputePlanStatus(plan)

	revision := planFixtureDraft()
	revision.ExpectedRevision = 1
	revision.Reason = "QUERY_EMPTY"
	revision.Steps = append(revision.Steps, PlanStepDraft{
		Key: "fallback", Title: "补充分析", CapabilityType: "BASIC_RULE",
		DependsOn: []string{"metric"},
	})
	revised, err := BuildPlanRevision(plan, revision, "42", "user", "app", "release", "turn", "sha256:query")
	if err != nil {
		t.Fatal(err)
	}
	if revised.Revision != 2 || len(revised.Revisions) != 1 || revised.Revisions[0].Revision != 1 ||
		revised.Revisions[0].Reason != "initial" || revised.Steps[0].ID != completedID ||
		revised.Steps[0].Status != PlanStepSucceeded ||
		revised.Steps[0].ExecutionID != "execution-discover" ||
		revised.Steps[0].ResultDigest != "sha256:result" {
		t.Fatalf("completed step was not preserved: %+v", revised)
	}
	if revised.Steps[1].ID == plan.Steps[1].ID {
		t.Fatal("changed/replaced pending step kept its old step_id")
	}
}

func TestPlanRevisionInvalidatesDependentsWhenUpstreamChanges(t *testing.T) {
	plan, err := BuildPlanRevision(nil, planFixtureDraft(), "42", "user", "app", "release", "turn", "sha256:query")
	if err != nil {
		t.Fatal(err)
	}
	for index := range plan.Steps {
		plan.Steps[index].Status = PlanStepSucceeded
		plan.Steps[index].ExecutionID = "execution-" + plan.Steps[index].Key
		plan.Steps[index].EvidenceRef = "evidence-" + plan.Steps[index].Key
		plan.Steps[index].ResultDigest = "sha256:" + plan.Steps[index].Key
	}
	RecomputePlanStatus(plan)
	revision := planFixtureDraft()
	revision.ExpectedRevision = 1
	revision.Reason = "DISCOVERY_CHANGED"
	revision.Steps[0].Title = "重新发现"
	revised, err := BuildPlanRevision(plan, revision, "42", "user", "app", "release", "turn", "sha256:query")
	if err != nil {
		t.Fatal(err)
	}
	for index := range revised.Steps {
		if revised.Steps[index].ID == plan.Steps[index].ID {
			t.Fatalf("changed upstream or dependent step kept old result: %+v", revised.Steps)
		}
		if revised.Steps[index].Status != PlanStepReady && revised.Steps[index].Status != PlanStepPending {
			t.Fatalf("replanned step retained stale terminal state: %+v", revised.Steps[index])
		}
	}
}

func TestPlanEvidenceAggregatesAcrossRevisions(t *testing.T) {
	plan, err := BuildPlanRevision(nil, planFixtureDraft(), "42", "user", "app", "release", "turn", "sha256:query")
	if err != nil {
		t.Fatal(err)
	}
	plan.Steps[0].Status = PlanStepSucceeded
	plan.Steps[0].ExecutionID = "execution-discover"
	plan.Steps[0].EvidenceRef = "evidence-discover"
	plan.Steps[0].ResultDigest = "sha256:discover"
	RecomputePlanStatus(plan)
	revision := planFixtureDraft()
	revision.ExpectedRevision = 1
	revision.Reason = "QUERY_EMPTY"
	revised, err := BuildPlanRevision(plan, revision, "42", "user", "app", "release", "turn", "sha256:query")
	if err != nil {
		t.Fatal(err)
	}
	revised.Steps[1].Status = PlanStepSucceeded
	revised.Steps[1].ExecutionID = "execution-query"
	revised.Steps[1].EvidenceRef = "evidence-query"
	revised.Steps[1].ResultDigest = "sha256:query"
	RecomputePlanStatus(revised)
	evidence := AggregatePlanEvidence(revised)
	if evidence.PlanID != revised.ID || evidence.PlanRevision != 2 ||
		len(evidence.Steps) < 2 || evidence.Steps[0].ExecutionID != "execution-discover" ||
		evidence.Steps[1].ExecutionID != "execution-query" ||
		len(evidence.MissingEvidence) != 0 {
		t.Fatalf("unexpected aggregate: %+v", evidence)
	}
}

func TestSessionPlanCloneAndRelationalEquality(t *testing.T) {
	plan, err := BuildPlanRevision(nil, planFixtureDraft(), "42", "user", "app", "release", "turn", "sha256:query")
	if err != nil {
		t.Fatal(err)
	}
	sessions := map[string]Session{
		"session": {ID: "session", TenantID: "42", AppID: "app", OwnerID: "user", ActivePlan: plan},
	}
	cloned := cloneSessionMap(sessions)
	if !sessionsRelationalEqual(sessions["session"], cloned["session"]) {
		t.Fatal("unchanged plan compares unequal")
	}
	clonedPlan := cloned["session"].ActivePlan
	clonedPlan.Steps[0].Status = PlanStepRunning
	if sessions["session"].ActivePlan.Steps[0].Status == PlanStepRunning {
		t.Fatal("clone shares mutable plan state")
	}
	if sessionsRelationalEqual(sessions["session"], cloned["session"]) {
		t.Fatal("plan-only mutation was not detected for relational persistence")
	}
}

func TestPlanUncertainAndCancellationStates(t *testing.T) {
	plan, err := BuildPlanRevision(nil, planFixtureDraft(), "42", "user", "app", "release", "turn", "sha256:query")
	if err != nil {
		t.Fatal(err)
	}
	plan.Steps[0].Status = PlanStepRunning
	plan.Steps[0].ToolCallID = "tool-query"
	if !MarkPlanStepUncertain(plan, "tool-query", "EXECUTION_UNCERTAIN") {
		t.Fatal("running step was not marked uncertain")
	}
	if plan.Steps[0].Status != PlanStepUncertain ||
		plan.Steps[1].Status != PlanStepSkipped ||
		plan.Steps[2].Status != PlanStepSkipped ||
		plan.Status != PlanStatusPartial {
		t.Fatalf("unexpected uncertain plan: %+v", plan)
	}

	canceled, err := BuildPlanRevision(nil, planFixtureDraft(), "42", "user", "app", "release", "turn", "sha256:query")
	if err != nil {
		t.Fatal(err)
	}
	CancelPlan(canceled)
	if canceled.Status != PlanStatusCanceled ||
		canceled.Steps[0].Status != PlanStepCanceled ||
		canceled.Steps[1].Status != PlanStepSkipped {
		t.Fatalf("unexpected canceled plan: %+v", canceled)
	}
}

func TestPlanReconcilesAcknowledgedExecutionAndWaitingInput(t *testing.T) {
	plan, err := BuildPlanRevision(nil, planFixtureDraft(), "42", "user", "app", "release", "turn", "sha256:query")
	if err != nil {
		t.Fatal(err)
	}
	plan.Steps[0].Status = PlanStepRunning
	plan.Steps[0].ToolCallID = "tool-discover"
	if !CompletePlanStepFromResult(
		plan, "tool-discover", "execution-discover", "evidence-discover",
		json.RawMessage(`{"items":[]}`),
	) {
		t.Fatal("acknowledged execution was not reconciled")
	}
	if plan.Steps[0].Status != PlanStepSucceeded ||
		plan.Steps[0].ExecutionID != "execution-discover" ||
		plan.Steps[0].EvidenceRef != "evidence-discover" ||
		plan.Steps[0].ResultDigest == "" || plan.Status != PlanStatusRunning {
		t.Fatalf("unexpected reconciled plan: %+v", plan)
	}
	plan.Steps[1].Status = PlanStepWaitingInput
	RecomputePlanStatus(plan)
	if plan.Status != PlanStatusWaitingInput {
		t.Fatalf("waiting-input status was not derived: %+v", plan)
	}
}
