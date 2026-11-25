"""Public upstream services with synthetic repositories and authorization providers."""

from dataclasses import replace
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from pydantic import ValidationError

from backend.tests.unit.test_a5_mapping import EVIDENCE, Memory, Identity, fixture
from backend.tests.unit.test_be10_c2_runtime import EVIDENCE as C2_EVIDENCE
from backend.tests.unit.test_be10_c2_runtime import KEY, runtime, query
from cognitive_platform.domains.a_assets.a123_model import AssetKind, ProfessionalRef
from cognitive_platform.domains.a_assets.a6_model import ProfessionalVersion
from cognitive_platform.domains.a_assets.a6_service import (
    B1LifecycleAdapter, LifecycleService, ReviewDecision, ReviewerAuthorization,
)
from cognitive_platform.domains.b_cognition.b1_model import level
from cognitive_platform.domains.b_cognition.b1_service import B1Service
from cognitive_platform.domains.c_resources.c1_service import C1Service
from cognitive_platform.domains.c_resources.c2_dependencies import PublicDependencies
from cognitive_platform.domains.c_resources.c2_model import C2Error, Query, QueryRequest, QueryResult
from cognitive_platform.domains.c_resources.c2_obda import compile_config
from cognitive_platform.shared.errors import AuthorizationDenied


@pytest.fixture
def boundary():
    a5, b1_store, c1_store, structure, policy, candidates = fixture()
    for source in c1_store.sources.values():
        source.update(credential_ref="TEST_ONLY_REFERENCE", host="127.0.0.1", port=3306)
    b1_version = b1_store.version
    b1_store.version = lambda key, lock=False: {
        **b1_version(key, lock=lock), "validation": (
            level(1, "PASSED", "test"), level(2, "PASSED", "test"),
            level(3, "PASSED", "test"), level(4, "NOT_APPLICABLE", "test"),
        ),
    }
    reviewed_at = datetime.now(UTC)
    reviews = [{"revision": 1, "outcome": "APPROVED", "created_at": reviewed_at}]
    b1_store.reviews = lambda _: reviews

    providers = dict(identity_provider=Identity(), policy_provider=policy)
    b1, c1 = B1Service(b1_store, **providers), C1Service(c1_store, **providers)
    reviewer = Mock()
    reviewer.verify.side_effect = lambda claim: ReviewerAuthorization(
        claim, ReviewDecision.ALLOW, f"review-{claim.revision}",
    )
    approval = B1LifecycleAdapter(b1, reviewer_verifier=reviewer)
    model = b1_store.anchor
    ref = ProfessionalRef(AssetKind.B1_MODEL, model.model, model.domain)
    assets = Mock()
    assets.get_asset.return_value = SimpleNamespace(asset_id=KEY.asset_id, snapshot=SimpleNamespace(ref=ref))
    lifecycle_repo = Memory()
    lifecycle_repo.latest = lambda asset_id: lifecycle_repo.rows.get(asset_id)
    lifecycle_repo.append = lambda event: lifecycle_repo.rows.update({event.version.asset_id: event})
    lifecycle = LifecycleService(lifecycle_repo, assets, approval, **providers)
    lifecycle.activate(EVIDENCE, KEY.asset_id, ProfessionalVersion(ref, model.version),
                       expected_revision=0, reason="TEST_FIXTURE")
    a5.create(EVIDENCE, KEY.mapping_id, candidates["A"])
    readiness = Mock()
    readiness.mapping.side_effect = lambda evidence, mapping, revision: f"mapping-{revision}"
    readiness.resource.side_effect = lambda evidence, resource: f"{resource.resource_id}-{resource.revision}"
    adapter = PublicDependencies(a5=a5, b1=b1, c1=c1, a6=lifecycle, approvals=approval, readiness=readiness)
    return SimpleNamespace(adapter=adapter, a5=a5, candidates=candidates, c1_store=c1_store, policy=policy,
                           lifecycle=lifecycle, readiness=readiness, reviews=reviews, structure=structure)


