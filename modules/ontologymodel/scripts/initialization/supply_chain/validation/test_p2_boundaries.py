"""Offline P2 application prerequisites. No writes to any business system."""

from copy import deepcopy
from decimal import Decimal
import json
from unittest.mock import MagicMock

import pytest

from cognitive_platform.domains.b_cognition import method_drafts
from cognitive_platform.domains.b_cognition.drafts import DraftError
from scripts.initialization.supply_chain.validation import scenarios
from scripts.initialization.supply_chain.validation.test_v2 import bundle
from scripts.initialization.supply_chain.validation.verify_sc01 import check_sc01_scope, verify_result


def test_sc01_filters_do_not_prove_north_access(bundle):
    source = json.loads(bundle[0]["knowledge/metrics.json"])["otd"]["form"]["source"]
    task = dict(mode="RESULT", batch=source["batch"], scale=2, program=dict(source_json=json.dumps(source)),
                requested=dict(date_role="COMMITTED_DATE", start="2026-06-01", end="2026-07-01", unit="%"),
                window=dict(filters=["d0", "d1"]), query=dict(filters={"d0": ["P-N"]}))
    assert not check_sc01_scope(task)
    task["window"]["fixed_dimensions"] = {"d0": "P-S"}
    assert not check_sc01_scope(task)
    task["window"]["fixed_dimensions"] = {"d0": "P-N"}
    assert check_sc01_scope(task)
    changed = dict(source, batch="other")
    with pytest.raises(ValueError, match="source"):
        check_sc01_scope(dict(task, batch="other", program=dict(source_json=json.dumps(changed))))
    task["scale"] = 0
    with pytest.raises(ValueError, match="precision"):
        check_sc01_scope(task)


@pytest.mark.parametrize("change", [{}, {"plant_id": "P-S"}, {"eligible_count": 5},
                                     {"qualified_count": 4}, {"observation_batch": "other"}, {"value": "75.01"}])
def test_sc01_requires_the_reviewed_slice_and_independent_counts(bundle, change):
    data = bundle[2]
    selection = dict(plant="P-N", grade="STRATEGIC", start="2026-06-01", end="2026-07-01")
    result = dict(unit="%", value="75.00")
    rows = dict(metric_results=[dict(data["metric_results"][0], **change)])
    if change:
        with pytest.raises(ValueError):
            verify_result(data, selection, result, rows, "t04-otd-20260702-v1")
    else:
        assert verify_result(data, selection, result, rows, "t04-otd-20260702-v1") == (3, 4)


def test_sc05_pins_the_scope_step_before_the_supply_check(bundle):
    method = json.loads(bundle[0]["knowledge/workbench.json"])["B32_METHOD"]
    form = method_drafts.Form.model_validate(method)
    first, second = method_drafts.inspect(form)["steps"]
    assert first["id"] == "scope" and not first["blocked"]
    assert second["id"] == "check" and second["blocked"]
    prior = method["content"]["steps"][1]["method"][1]["prior"]
    prior["signature"] = first["signature"]
    checked = method_drafts.Form.model_validate(method)
    assert not method_drafts.inspect(checked)["issues"]
    definition = checked.compile()
    assert definition.steps[1].prerequisites == ("scope",)
    assert not definition.references
    method["content"]["steps"][0]["name"] += "（已修改）"
    with pytest.raises(DraftError, match="INCOMPLETE_DEFINITION"):
        method_drafts.Form.model_validate(method).compile()


@pytest.mark.parametrize("request_body", [{}, {"order": " "}, {"quantity": 400}])
def test_q05_no_default_order_or_data_access(request_body):
    data = MagicMock()
    with pytest.raises(ValueError, match="ORDER_REQUIRED"):
        scenarios.april_balance(data, request_body, protect_safety=False)
    data.__getitem__.assert_not_called()


def test_q49_set_quantity_is_a_read_only_simulation(bundle):
    data = deepcopy(bundle[2])
    result = scenarios.april_balance(data, dict(order="SO1002", change="SET", quantity=400),
                                     protect_safety=False)
    assert (result["target"], result["production"]) == (400, 380)
    assert result["gaps"]["COMP_CHIP_X1"] == Decimal("327.6")
    assert data == bundle[2]
