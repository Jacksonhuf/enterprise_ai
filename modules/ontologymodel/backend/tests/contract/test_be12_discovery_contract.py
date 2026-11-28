"""Synthetic future supply uses the existing section shape and discovery controls."""

from dataclasses import replace

import pytest

from cognitive_platform.domains.a_assets.a4_model import A4Error, DiscoverQuery, ExactReference
from cognitive_platform.domains.a_assets.a4_rank import rank


@pytest.mark.parametrize("professional_type", ("B2.4", "B2.5", "B3.2"))
def test_future_supply_supports_unknown_safe_sections(professional_type):
    asset_id = "a" * 32
    document = {
        "asset": {"asset_id": asset_id, "kind": "DEMO", "name": "合成资产", "description": "",
                  "tags": (), "version": {"professional_version": "1", "activation_revision": 1}},
        "digest": "c" * 64,
        "professional_type": professional_type,
        "professional_name": "合成专业名称",
        "professional_domain": "demo",
        "units": [{"unit": None, "object_id": "synthetic-id", "sections": [
            {"kind": "FUTURE_SECTION", "source": "isolated/demo", "text": "样例审核步骤与交接依据"},
        ]}],
    }
    ranked = rank({asset_id: document}, (), DiscoverQuery(clues=("审核步骤",), prefer_kinds=(professional_type,)))
    assert ranked[0]["type_preferred"]
    assert ranked[0]["matches"][0]["evidence"] == [
        {"clue": "审核步骤", "origin": "ORIGINAL", "field": "FUTURE_SECTION",
         "source": "isolated/demo", "match": "PARTIAL"},
    ]


def test_extended_model_rejects_ambiguous_controls_and_bad_exact_references():
    query = DiscoverQuery(query="deterministic")
    for fields in ({"after": "a" * 32}, {"clues": ["bad type"]}, {"cursor": "invalid"},
                   {"include_related": "false"}, {"prefer_kinds": ("B9.2",)}):
        with pytest.raises(A4Error, match="INVALID_REQUEST"):
            replace(query, **fields)
    with pytest.raises(A4Error, match="INVALID_REQUEST"):
        ExactReference("1", "a" * 64, 1, iri="bare-string", semantic_kind="CLASS")
