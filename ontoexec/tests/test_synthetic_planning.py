import json
from decimal import localcontext

import pytest

from app.synthetic_planning import run_case


@pytest.mark.parametrize("name", ["q13", "atp", "work-center"])
def test_case_is_synthetic_deterministic_and_json_native(name):
    first = run_case(name)
    assert first["case"] == name
    assert first["provenance"] == "SYNTHETIC_LOCAL_TEST_ONLY"
    assert json.loads(json.dumps(first, allow_nan=False)) == first
    with localcontext() as context:
        context.prec = 1
        assert run_case(name) == first
    first["result"].clear()
    assert run_case(name)["result"]


def test_q13_applies_qualified_alternate_with_exact_quantities():
    result = run_case("q13")["result"]
    assert result["status"] == "COMPLETE"
    assert result["qualification_receipts"] == ["synthetic-qualification-receipt"]
    assert result["stock_receipts"] == ["synthetic-stock-receipt"]
    row, = result["rows"]
    assert row["raw_shortage"] == {"numerator": "5", "denominator": "1"}
    assert row["net_shortage"] == {"numerator": "0", "denominator": "1"}
    assert row["alternate_used"] == {"numerator": "5", "denominator": "3"}
    assert row["qualification_source"]["source_ref"] == "synthetic-qualification-source"


def test_atp_ranks_only_full_on_time_plans():
    result = run_case("atp")["result"]
    assert result["ranked_on_time_plan_ids"] == ["synthetic-lower-cost", "synthetic-higher-cost"]
    by_id = {row["plan_id"]: row for row in result["plans"]}
    assert by_id["synthetic-lower-cost"]["incremental_cost"] == "3.25"
    assert by_id["synthetic-late"]["full_quantity_available_on"] == "2099-01-03"
    assert by_id["synthetic-partial"]["full_quantity_available_on"] is None
    assert result["confidence_score"] is None


def test_work_center_distinguishes_overload_measured_zero_and_unknown():
    result = run_case("work-center")["result"]
    assert result["include_approved_overtime"] is False
    first, second = result["rows"]
    assert first["available_hours"] == "6"
    assert first["planned_load_ratio"] == "1.500000"
    assert first["actual_hours"] == "0"
    assert second["available_hours"] is None
    assert second["planned_hours"] is None
    assert second["actual_hours"] == "2"
    assert second["actual_load_ratio"] is None


def test_unknown_name_is_rejected():
    with pytest.raises(ValueError, match="Unknown synthetic planning case"):
        run_case("unknown")
