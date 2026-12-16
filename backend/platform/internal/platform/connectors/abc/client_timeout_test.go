package abc

import (
	"testing"
	"time"
)

func TestDefaultA4ClientTimeoutCoversExecutionContextBudget(t *testing.T) {
	if got := (&Client{}).httpClient().Timeout; got < 18*time.Second {
		t.Fatalf("A4 client timeout = %s, want at least the 18s execution-context budget", got)
	}
}
