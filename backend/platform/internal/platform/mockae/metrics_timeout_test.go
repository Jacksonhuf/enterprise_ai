package mockae

import (
	"fmt"
	"net/http/httptest"
	"strings"
	"testing"
)

func TestMetricRejectsOutOfRangeTimeoutBeforeDispatch(t *testing.T) {
	principal := map[string]any{"tenant_id": "42", "actor_user_id": "user", "application_id": "app",
		"application_release_id": "release", "turn_id": "turn"}
	for _, ms := range []int{0, 99, 30001} {
		body := fmt.Sprintf(`{"capability_type":"BASIC_METRIC","target":{"asset_id":"chip-gap-metric"},
			"payload":{"parameters":{"order_id":"SO1002","target_quantity":350}},
			"principal_context":{"tenant_id":"42","actor_user_id":"user","application_id":"app",
				"application_release_id":"release","turn_id":"turn"},
			"correlation_context":{"turn_id":"turn","application_release_id":"release",
				"assistant_message_id":"m","tool_call_id":"t"},"execution_options":{"timeout_ms":%d}}`, ms)
		w := httptest.NewRecorder()
		new(Server).execute(w, httptest.NewRequest("POST", "/", strings.NewReader(body)), principal)
		if w.Code != 400 || !strings.Contains(w.Body.String(), "RESOURCE_LIMIT_EXCEEDED") {
			t.Fatalf("timeout %d: %d %s", ms, w.Code, w.Body.String())
		}
	}
}
