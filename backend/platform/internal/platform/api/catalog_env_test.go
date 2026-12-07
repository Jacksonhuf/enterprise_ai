package api

import (
	"os"
	"testing"
)

func TestMain(m *testing.M) {
	// The broad API test suite predates the A4 default and uses local D/E
	// fixtures. Keep that compatibility explicit; default-mode behavior is
	// covered separately below.
	_ = os.Setenv("FG_CATALOG_MODE", catalogModeBridge)
	os.Exit(m.Run())
}

func TestCatalogModeDefaultsToA4(t *testing.T) {
	t.Setenv("FG_CATALOG_MODE", "")
	if got := envCatalogMode(); got != catalogModeABC {
		t.Fatalf("default catalog mode = %q, want %q", got, catalogModeABC)
	}
	if got := ResolveCatalogSource("", "http://de.invalid"); got != "ABC_A4" {
		t.Fatalf("default catalog source = %q, want ABC_A4", got)
	}
}

func TestInvalidCatalogModeDoesNotMapToCompatibilityBridge(t *testing.T) {
	if got := ResolveCatalogSource("unexpected", "http://de.invalid"); got != "CONFIGURATION_INVALID" {
		t.Fatalf("invalid catalog source = %q, want CONFIGURATION_INVALID", got)
	}
}
