"""Document v1 boundaries against current SC-03. No rule engine or live writes."""

from unittest.mock import Mock

import pytest
from pydantic import ValidationError

from backend.tests.contract.test_t04_metric_contract import MemoryRepository
from cognitive_platform.domains.b_cognition import b2_model as b
from cognitive_platform.domains.b_cognition.b2_service import B2Service
from cognitive_platform.domains.b_cognition.b2_mysql import _snapshot
from scripts.initialization.supply_chain import local_02_metrics as local
from scripts.initialization.supply_chain.knowledge.payloads import otd_expression


@pytest.fixture
def definitions():
    _, data, values = local.inputs()
    seed, = (a for a in data["knowledge/seeds"]["assets"] if a["id"] == "cr03")
    assert seed["depends"] == ["alt-equivalent", "cert-validity", "contract-allows"]
    assert [p["logic"] for p in seed["policies"]] == ["STRONG_KLEENE", "REQUIRE_COMPLETE"]
    return values


def test_cr03_snapshot_persists_knowledge_not_evaluation(definitions):
    for name in local.RULES:
        rule = definitions[name]
        restored = _snapshot(dict(object_id=name, kind="RULE", revision=1, digest=b.fingerprint(rule),
                                  definition_json=rule.model_dump_json()))
        assert restored.definition == rule and restored.validation == "KNOWLEDGE_ONLY"
        assert restored.readiness == "NOT_READY"
        assert len(rule.references) == 1 and type(rule.references[0]) is b.B1Reference


@pytest.mark.parametrize("field,value", [("constraint", "HARD"), ("constraint", "SOFT"),
                                         ("policy", "REQUIRE_COMPLETE"), ("policy", "STRONG_KLEENE"),
                                         ("evidence", ("first", "second")), ("missing", "TECHNICAL_ERROR")])
def test_v1_does_not_claim_structured_policy_support(field, value):
    _, expression = otd_expression(local.ap.candidate().b1)
    payload = expression.model_dump()
    assert payload["applies"] and payload["abnormal_when"] and payload["missing"] == "UNDETERMINED"
    with pytest.raises(ValidationError):
        b.RuleExpression.model_validate({**payload, field: value})


def test_exact_typed_references_and_budget(definitions):
    service = B2Service(MemoryRepository(), access=Mock(), semantic=Mock())
    metric = definitions["projected-availability"]
    ref = local.reference("projected-availability", metric)
    service.create(None, ref.key(), metric)
    rule = definitions["cr03"]
    key = b.Key(kind="RULE", object_id="cr03")
    linked = rule.model_copy(update={"references": (ref,)})
    assert service.create(None, key, linked).readiness == "NOT_READY"
    assert service.dependencies(None, key, 1) == (ref,)
    for wrong in (ref.model_copy(update={"digest": "a" * 64}), ref.model_copy(update={"revision": 2})):
        with pytest.raises(b.B2Error, match="REFERENCE_UNAVAILABLE"):
            service.edit(None, key, linked.model_copy(update={"references": (wrong,)}), expected_revision=1)
    self_ref = local.reference("cr03", linked)
    with pytest.raises(b.B2Error, match="INVALID_REFERENCE"):
        service.edit(None, key, linked.model_copy(update={"references": (self_ref,)}), expected_revision=1)
    with pytest.raises(ValidationError):
        b.Rule.model_validate({**rule.model_dump(), "references": (ref,) * 25})


def test_repeated_rule_key_via_historical_revision_is_not_a_transitive_guard(definitions):
    service = B2Service(MemoryRepository(), access=Mock(), semantic=Mock())
    first, other = definitions["cr03"], definitions["cert-validity"]
    a = local.reference("cr03", first)
    service.create(None, a.key(), first)
    second = other.model_copy(update={"references": (a,)})
    b_ref = local.reference("cert-validity", second)
    service.create(None, b_ref.key(), second)
    result = service.edit(None, a.key(), first.model_copy(update={"references": (b_ref,)}), expected_revision=1)
    # A@2 -> B@1 -> A@1 is acyclic by revision. v1 checks direct references only.
    assert result.revision == 2 and result.readiness == "NOT_READY"
    assert service.get(None, a.key(), revision=1).digest == a.digest
