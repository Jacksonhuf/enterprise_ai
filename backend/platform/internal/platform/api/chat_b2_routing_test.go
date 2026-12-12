package api_test

import (
	"context"
	"encoding/json"
	"errors"
	"strings"
	"testing"

	app "github.com/Tencent/WeKnora/internal/platform/applications"
	"github.com/Tencent/WeKnora/internal/platform/governance"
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

func TestB2ShortageMetricConsumesTargetQuantityThroughDE(t *testing.T) {
	t.Setenv("COGNARA_CONTRACT_CAPTURE", "")
	f := setupDEWithDownstream(t, "integrated")
	metricAssetID := "6e06968946e1884650d4a753851ec88d"
	if err := f.store.Update(func(st *app.State) error {
		application := st.Apps["channel-replenishment"]
		release, ok := app.Current(application)
		if !ok {
			return errors.New("missing channel-replenishment release")
		}
		refs := []app.AssetRef{{AssetID: "inventory-policy"}, {AssetID: metricAssetID}}
		for index := range application.Releases {
			if application.Releases[index].ID == release.ID {
				application.Releases[index].Config.CapabilityRefs.AssetRefs = refs
			}
		}
		application.Draft.CapabilityRefs.AssetRefs = refs
		st.Apps[application.ID] = application
		for _, action := range []string{"execution.invoke", "asset.context.read"} {
			found := false
			for _, grant := range st.Grants {
				found = found || grant.Active && grant.TenantID == "42" &&
					grant.SubjectType == "APPLICATION" &&
					grant.SubjectID == application.ID && grant.ResourceType == "ASSET" &&
					grant.ResourceID == metricAssetID && grant.Action == action
			}
			if !found {
				st.Grants = append(st.Grants, app.Grant{
					ID: app.ID("grant"), TenantID: "42", SubjectType: "APPLICATION",
					SubjectID: application.ID, ResourceType: "ASSET",
					ResourceID: metricAssetID, Action: action, Scope: "east", Active: true,
				})
			}
		}
		return nil
	}); err != nil {
		t.Fatal(err)
	}
	enableValidationMetricRoute(t, f)
	release, _ := app.Current(f.store.Read().Apps["channel-replenishment"])
	p, _ := governance.DemoIdentity("demo-user")
	p.ApplicationID = "channel-replenishment"
	p.ReleaseID = release.ID
	p.TurnID = app.ID("turn")
	p.Purpose = "application_turn"
	contextRaw, err := f.client.Do(context.Background(), p, "POST", "/internal/v1/assets/context", map[string]any{
		"asset_refs": []app.AssetRef{{AssetID: metricAssetID}},
		"level":      "EXECUTION_CONTEXT",
	}, "")
	if err != nil {
		t.Fatalf("B2 metric context preflight failed: %v", err)
	}
	var contextBody struct {
		Receipt string `json:"context_receipt"`
	}
	if err := json.Unmarshal(contextRaw, &contextBody); err != nil || contextBody.Receipt == "" {
		t.Fatalf("B2 metric context preflight is invalid: %s (%v)", contextRaw, err)
	}
	executionBody := map[string]any{
		"capability_type": "BASIC_METRIC",
		"target":          map[string]string{"asset_id": metricAssetID},
		"payload":         map[string]any{"parameters": map[string]any{"order_id": "SO1002", "target_quantity": 350}},
		"preconditions":   map[string]string{"context_receipt": contextBody.Receipt},
		"correlation_context": map[string]string{
			"turn_id": p.TurnID, "application_release_id": p.ReleaseID,
			"assistant_message_id": "preflight-message", "tool_call_id": "preflight-tool",
		},
	}
	metricRaw, err := f.client.Do(context.Background(), p, "POST", "/internal/v1/executions", executionBody, "preflight-metric")
	if err != nil {
		t.Fatalf("B2 metric execution preflight failed: %v", err)
	}
	if !strings.Contains(string(metricRaw), `"target_quantity":350`) ||
		!strings.Contains(string(metricRaw), `"value":330`) {
		t.Fatalf("B2 metric execution did not consume target quantity: %s", metricRaw)
	}
	var envelope struct {
		Result struct {
			Value  float64 `json:"value"`
			Detail struct {
				Demand         float64 `json:"demand"`
				OrderQuantity  float64 `json:"order_quantity"`
				TargetQuantity int     `json:"target_quantity"`
				DemandSource   string  `json:"demand_source"`
				Available      float64 `json:"available"`
				Gap            float64 `json:"gap"`
				Formula        string  `json:"formula"`
			} `json:"detail"`
		} `json:"result"`
	}
	if err := json.Unmarshal(metricRaw, &envelope); err != nil {
		t.Fatalf("invalid metric evidence: %s (%v)", metricRaw, err)
	}
	if envelope.Result.Value != 330 || envelope.Result.Detail.Demand != 350 ||
		envelope.Result.Detail.OrderQuantity != 200 || envelope.Result.Detail.TargetQuantity != 350 ||
		envelope.Result.Detail.DemandSource != "TARGET_QUANTITY" ||
		envelope.Result.Detail.Available != 20 || envelope.Result.Detail.Gap != 330 ||
		envelope.Result.Detail.Formula != "max(0, target_quantity - inventory.available_qty)" {
		t.Fatalf("metric evidence did not retain the target-quantity basis: %+v", envelope)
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

func TestValidationChatExplicitServicePathUsesReplenishmentGap(t *testing.T) {
	f := setupDE(t)
	disableValidationMetricRoute(t, f)
	id := f.session()
	out := f.request("demo-user", "POST", "/api/v1/agent-chat/"+id, map[string]string{
		"query": "SO1002需求增加到350后，有多少物料缺口？",
	}, 200)
	if !strings.Contains(string(out), "276.6") {
		t.Fatalf("explicit service path did not return the service result: %s", out)
	}
	answer := f.store.Read().Sessions[id].Messages[len(f.store.Read().Sessions[id].Messages)-1]
	var evidence struct {
		Status     string `json:"status"`
		ServiceRef struct {
			ServiceID string `json:"service_id"`
			Version   string `json:"version"`
		} `json:"service_ref"`
		StepExecutions []struct {
			ID string `json:"execution_id"`
		} `json:"step_executions"`
	}
	if err := json.Unmarshal(answer.Result, &evidence); err != nil {
		t.Fatalf("invalid service evidence: %s (%v)", answer.Result, err)
	}
	if evidence.Status != "SUCCESS" || evidence.ServiceRef.ServiceID != "replenishment-gap" ||
		evidence.ServiceRef.Version != "v1.1" || len(evidence.StepExecutions) == 0 ||
		evidence.StepExecutions[0].ID == "" {
		t.Fatalf("service execution evidence is incomplete: %+v", evidence)
	}
	sawService := false
	for _, resource := range answer.Resources {
		sawService = sawService || resource.Type == "SERVICE" &&
			resource.ID == "replenishment-gap" && resource.Action == "service.invoke"
	}
	if !sawService {
		t.Fatalf("service resource use is missing: %v", answer.Resources)
	}

	f.request("demo-admin", "DELETE", "/api/v1/cognitive/governance/grants/grant-service", nil, 200)
	denied := f.session()
	f.request("demo-user", "POST", "/api/v1/agent-chat/"+denied, map[string]string{
		"query": "SO1002需求增加到350后，有多少物料缺口？",
	}, 403)
}
