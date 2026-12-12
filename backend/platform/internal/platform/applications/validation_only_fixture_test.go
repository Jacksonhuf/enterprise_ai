package applications

import (
	"context"
	"path/filepath"
	"testing"
)

func TestForceValidationOnlyPublishedAppJSON(t *testing.T) {
	store, err := Open(filepath.Join(t.TempDir(), "state.json"))
	if err != nil {
		t.Fatal(err)
	}
	defer store.Close()
	if got := store.Read().Apps["channel-replenishment"].Draft.ModelPrompt.ModelID; got != ValidationOnlyModelID {
		t.Fatalf("open model_id=%q want %q", got, ValidationOnlyModelID)
	}
	if err = ForceValidationOnlyPublishedApp(context.Background(), store); err != nil {
		t.Fatal(err)
	}
	application := store.Read().Apps["channel-replenishment"]
	if application.Draft.ModelPrompt.ModelID != ValidationOnlyModelID {
		t.Fatalf("draft model_id=%q", application.Draft.ModelPrompt.ModelID)
	}
	release, ok := Current(application)
	if !ok || release.Config.ModelPrompt.ModelID != ValidationOnlyModelID {
		t.Fatalf("release model_id=%q ok=%v", release.Config.ModelPrompt.ModelID, ok)
	}
}
