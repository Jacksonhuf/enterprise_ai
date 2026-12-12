package applications

import (
	"errors"
	"path/filepath"
	"slices"
	"testing"
)

func TestPersistenceIsolationAndRollback(t *testing.T) {
	path := filepath.Join(t.TempDir(), "state.json")
	s, e := Open(path)
	if e != nil {
		t.Fatal(e)
	}
	id := "channel-replenishment"
	snapshot := s.Read()
	a := snapshot.Apps[id]
	a.Draft.Basic.Name = "leaked"
	snapshot.Apps[id] = a
	if s.Read().Apps[id].Draft.Basic.Name == "leaked" {
		t.Fatal("read exposed state")
	}
	err := s.Update(func(st *State) error {
		a := st.Apps[id]
		a.Draft.Basic.Name = "rollback"
		st.Apps[id] = a
		return errors.New("reject")
	})
	if err == nil || s.Read().Apps[id].Draft.Basic.Name == "rollback" {
		t.Fatal("failed transaction committed")
	}
	if e = s.Update(func(st *State) error { a := st.Apps[id]; a.Draft.Basic.Name = "persisted"; st.Apps[id] = a; return nil }); e != nil {
		t.Fatal(e)
	}
	reopened, e := Open(path)
	if e != nil || reopened.Read().Apps[id].Draft.Basic.Name != "persisted" {
		t.Fatal("restart lost state", e)
	}
}

func TestSeedEnablesAssetContextAndBoundedPlanning(t *testing.T) {
	s, err := Open(filepath.Join(t.TempDir(), "state.json"))
	if err != nil {
		t.Fatal(err)
	}
	state := s.Read()
	application := state.Apps["channel-replenishment"]
	release, ok := Current(application)
	if !ok {
		t.Fatal("seed release missing")
	}
	if release.Config.ModelPrompt.ModelID != DefaultPublishedModelID {
		t.Fatalf("seed model_id=%q want %q", release.Config.ModelPrompt.ModelID, DefaultPublishedModelID)
	}
	if application.Draft.ModelPrompt.ModelID != DefaultPublishedModelID {
		t.Fatalf("draft model_id=%q want %q", application.Draft.ModelPrompt.ModelID, DefaultPublishedModelID)
	}
	if release.Config.ModelPrompt.ModelID == ValidationOnlyModelID {
		t.Fatal("seed acceptance app must not default to validation-only")
	}
	for _, tool := range []string{
		"cognitive_execute",
		"cognitive_call_service",
		"cognitive_discover_assets",
		"cognitive_get_asset_context",
		"cognitive_update_plan",
	} {
		if !slices.Contains(release.Config.CapabilityRefs.ToolNames, tool) {
			t.Fatalf("seed release missing tool %s", tool)
		}
	}
	for _, assetID := range []string{"inventory-policy", "chip-gap-metric"} {
		found := false
		for _, grant := range state.Grants {
			if grant.ResourceID == assetID && grant.Active &&
				(grant.Action == "asset.context.read" || grant.Action == "execution.invoke") {
				found = true
			}
		}
		if !found {
			t.Fatalf("seed missing discovery-compatible grant for %s", assetID)
		}
	}
}