def test_actual_public_chain_derives_be05_mapping_with_c2_compiler(boundary):
    observation = boundary.adapter.observe(EVIDENCE, KEY)
    assert observation.dependencies.mapping_revision == 1
    assert observation.dependencies.review_ref == "review-1"
    assert observation.dependencies.source_id == "fixture-A"
    assert len(observation.dependencies.resources) == 4
    config = compile_config(observation, 1)
    assert "mappingId\tprecedes" in config.obda
    assert "AS BINARY" in config.obda
    assert "TEST_ONLY_REFERENCE" not in config.model_dump_json()
    assert "TEST_ONLY_REFERENCE" not in repr(observation)


@pytest.mark.parametrize(("change", "code"), [
    ("mapping_unavailable", "MAPPING_UNAVAILABLE"), ("resource_inactive", "RESOURCE_INACTIVE"),
    ("credential_missing", "CREDENTIAL_UNAVAILABLE"), ("source_revision", "DEPENDENCY_CHANGED"),
    ("structure", "DEPENDENCY_CHANGED"), ("approval_revoked", "ASSET_INACTIVE"), ("asset", "ASSET_INACTIVE"),
])
def test_public_chain_revalidates_authority(boundary, change, code):
    before = boundary.adapter.observe(EVIDENCE, KEY)
    if change == "mapping_unavailable":
        boundary.readiness.mapping.side_effect = lambda *args: None
    elif change == "resource_inactive":
        boundary.readiness.resource.side_effect = lambda *args: None
    elif change == "credential_missing":
        boundary.c1_store.sources["fixture-A"]["credential_ref"] = None
    elif change == "source_revision":
        boundary.c1_store.sources["fixture-A"]["revision"] += 1
    elif change == "structure":
        key = before.dependencies.resources[0].resource_id
        row = boundary.structure.rows[key]
        boundary.structure.rows[key] = replace(row, columns=(*row.columns, ("new_column", "string")))
    elif change == "approval_revoked":
        boundary.reviews.append({"revision": 2, "outcome": "REJECTED", "created_at": datetime.now(UTC)})
    else:
        boundary.lifecycle.deactivate(EVIDENCE, KEY.asset_id, expected_revision=1, reason="TEST_FIXTURE")
    with pytest.raises(C2Error, match=f"^{code}$"):
        boundary.adapter.observe(EVIDENCE, KEY)


def test_re_read_latest_revision_and_deny_untrusted_evidence(boundary):
    first = boundary.adapter.observe(EVIDENCE, KEY)
    boundary.a5.revise(EVIDENCE, KEY.mapping_id, boundary.candidates["A"], expected_revision=1)
    assert boundary.adapter.observe(EVIDENCE, KEY).dependencies.mapping_revision == 2
    assert first.dependencies.mapping_revision == 1
    with pytest.raises(AuthorizationDenied):
        boundary.adapter.observe(object(), KEY)


@pytest.mark.parametrize("field", ["sql", "sparql", "scope", "user_id", "application_id"])
def test_provider_schema_disallows_free_text_or_caller_security_overrides(field):
    value = {"object_item": "order", field: "SELECT *"}
    with pytest.raises(ValidationError):
        Query.model_validate(value)


@pytest.mark.parametrize("injection", ["urn:test:order/1> } SERVICE <https://other.example/> {", "SELECT *", "urn:a\n"])
def test_provider_schema_rejects_unsafe_iri(injection):
    with pytest.raises(ValidationError):
        Query(object_item="order", subject=injection)


def test_provider_serialization_matches_actual_config_and_call(runtime):
    # Use the synthetic C2 provider fixture's own authenticated evidence.
    active = runtime.activate(runtime.prepare())
    result = query(runtime, active, evidence=C2_EVIDENCE)
    receipt = QueryResult.model_validate_json(result.model_dump_json())
    assert receipt.config.ref == active.ref
    assert receipt.config.binding == active.binding
    assert receipt.call_id == "synthetic-call" and receipt.scope_ref == "scope-1"
    with pytest.raises(ValidationError):
        QueryRequest(config=active.ref, call_id=receipt.call_id, query={"object_item": "order"}, client="forged")


@pytest.mark.parametrize("field", ["unknown", "order"])
def test_undefined_projection_rejected_without_runtime_request(runtime, field):
    active = runtime.activate(runtime.prepare())
    with pytest.raises(C2Error, match="QUERY_TERM_UNSUPPORTED"):
        query(runtime, active, evidence=C2_EVIDENCE, field_item=field)
    assert not runtime.queries
