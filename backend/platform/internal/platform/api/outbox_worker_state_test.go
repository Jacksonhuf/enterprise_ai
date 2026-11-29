package api

import "testing"

func TestOutboxWorkerDeliveredTotalSurvivesIdleTick(t *testing.T) {
	s := &Server{}
	s.noteOutboxWorkerTick(2, false)
	s.noteOutboxWorkerTick(0, false)

	snapshot := s.outboxWorkerSnapshot()
	if snapshot["last_tick_delivered"] != 0 {
		t.Fatalf("last_tick_delivered=%v", snapshot["last_tick_delivered"])
	}
	if snapshot["delivered_total"] != 2 {
		t.Fatalf("delivered_total=%v", snapshot["delivered_total"])
	}
}
