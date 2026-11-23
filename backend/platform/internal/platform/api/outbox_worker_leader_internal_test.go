package api

import (
	"context"
	"os"
	"testing"

	app "github.com/Tencent/WeKnora/internal/platform/applications"
)

func TestRunOutboxFlushAsLeaderRespectsStaticLeader(t *testing.T) {
	store, err := app.Open(t.TempDir() + "/state.json")
	if err != nil {
		t.Fatal(err)
	}
	s := &Server{Store: store, ServiceToken: "tok", SigningKey: []byte("k")}
	s.workerInstanceID = "worker-b"
	t.Setenv("COGNARA_OUTBOX_WORKER_LEADER_ID", "worker-a")
	t.Cleanup(func() { os.Unsetenv("COGNARA_OUTBOX_WORKER_LEADER_ID") })
	_, skipped, reason, err := s.runOutboxFlushAsLeader(context.Background())
	if err != nil || !skipped || reason != "not_configured_leader" {
		t.Fatalf("got skipped=%v reason=%q err=%v", skipped, reason, err)
	}
	s.workerInstanceID = "worker-a"
	_, skipped, reason, err = s.runOutboxFlushAsLeader(context.Background())
	if err != nil || skipped {
		t.Fatalf("leader should run flush path skipped=%v reason=%q err=%v", skipped, reason, err)
	}
}