package api_test

import (
	"io"
	"net/http"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func TestFGDEOutboxHealthExhaustionAndCorruption(t *testing.T) {
	if os.Getenv("COGNARA_REQUIRE_FG_DE_TESTS") != "1" {
		t.Skip("real D/E health process")
	}
	f := setup(t)
	data := t.TempDir()
	base, stop := startFgAPI(t, f.client.ServiceToken, f.host.URL, data, "rules")
	defer stop()
	path := filepath.Join(data, "fg_event_outbox.jsonl")
	get := func(status int) map[string]any {
		t.Helper()
		response, err := http.Get(base + "/healthz")
		if err != nil {
			t.Fatal(err)
		}
		defer response.Body.Close()
		raw, err := io.ReadAll(response.Body)
		if err != nil {
			t.Fatal(err)
		}
		if response.StatusCode != status {
			t.Fatalf("health status %d: %s", response.StatusCode, raw)
		}
		if strings.Contains(string(raw), "private-") {
			t.Fatal("health exposed queue payload/credentials")
		}
		return decode(t, raw)
	}
	if err := os.WriteFile(path, []byte(`{"kind":"usage-events","headers":{"Authorization":"private-token"},"event":{"event_id":"private-event"},"attempts":8,"next_at":0}`+"\n"), 0600); err != nil {
		t.Fatal(err)
	}
	health := get(200)
	if health["outbox_pending"] != float64(0) || health["outbox_total"] != float64(1) || health["outbox_exhausted"] != float64(1) || health["outbox_delivery_status"] != "EXHAUSTED" {
		t.Fatal(health)
	}
	if err := os.WriteFile(path, []byte(`{"private-token":`), 0600); err != nil {
		t.Fatal(err)
	}
	health = get(503)
	if health["outbox_delivery_status"] != "UNAVAILABLE" || health["outbox_pending"] != nil {
		t.Fatal(health)
	}
	if err := os.Remove(path); err != nil {
		t.Fatal(err)
	}
	if err := os.Mkdir(path, 0700); err != nil {
		t.Fatal(err)
	}
	if health = get(503); health["outbox_delivery_status"] != "UNAVAILABLE" {
		t.Fatal(health)
	}
	if err := os.Remove(path); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(path, nil, 0600); err != nil {
		t.Fatal(err)
	}
	health = get(200)
	if health["outbox_total"] != float64(0) || health["outbox_delivery_status"] != "CLEAR" {
		t.Fatal(health)
	}
	if len(f.store.Read().Usage) != 0 {
		t.Fatal("health probe delivered business events")
	}
}
