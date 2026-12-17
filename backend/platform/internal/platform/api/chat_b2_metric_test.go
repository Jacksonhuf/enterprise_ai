package api

import (
	"encoding/json"
	"strings"
	"testing"

	app "github.com/Tencent/WeKnora/internal/platform/applications"
)

func TestProjectChatMetricResultPrefersSummaryAndGap(t *testing.T) {
	summaryRaw := []byte(`{"execution_id":"exec-summary","status":"SUCCESS","result":{"summary":"芯片缺口 276.6"}}`)
	got, err := projectChatMetricResult(summaryRaw, "chip-gap-metric")
	if err != nil || !strings.Contains(got.Content, "芯片缺口 276.6") || strings.Contains(got.Content, "B2") || got.ExecutionID != "exec-summary" {
		t.Fatalf("summary projection failed: %+v %v", got, err)
	}
	var envelope map[string]any
	if err := json.Unmarshal(got.Envelope, &envelope); err != nil || envelope["target_asset_id"] != "chip-gap-metric" {
		t.Fatalf("envelope missing target_asset_id: %s", got.Envelope)
	}

	gapRaw := []byte(`{"execution_id":"exec-gap","status":"SUCCESS","result":{"value":180,"detail":{"demand":200,"available":20,"gap":180}}}`)
	got, err = projectChatMetricResult(gapRaw, "6e06968946e1884650d4a753851ec88d")
	if err != nil || !strings.Contains(got.Content, "物料缺口 180") || strings.Contains(got.Content, "6e06968946e1884650d4a753851ec88d") {
		t.Fatalf("gap projection failed: %+v %v", got, err)
	}
}

func TestConfiguredMetricAssetIDsPreferA4OverLegacy(t *testing.T) {
	release := app.Release{Config: app.Config{CapabilityRefs: app.CapabilityRefs{
		AssetRefs: []app.AssetRef{
			{AssetID: "inventory-policy"},
			{AssetID: "chip-gap-metric"},
			{AssetID: "6e06968946e1884650d4a753851ec88d"},
		},
	}}}
	ids := configuredMetricAssetIDs(release)
	if len(ids) != 2 || ids[0] != "6e06968946e1884650d4a753851ec88d" || ids[1] != "chip-gap-metric" {
		t.Fatalf("unexpected metric asset order: %v", ids)
	}
}

func TestReleaseAllowsCognitiveExecute(t *testing.T) {
	if releaseAllowsCognitiveExecute(app.Release{}) {
		t.Fatal("empty release should not allow execute")
	}
	release := app.Release{Config: app.Config{CapabilityRefs: app.CapabilityRefs{
		ToolNames: []string{"cognitive_execute"},
	}}}
	if !releaseAllowsCognitiveExecute(release) {
		t.Fatal("cognitive_execute should allow metric path")
	}
}
