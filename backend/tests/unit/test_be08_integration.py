from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from cognitive_platform.be08_integration import (
    CompatibilityApproval, DependencySnapshot, ExactCompatibility, FixedQuery, IntegrationError,
    IntegrationService, MappingRevision, QueryAuthorization, QueryExecution, ResourceRevision, RuntimeConfiguration,
)
from cognitive_platform.domains.a_assets.a123_model import AssetKind, ProfessionalRef
from cognitive_platform.domains.a_assets.a5_model import Anchor, Candidate, DerivationInput, FormalRevision, Resource, Snapshot
from cognitive_platform.domains.a_assets.a6_model import AssetVersion, LifecycleStatus, ProfessionalVersion
from cognitive_platform.shared.errors import AuthorizationDenied


ASSET_ID = "a" * 32
MAPPING_ID = "test-mapping"
PACKAGE_REF = ProfessionalRef(AssetKind.B1_MODEL, "orders", "supply")
VERSION = AssetVersion(ASSET_ID, 1, ProfessionalVersion(PACKAGE_REF, "v1"), "b" * 64, 3, "review-3")
RESOURCE = ResourceRevision("test-resource", 4, "test-source", 2)
QUERY = FixedQuery("orders-count", "d" * 64, (9, 0))
RELEASE = FormalRevision(mapping_id=MAPPING_ID, revision=7, generation=1, status="PUBLISHED")
MAPPING = MappingRevision(MAPPING_ID, RELEASE.revision, ("supply", "orders", "v1", VERSION.digest),
                          "c" * 64, (RESOURCE,), RELEASE.approval_ref)
CONFIG = RuntimeConfiguration("test-config", "rev-1", "e" * 64, "validation-1", True, MAPPING,
                              QUERY.query_id, QUERY.digest)
SNAPSHOT = DependencySnapshot(VERSION, CONFIG)
EVIDENCE = object()


@pytest.fixture
def boundary():
    assets, lifecycle, mappings = Mock(), Mock(), Mock()
    assets.get_asset.return_value = SimpleNamespace(asset_id=ASSET_ID, snapshot=SimpleNamespace(ref=PACKAGE_REF))
    lifecycle.get_lifecycle.return_value = SimpleNamespace(revision=1, status=LifecycleStatus.EFFECTIVE, version=VERSION)
    lifecycle.resolve_effective.return_value = VERSION
    mapping = Snapshot(
        mapping_id=MAPPING_ID, revision=MAPPING.revision, members=(), user="TEST_FIXTURE", client=None,
        recorded_at="fixture", structure_digest=MAPPING.structure_digest, diagnostics=(),
        candidate=Candidate(name="Orders", kind="RELATIONAL", b1=Anchor(domain="supply", model="orders",
                             version="v1", digest=VERSION.digest), resources=(Resource(
                                 resource_id=RESOURCE.resource_id, source_id=RESOURCE.source_id,
                                 revision=RESOURCE.revision, source_revision=RESOURCE.source_revision),)),
    )
    mappings.get_effective_revision.return_value = RELEASE
    mappings.derivation_input.return_value = DerivationInput(mapping, (), ())
    writer, registry, availability, authorizer, queries = Mock(), Mock(), Mock(), Mock(), Mock()
    writer.append.side_effect = lambda record: record.call_id
    registry.find.side_effect = lambda evidence, dependency, version: (
        CompatibilityApproval(dependency, version, "compatibility-1") if (dependency, version) == (
            SNAPSHOT.dependency(), VERSION) else None
    )
    availability.is_available.return_value = True
    authorizer.authorize.side_effect = lambda evidence, request, dependency, **_: QueryAuthorization(
        request, dependency, "authorization-1", "TEST_FIXTURE-scope")
    queries.describe.return_value = CONFIG
    queries.execute.return_value = QueryExecution(SNAPSHOT.dependency(), CONFIG, "authorization-1", QUERY.expected)
    service = IntegrationService(assets, lifecycle, mappings, query=QUERY, writer=writer,
                                 compatibility=ExactCompatibility(registry), availability=availability,
                                 authorizer=authorizer, queries=queries)
    return SimpleNamespace(service=service, assets=assets, lifecycle=lifecycle, mappings=mappings,
                           writer=writer, registry=registry, availability=availability, authorizer=authorizer,
                           queries=queries)


def execute(boundary):
    return boundary.service.execute(EVIDENCE, ASSET_ID, MAPPING_ID)


