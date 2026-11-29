from contextlib import contextmanager

import pytest
from pydantic import ValidationError

from cognitive_platform.domains.a_assets.a4_search import serialize_content
from cognitive_platform.domains.b_cognition.b2_model import B2Error, Condition, FieldReference, Key, Rule, RuleExpression
from cognitive_platform.domains.b_cognition.b2_service import B2Service
from cognitive_platform.domains.b_cognition.search_content import ContentSection, ProfessionalContent, SemanticUnit
from cognitive_platform.domains.g_governance.access_control import AccessControl
from cognitive_platform.shared.errors import AuthorizationDenied
from scripts.poc.be11.sample import semantic


@pytest.mark.parametrize(("kind", "sections"), (
    ("B2.4", ("PROCESS_STEP", "ENTRY_CRITERION")),
    ("B2.5", ("SCOPE", "POLICY_SOURCE")),
    ("B3.2", ("ANALYSIS_GOAL", "ANALYSIS_PATH")),
    ("B3.4", ("APPLICABILITY", "RISK", "JUDGMENT")),
))
def test_future_professional_sections_use_same_contract(kind, sections):
    supplied = ProfessionalContent(kind, "contract-only", "2", "d" * 64, "test", tuple(
        ContentSection(label, f"DEMO {label}", f"{kind}/example", "en") for label in sections
    ))
    row = serialize_content(supplied)
    assert row["professional_type"] == kind
    assert [section["kind"] for section in row["sections"]] == list(sections)
    assert all(section["source"] == f"{kind}/example" and section["language"] == "en"
               for section in row["sections"])


class OpenTestAccess:
    def authorize(self, evidence, request):
        return request


class Store:
    @contextmanager
    def transaction(self, *, readonly=False):
        yield self

    def get(self, *args, **kwargs):
        return None

    def append(self, snapshot):
        self.written = snapshot


class Index:
    def unit(self, evidence, ref):
        if ref.iri.endswith("missing"):
            raise AuthorizationDenied()
        return SemanticUnit(ref.iri, (ref.kind,), ("urn:test:commitment",), ("http://www.w3.org/2001/XMLSchema#date",))


def test_b2_expression_validation_and_no_execution():
    repo = Store()
    service = B2Service(repo, access=OpenTestAccess(), semantic=Index())
    key = Key(kind="RULE", object_id="test-rule")
    actual = FieldReference(field=semantic("c" * 64, "actual_delivery_date", "DATATYPE_PROPERTY"), datatype="date")
    promised = FieldReference(
        field=semantic("c" * 64, "commitment_committed_date", "DATATYPE_PROPERTY"), datatype="date")
    condition = Condition(left=actual, operator="GT", right=promised)
    rule = Rule(name="交付测试", domain="test", definition="比较交付日期", applicability="已选承诺",
                decision="日期晚于承诺", outcomes="晚于为异常")
    assert service.create(None, key, rule).validation == "KNOWLEDGE_ONLY"
    with pytest.raises(ValidationError):
        Condition(left=actual, operator="EVAL", right=promised)
    with pytest.raises(ValidationError):
        RuleExpression(abnormal_when=condition, sql="SELECT 1")
    structured = rule.model_copy(update={"expression": RuleExpression(abnormal_when=condition)})
    result = service.create(None, key, structured)
    assert (result.validation, result.readiness) == ("STATIC_PASSED", "NOT_READY")
    broken = condition.model_copy(update={"right": promised.model_copy(update={"datatype": "string"})})
    with pytest.raises(B2Error, match="INVALID_FIELD_TYPE"):
        service.create(None, key, rule.model_copy(update={"expression": RuleExpression(abnormal_when=broken)}))
    missing = rule.model_copy(update={"references": (semantic("c" * 64, "missing", "CLASS"),)})
    with pytest.raises(B2Error, match="REFERENCE_UNAVAILABLE"):
        service.create(None, key, missing)
    with pytest.raises(AuthorizationDenied):
        B2Service(repo, access=AccessControl()).create(None, key, rule)
