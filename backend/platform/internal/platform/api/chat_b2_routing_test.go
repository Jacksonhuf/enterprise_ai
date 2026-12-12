package api_test

import (
	"encoding/json"
	"strings"
	"testing"

	app "github.com/Tencent/WeKnora/internal/platform/applications"
)

func TestValidationChatPrefersB2MetricOverDemoService(t *testing.T) {
	f := setup(t)
	enableValidationMetricRoute(t, f)
	id := f.session()
	raw := f.request("demo-user", "POST", "/api/v1/agent-chat/"+id, map[string]string{
		"query": "SO1002需求增加到350后，有多少物料缺口？",
	}, 200)
	if !strings.Contains(string(raw), "276.6") {
		t.Fatalf("expected metric summary in stream: %s", raw)
	}
	messages := f.store.Read().Sessions[id].Messages
	if len(messages) < 2 {
		t.Fatal("chat turn was not persisted")
	}
	answer := messages[len(messages)-1]
	var meta struct {
		Asset string `json:"target_asset_id"`
	}
	if err := json.Unmarshal(answer.Result, &meta); err != nil || meta.Asset != "chip-gap-metric" {
		t.Fatalf("expected target_asset_id chip-gap-metric, got %s (%v)", answer.Result, err)
	}
	sawAsset, sawService := false, false
	for _, resource := range answer.Resources {
		if resource.Type == "ASSET" && resource.ID == "chip-gap-metric" {
			sawAsset = true
		}
		if resource.Type == "SERVICE" && resource.ID == "replenishment-gap" {
			sawService = true
		}
	}
	if !sawAsset || sawService {
		t.Fatalf("resources=%v want ASSET chip-gap-metric without replenishment-gap", answer.Resources)
	}
}

func TestValidationChatFallsBackWhenMetricContextNotReady(t *testing.T) {
	f := setupDE(t)
	if err := f.store.Update(func(st *app.State) error {
		application := st.Apps["channel-replenishment"]
		release, ok := app.Current(application)
		if !ok {
			t.Fatal("missing release")
		}
		release.Config.CapabilityRefs.ToolNames = append([]string{}, release.Config.CapabilityRefs.ToolNames...)
		hasExecute := false
		for _, tool := range release.Config.CapabilityRefs.ToolNames {
			if tool == "cognitive_execute" {
				hasExecute = true
			}
		}
		if !hasExecute {
			release.Config.CapabilityRefs.ToolNames = append(release.Config.CapabilityRefs.ToolNames, "cognitive_execute")
		}
		application.Releases[len(application.Releases)-1] = release
		st.Apps[application.ID] = application
		return nil
	}); err != nil {
		t.Fatal(err)
	}
	id := f.session()
	f.request("demo-user", "POST", "/api/v1/agent-chat/"+id, map[string]string{
		"query": "SO1002需求增加到350后，有多少物料缺口？",
	}, 200)
	answer := f.store.Read().Sessions[id].Messages[len(f.store.Read().Sessions[id].Messages)-1]
	sawService := false
	for _, resource := range answer.Resources {
		if resource.Type == "SERVICE" && resource.ID == "replenishment-gap" {
			sawService = true
		}
	}
	if !sawService {
		t.Fatalf("expected soft fallback to replenishment-gap when metric not ready, resources=%v", answer.Resources)
	}
}