def test_freezes_exact_dependency_and_emits_safe_evidence(boundary):
    result = execute(boundary)
    other = execute(boundary)
    record = boundary.writer.append.call_args_list[0].args[0]
    _, snapshot, grant = boundary.queries.execute.call_args.args
    assert result.evidence_id == record.call_id != other.evidence_id
    assert record.status == "SUCCEEDED" and record.failure_code is None
    assert record.started_at <= record.finished_at
    assert record.snapshot == result.snapshot == snapshot == SNAPSHOT
    assert record.compatibility_ref == "compatibility-1" and record.authorization_ref == "authorization-1"
    assert len(record.result_digest) == 64 and result.counts == QUERY.expected
    assert grant.dependency == snapshot.dependency()
    assert grant.request.scope == frozenset({f"a1/asset/{ASSET_ID}", f"a5/mapping/{MAPPING_ID}",
                                            "c1/resource/test-resource", "c2/config/test-config", "c2/query/orders-count"})
    assert "TEST_FIXTURE-scope" not in repr(record)
    assert "counts" not in repr(record)
    assert boundary.lifecycle.resolve_effective.call_count == 4


@pytest.mark.parametrize("change", ["a6", "b1", "review", "a5", "a5-release", "c1", "structure", "c2", "query"])
def test_compatibility_token_changes_with_each_authoritative_revision(change):
    asset, config = VERSION, CONFIG
    if change == "a6":
        asset = replace(asset, lifecycle_revision=2)
    elif change == "b1":
        asset = replace(asset, key=replace(asset.key, version="v2"))
        config = replace(config, mapping=replace(MAPPING, b1_anchor=("supply", "orders", "v2", "b" * 64)))
    elif change == "review":
        asset = replace(asset, review_revision=4)
    elif change == "a5":
        config = replace(config, mapping=replace(MAPPING, revision=8))
    elif change == "a5-release":
        config = replace(config, mapping=replace(MAPPING, approval_ref="new-release"))
    elif change == "c1":
        config = replace(config, mapping=replace(MAPPING, resources=(replace(RESOURCE, source_revision=3),)))
    elif change == "structure":
        config = replace(config, mapping=replace(MAPPING, structure_digest="1" * 64))
    elif change == "c2":
        config = replace(config, digest="2" * 64)
    else:
        config = replace(config, query_digest="3" * 64)
    assert DependencySnapshot(asset, config).dependency() != SNAPSHOT.dependency()
    assert SNAPSHOT.dependency().valid()


@pytest.mark.parametrize("state", ["missing", "inactive", "wrong-mapping", "wrong-query", "unvalidated"])
def test_unusable_configuration_never_runs_last_good(boundary, state):
    boundary.queries.describe.return_value = {
        "missing": None, "inactive": replace(CONFIG, active=False),
        "wrong-mapping": replace(CONFIG, mapping=replace(MAPPING, revision=6)),
        "wrong-query": replace(CONFIG, query_digest="9" * 64), "unvalidated": replace(CONFIG, validation_ref=""),
    }[state]
    with pytest.raises(IntegrationError, match="^CONFIGURATION_UNAVAILABLE$"):
        execute(boundary)
    boundary.queries.execute.assert_not_called()
    boundary.registry.find.assert_not_called()


@pytest.mark.parametrize("state", ["absent", "raw-allow", "wrong-version", "wrong-dependency", "missing-reference"])
def test_only_exact_compatibility_proof_permits_consumption(boundary, state):
    dependency = SNAPSHOT.dependency()
    boundary.registry.find.side_effect = None
    boundary.registry.find.return_value = {
        "absent": None, "raw-allow": True,
        "wrong-version": CompatibilityApproval(dependency, replace(VERSION, lifecycle_revision=2), "proof"),
        "wrong-dependency": CompatibilityApproval(replace(dependency, revision="1" * 64), VERSION, "proof"),
        "missing-reference": CompatibilityApproval(dependency, VERSION, ""),
    }[state]
    with pytest.raises(IntegrationError, match="^VERSION_INCOMPATIBLE$"):
        execute(boundary)
    boundary.queries.execute.assert_not_called()


def test_preflight_configuration_drift_is_detected_before_query(boundary):
    boundary.queries.describe.side_effect = [CONFIG, replace(CONFIG, revision="rev-2")]
    with pytest.raises(IntegrationError, match="^DEPENDENCY_CHANGED$"):
        execute(boundary)
    boundary.queries.execute.assert_not_called()


@pytest.mark.parametrize("mismatch", ["scope", "dependency", "missing-data-scope"])
def test_query_authorization_must_bind_exact_request_and_dependency(boundary, mismatch):
    def authorize(evidence, request, dependency, **_):
        if mismatch == "scope":
            request = replace(request, scope=frozenset({f"a1/asset/{ASSET_ID}"}))
        if mismatch == "dependency":
            dependency = replace(dependency, revision="1" * 64)
        return QueryAuthorization(request, dependency, "authorization-1", "" if mismatch == "missing-data-scope" else "scope")

    boundary.authorizer.authorize.side_effect = authorize
    with pytest.raises(IntegrationError, match="^AUTHORIZATION_DENIED$"):
        execute(boundary)
    boundary.queries.execute.assert_not_called()


