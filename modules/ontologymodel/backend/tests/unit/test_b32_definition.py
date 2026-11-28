"""Analysis-method identity, path validation and digest rules."""

import pytest
from pydantic import ValidationError

from cognitive_platform.domains.b_cognition.b32_model import Definition, Perspective, Step, fingerprint


def definition(**changes):
    steps = (Step(id="clarify", perspective="scope", order=1, objective="Clarify", method="Check scope",
                  description="Identify the scope of the question", necessity="REQUIRED"),)
    return Definition(**({"name": "Order fulfilment", "domain": "demo", "definition": "Analyze orders",
                         "summary": "Compare authorized evidence", "objectives": ("Confirm the observation",),
                         "perspectives": (Perspective(id="scope", name="Scope", description="Order scope"),),
                         "steps": steps, "inputs": (), "outputs": (), "limitations": ()} | changes))


def test_snapshot_digest_matches_round_tripped_content_and_changes_for_a_new_definition():
    row = definition()
    assert fingerprint(row) == fingerprint(Definition.model_validate_json(row.model_dump_json()))
    assert fingerprint(row) != fingerprint(definition(summary="A different summary"))


@pytest.mark.parametrize("update", ({"perspective": "missing"}, {"prerequisites": ("clarify",)},
                                    {"prerequisites": ("unknown",)}, {"necessity": "CONDITIONAL"}))
def test_path_rejects_unknown_or_cyclic_links_and_condition_without_text(update):
    step = definition().steps[0].model_copy(update=update)
    with pytest.raises(ValidationError):
        definition(steps=(step,))
