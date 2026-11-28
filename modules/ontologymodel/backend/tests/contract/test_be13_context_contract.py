"""Keep the bundle request bounded and leave HTTP registration unchanged."""

from dataclasses import replace

import pytest

from cognitive_platform.domains.a_assets.a4_model import (
    A4Error, ContextBudget, ContextQuery, ContextReference, DiscoverQuery, ExactReference, View,
)
from cognitive_platform.main import app
from cognitive_platform.shared.errors import AuthorizationDenied


def test_bundle_shape_and_a4_http_compatibility():
    ref = ContextReference("a" * 32)
    query = ContextQuery((ref,))
    assert query.level.value == "STANDARD" and query.depth == 1
    assert DiscoverQuery(kind="B32_METHOD", category="B3", prefer_kinds=("B3.2",)).kind == "B32_METHOD"
    paths = {path for path in app.openapi()["paths"] if path.startswith("/api/a4/")}
    assert paths == {"/api/a4/assets", "/api/a4/assets/{asset_id}/context"}
    for fields in ({"depth": 3}, {"references": (ref,) * 9}, {"include_related": 1}):
        with pytest.raises(A4Error, match="INVALID_REQUEST"):
            replace(query, **fields)
    with pytest.raises(A4Error, match="INVALID_REQUEST"):
        ContextBudget(seconds=16)
    with pytest.raises(AuthorizationDenied):
        ContextReference("invalid asset")
    with pytest.raises(A4Error, match="INVALID_REQUEST"):
        ContextQuery((replace(ref, exact=ExactReference("1", "a" * 64, 1)),), view=View.GOVERNANCE)