@pytest.mark.parametrize(("change", "code"), [
    ("a6", "ASSET_UNAVAILABLE"), ("a5", "CONFIGURATION_UNAVAILABLE"), ("c1", "RESOURCE_UNAVAILABLE"),
    ("c2", "DEPENDENCY_CHANGED"), ("policy", "AUTHORIZATION_DENIED"), ("scope", "DEPENDENCY_CHANGED"),
    ("compatibility", "VERSION_INCOMPATIBLE"), ("compatibility-ref", "DEPENDENCY_CHANGED"),
])
def test_post_execution_changes_withhold_the_result(boundary, change, code):
    def changes_during_query(*args, **kwargs):
        if change == "a6":
            boundary.lifecycle.get_lifecycle.return_value = SimpleNamespace(status=LifecycleStatus.INACTIVE)
        elif change == "a5":
            new = boundary.mappings.derivation_input.return_value.snapshot.model_copy(update={"revision": 8})
            boundary.mappings.get_effective_revision.return_value = RELEASE.model_copy(
                update={"revision": 8, "generation": 2},
            )
            boundary.mappings.derivation_input.return_value = DerivationInput(new, (), ())
        elif change == "c1":
            boundary.availability.is_available.return_value = False
        elif change == "c2":
            boundary.queries.describe.return_value = replace(CONFIG, revision="rev-2")
        elif change == "policy":
            boundary.authorizer.authorize.side_effect = AuthorizationDenied()
        elif change == "scope":
            boundary.authorizer.authorize.side_effect = lambda _, request, dependency, **kwargs: QueryAuthorization(
                request, dependency, "authorization-1", "changed-scope")
        else:
            boundary.registry.find.side_effect = None
            boundary.registry.find.return_value = (None if change == "compatibility" else
                CompatibilityApproval(SNAPSHOT.dependency(), VERSION, "new-proof"))
        return boundary.queries.execute.return_value

    boundary.queries.execute.side_effect = changes_during_query
    with pytest.raises(IntegrationError, match=f"^{code}$") as failure:
        execute(boundary)
    boundary.queries.execute.assert_called_once()
    record = boundary.writer.append.call_args.args[0]
    assert (record.call_id, record.status, record.failure_code, record.result_digest) == (
        failure.value.call_id, "DENIED", code, None)


@pytest.mark.parametrize("alteration", ["counts", "boxed-count", "configuration", "proof", "dependency"])
def test_execution_must_prove_frozen_configuration_and_expected_result(boundary, alteration):
    bad_field = {
        "counts": {"counts": (8, 0)}, "boxed-count": {"counts": (9, False)},
        "configuration": {"configuration": replace(CONFIG, revision="old")}, "proof": {"authorization_ref": "old"},
        "dependency": {"dependency": replace(SNAPSHOT.dependency(), revision="1" * 64)},
    }[alteration]
    boundary.queries.execute.return_value = replace(boundary.queries.execute.return_value, **bad_field)
    with pytest.raises(IntegrationError, match="^EXECUTION_MISMATCH$"):
        execute(boundary)
    record = boundary.writer.append.call_args.args[0]
    assert record.status == "FAILED" and record.result_digest is None


def test_query_fault_is_redacted_and_never_retried(boundary):
    boundary.queries.execute.side_effect = RuntimeError("synthetic secret SQL and credentials")
    with pytest.raises(IntegrationError, match="^QUERY_UNAVAILABLE$") as failure:
        execute(boundary)
    assert failure.value.__context__ is None
    record = boundary.writer.append.call_args.args[0]
    assert record.result_digest is None and "secret" not in repr(record)
    boundary.queries.execute.assert_called_once()


@pytest.mark.parametrize("ack", [None, True, "wrong-id", RuntimeError("synthetic secret")])
def test_evidence_write_failure_withholds_success(boundary, ack):
    boundary.writer.append.side_effect = ack if isinstance(ack, RuntimeError) else None
    boundary.writer.append.return_value = ack
    with pytest.raises(IntegrationError, match="^EVIDENCE_UNAVAILABLE$") as failure:
        execute(boundary)
    assert failure.value.__context__ is None
    assert boundary.writer.append.call_args.args[0].call_id == failure.value.call_id
    boundary.writer.append.assert_called_once()


def test_missing_authoritative_providers_fail_closed(boundary):
    service = IntegrationService(boundary.assets, boundary.lifecycle, boundary.mappings,
                                 query=QUERY, writer=boundary.writer)
    with pytest.raises(IntegrationError, match="^RESOURCE_UNAVAILABLE$"):
        service.execute(EVIDENCE, ASSET_ID, MAPPING_ID)
    assert boundary.writer.append.call_args.args[0].snapshot is None
