from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from app.atp_input_boundary import REQUIRED, QualifiedInput, preflight


SNAPSHOT = datetime(2026, 4, 2, 8, tzinfo=UTC)


def inputs():
    return {name: QualifiedInput("PLANT1", SNAPSHOT, (f"ref:{name}",), True) for name in REQUIRED}


def test_input_families_must_all_be_complete_on_same_snapshot():
    data = inputs()
    assert preflight("PLANT1", SNAPSHOT, data) == {"ready": True, "missing": [], "inconsistent": []}
    del data["routing"]
    data["scheduled_load"] = replace(data["scheduled_load"], complete=False)
    data["stock"] = replace(data["stock"], snapshot=SNAPSHOT - timedelta(days=1))
    data["inbound_eligibility"] = replace(data["inbound_eligibility"], plant_id="OTHER")
    assert preflight("PLANT1", SNAPSHOT, data) == {"ready": False, "missing": ["routing", "scheduled_load"],
                                                  "inconsistent": ["stock", "inbound_eligibility"]}


def test_absent_receipts_and_unknown_families_are_not_valid_inputs():
    data = inputs()
    data["capacity_calendar"] = replace(data["capacity_calendar"], receipt_refs=())
    assert preflight("PLANT1", SNAPSHOT, data)["inconsistent"] == ["capacity_calendar"]
    with pytest.raises(ValueError):
        preflight("PLANT1", SNAPSHOT, {**data, "historical_commitments": data["order_bom"]})
