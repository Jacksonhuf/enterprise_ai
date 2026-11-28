"""B3 retains the published B3.2 data shape and the existing A4 route set."""

from dataclasses import asdict

import pytest
from pydantic import ValidationError

from cognitive_platform.domains.a_assets.a123_model import B3_TYPES
from cognitive_platform.domains.a_assets.a4_model import DiscoverQuery
from cognitive_platform.domains.b_cognition.b3_model import DEFINITIONS, Experience, fingerprint, snapshot
from cognitive_platform.domains.b_cognition.b32_model import B3Reference, Definition, Perspective, ReferenceUse, Step
from cognitive_platform.domains.b_cognition.b32_model import fingerprint as original_fingerprint
from cognitive_platform.main import app


def test_b32_snapshot_keeps_legacy_shape_and_digest():
    definition = Definition(
        name="Order method", domain="demo", definition="Check fulfilment", summary="Use authorized reference evidence",
        objectives=("Verify scope",), perspectives=(Perspective(id="scope", name="Scope", description="Check scope"),),
        steps=(Step(id="S1", perspective="scope", order=1, objective="Verify", method="Review",
                    description="Check context", necessity="REQUIRED"),), inputs=(), outputs=(), limitations=(),
        references=(ReferenceUse(target=B3Reference(kind="B3.1", object_id="demo", revision=1, digest="1" * 64),
                                 purpose="Compare reusable experience"),),
    )
    document = definition.model_dump(mode="json")
    assert "condition" not in document["references"][0]
    digest = fingerprint("B3.2", definition)
    assert digest == original_fingerprint(Definition.model_validate_json(definition.model_dump_json()))
    assert set(asdict(snapshot("B3.2", "test", 1, digest, definition))) == {"object_id", "revision", "digest", "definition"}


def test_five_independent_categories_and_http_surface():
    assert set(B3_TYPES.values()) == set(DEFINITIONS)
    for kind, category in B3_TYPES.items():
        assert DiscoverQuery(kind=kind.name, category="B3", prefer_kinds=(category,)).kind == kind.name
    assert {path for path in app.openapi()["paths"] if path.startswith("/api/a4/")} == {
        "/api/a4/assets", "/api/a4/assets/{asset_id}/context",
    }
    common = dict(name="One experience", domain="demo", summary="Compare", definition="Compare approved evidence",
                  limitations=("No current result",), sources=("DEMO",), background=("Fulfilment",),
                  insights=("Verify scope",), applicability=("Applies to comparable orders",))
    reference = B3Reference(kind="B3.2", object_id="demo", revision=1, digest="1" * 64)
    for use in (ReferenceUse(target=reference, position="S1", purpose="Wrong category field"),
                ReferenceUse(target=reference, position="insights", purpose="Condition required", necessity="CONDITIONAL")):
        with pytest.raises(ValidationError):
            Experience(**common, references=(use,))
