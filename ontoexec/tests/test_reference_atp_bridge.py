"""The current reference ATP engine keeps the four scenario standards stable."""
from __future__ import annotations

from app import atp_bridge


def test_reference_atp_scenarios_match_current_standard():
    cases = {
        "svc.scenario.rush-insert": ({"order_id": "SO1001"}, "2026-04-08", "Overtime", 3680.0),
        "svc.scenario.qty-increase": ({"order_id": "SO1002", "new_qty": 350}, "2026-04-07", "Standard", 0.0),
        "svc.scenario.material-delay": (
            {"order_id": "SO1002", "item_id": "COMP_CHIP_X1", "delay_days": 3},
            "2026-04-05",
            "Standard",
            0.0,
        ),
        "svc.scenario.capacity-bottleneck": (
            {"order_id": "SO1002", "work_center": "WC_SMT_01"},
            "2026-04-02",
            "AlternativeRouting",
            900.0,
        ),
    }
    for service_id, (inputs, date, commitment_type, cost) in cases.items():
        summary = atp_bridge.run(service_id, inputs)["atp_summary"]
        recommended = summary["recommended"]
        assert recommended["committed_date"] == date
        assert recommended["commitment_type"] == commitment_type
        assert recommended["cost_impact"] == cost
