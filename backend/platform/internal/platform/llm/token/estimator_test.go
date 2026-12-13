package token

import (
	"encoding/json"
	"strings"
	"testing"
)

func TestEstimatorCountsExtendedContext(t *testing.T) {
	estimator, err := NewEstimator()
	if err != nil {
		t.Fatal(err)
	}
	image := "https://example.com/image.png"
	message := Message{
		Role: "assistant", Content: strings.Repeat("answer ", 20),
		ReasoningContent: "private reasoning",
		ReasoningMetadata: Metadata{"thinking": json.RawMessage(`{"signature":"opaque"}`)},
		ToolCalls: []ToolCall{{
			Function: FunctionCall{Name: "lookup", Arguments: `{"id":"SO1002"}`},
			ProviderMetadata: Metadata{"sig": json.RawMessage(`"opaque"`)},
		}},
		MultiContent: []ContentPart{{Type: "text", Text: "visible"}, {Type: "image_url", ImageURL: &image}},
	}
	estimated := estimator.EstimateMessage(&message)
	if estimated <= estimatedImageTokens {
		t.Fatalf("expected reasoning, tool and image cost, got %d", estimated)
	}
	withoutArtifacts := estimated - estimator.EstimateReasoningArtifacts(&message)
	if withoutArtifacts >= estimated {
		t.Fatal("provider reasoning artifacts were not counted")
	}
}

func TestScaleIsClampedAndUnscaledCopyIsIndependent(t *testing.T) {
	estimator, err := NewEstimator()
	if err != nil {
		t.Fatal(err)
	}
	estimator.SetScale(99)
	if estimator.Scale() != MaxScale {
		t.Fatalf("expected max scale, got %f", estimator.Scale())
	}
	unscaled := estimator.Unscaled()
	if unscaled.Scale() != 1 || estimator.Scale() != MaxScale {
		t.Fatal("unscaled estimator mutated its source")
	}
	estimator.SetScale(-1)
	if estimator.Scale() != 1 {
		t.Fatalf("invalid scale should reset to one, got %f", estimator.Scale())
	}
}
