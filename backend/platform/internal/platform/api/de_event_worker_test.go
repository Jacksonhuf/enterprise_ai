package api_test

import (
	"encoding/json"
	"net/http"
	"os"
	"path/filepath"
	"testing"
	"time"
)

func TestFGDEIdleEventWorkerDeliversWithoutBusinessTraffic(t *testing.T) {
	if os.Getenv("COGNARA_REQUIRE_FG_DE_TESTS") != "1" {
		t.Skip("real idle event worker")
	}
	t.Setenv("DE_FG_EVENT_OUTBOX_INTERVAL_SEC", "1")
	f := setup(t)
	data := t.TempDir()
	row := `{"outbox_id":"idle-record","kind":"usage-events","headers":{},"event":{"event_id":"idle-usage","occurred_at":"2026-11-26T00:00:00Z","producer":"E","tenant_id":"42","application_id":"channel-replenishment","capability":"replenishment-gap","count":1,"unit":"CALL","execution_id":"idle-execution"},"attempts":0,"next_at":0}`
	if err := os.WriteFile(filepath.Join(data, "fg_event_outbox.jsonl"), []byte(row+"\n"), 0600); err != nil {
		t.Fatal(err)
	}
	base, stop := startFgAPI(t, f.client.ServiceToken, f.host.URL, data, "rules")
	defer stop()
	deadline := time.Now().Add(6 * time.Second)
	for time.Now().Before(deadline) {
		response, err := http.Get(base + "/healthz")
		if err != nil {
			t.Fatal(err)
		}
		var health map[string]any
		err = json.NewDecoder(response.Body).Decode(&health)
		response.Body.Close()
		if err != nil {
			t.Fatal(err)
		}
		if health["outbox_total"] == float64(0) && len(f.store.Read().Usage) == 1 {
			if f.store.Read().Usage[0]["event_id"] != "idle-usage" {
				t.Fatal("wrong event consumed")
			}
			return
		}
		time.Sleep(50 * time.Millisecond)
	}
	t.Fatal("idle background worker did not deliver to actual G receiver")
}
