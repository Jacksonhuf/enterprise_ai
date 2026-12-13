"""Verify the controlled minimum B1 -> A1 -> A6 seed and A4 visibility."""

from dataclasses import replace
from datetime import UTC, datetime
from unittest.mock import Mock
from uuid import UUID

import pytest
from fastapi.testclient import TestClient

from backend.tests.fixtures.int02_provider import OfflineScene
from backend.tests.unit.test_b1_semantics import _MemoryStore
from backend.tests.unit.test_be06_a123_service import MemoryRepository as AssetStore
from backend.tests.unit.test_be07_a6_service import MemoryRepository as LifecycleStore
from cognitive_platform.domains.a_assets.a123_model import Responsibility, SubjectRef
from cognitive_platform import abc_provider
from cognitive_platform.composition import TrustedHttpRuntime, compose_api
from cognitive_platform.domains.a_assets import a123_service
from cognitive_platform.domains.a_assets.a123_service import AssetService
from cognitive_platform.domains.a_assets.a123_sources import ProfessionalSources
from cognitive_platform.domains.a_assets.a4_model import ContextLevel, DiscoverQuery
from cognitive_platform.domains.a_assets.a4_service import A4Service
from cognitive_platform.domains.a_assets.a6_service import (
    B1LifecycleAdapter, LifecycleService, ReviewDecision, ReviewerAuthorization,
)
from cognitive_platform.domains.b_cognition.b1_service import B1Service
from cognitive_platform.domains.g_governance.access_control import AccessControl
from scripts.seeds.a1_minimum import (
    DEFAULT_TTL, MinimumAssetSpec, MinimumAssetSeeder, SeedAuthority, SeedError, main,
)


NOW = datetime(2026, 12, 3, tzinfo=UTC)
APPROVAL = "approval-CHG-374-001"


class B1Store(_MemoryStore):
    def review(self, stored_id, outcome, actors):
        review = super().review(stored_id, outcome, actors)
        review["created_at"] = NOW
        return review

    def search_index(self, stored_id, iri):
        return tuple(row for row in self.browse(stored_id)["entities"] if iri is None or row["iri"] == iri)


class Candidates:
    def __init__(self, authority):
        self.authority = authority
        self.asset_id = None

    def asset_ids(self, evidence, view):
        return (self.asset_id,) if evidence is self.authority.evidence and self.asset_id else ()


class Harness:
    def __init__(self, *, approval=APPROVAL, authority=None):
        self.spec = MinimumAssetSpec(
            ttl_path=DEFAULT_TTL,
            approval_evidence_ref=approval,
        )
        self.authority = authority or SeedAuthority(
            self.spec, operator="seed-operator", application="seed-application",
        )
        providers = {
            "identity_provider": self.authority,
            "policy_provider": self.authority,
        }
        self.b1_store = B1Store()
        self.asset_store = AssetStore()
        self.lifecycle_store = LifecycleStore()
        self.b1 = B1Service(self.b1_store, **providers)
        self.assets = AssetService(
            self.asset_store,
            ProfessionalSources(b1=self.b1, c1=None, a5=None),
            directory=self.authority,
            **providers,
        )
        self.approval = B1LifecycleAdapter(self.b1, reviewer_verifier=self.authority)
        self.lifecycle = LifecycleService(
            self.lifecycle_store, self.assets, self.approval, **providers,
        )
        self.seeder = MinimumAssetSeeder(
            self.b1, self.assets, self.lifecycle, self.authority, self.spec,
        )

    def a4(self):
        authority = self.authority
        authority.permit("a4.discover", "a4.catalog", "a4/catalog/consumer")
        authority.permit("a4.context.summary", "a4.asset")
        authority.permit("a4.context.standard", "a4.asset")
        authority.permit("a4.owner.read", "a4.asset")
        candidates = Candidates(authority)
        service = A4Service(
            self.assets,
            self.lifecycle,
            self.b1,
            self.approval,
            access=AccessControl(authority, authority),
            discovery_scope=candidates,
        )
        return service, candidates


def test_read_only_check_reports_the_complete_plan():
    harness = Harness()
    before = (
        repr(harness.b1_store.models),
        repr(harness.b1_store.versions),
        repr(harness.asset_store.assets),
        repr(harness.lifecycle_store.records),
    )

    result = harness.seeder.check()

    assert result["status"] == "READY"
    assert result["next_actions"] == [
        "b1.register", "b1.import", "b1.review", "a1.register", "a6.activate",
    ]
    assert result["checks"] == {
        "b1_model": "MISSING",
        "b1_package": "MISSING",
        "b1_review": "MISSING",
        "a1_asset": "MISSING",
        "a6_lifecycle": "MISSING",
    }
    assert before == (
        repr(harness.b1_store.models),
        repr(harness.b1_store.versions),
        repr(harness.asset_store.assets),
        repr(harness.lifecycle_store.records),
    )


def test_apply_is_idempotent_and_a4_discovers_effective_version():
    harness = Harness()

    first = harness.seeder.apply()

    assert first["status"] == "ALREADY_READY"
    assert first["applied"] == [
        "b1.register", "b1.import", "b1.review", "a1.register", "a6.activate",
    ]
    asset_id = first["asset_id"]
    assert len(harness.lifecycle_store.records[asset_id]) == 1
    assert len(harness.b1_store.packages[1][3]) == 1

    second = harness.seeder.apply()
    assert second["status"] == "ALREADY_READY"
    assert second["applied"] == []
    assert second["asset_id"] == asset_id
    assert len(harness.lifecycle_store.records[asset_id]) == 1
    assert len(harness.b1_store.packages[1][3]) == 1

    a4, candidates = harness.a4()
    candidates.asset_id = asset_id
    discovered = a4.discover(harness.authority.evidence, DiscoverQuery(domain="abc-val"))
    assert [item["asset_id"] for item in discovered["items"]] == [asset_id]
    context = a4.get_context(
        harness.authority.evidence, asset_id, level=ContextLevel.STANDARD,
    )
    assert context["asset"]["version"] == {
        "package_version": "1.1.0",
        "activation_revision": 1,
    }
    assert context["asset"]["name"] == "ABC-VAL supply chain"
    package = harness.b1.read_package(harness.authority.evidence, harness.spec.package_key)
    assert context["professional"]["package_digest"] == package["digest"]


def test_issue_424_projection_recovery_and_commit_callbacks(monkeypatch):
    asset_id = "62c8b0ca15f840aca61cc627fd7fc2f6"
    harness = Harness()
    monkeypatch.setattr(a123_service, "uuid4", lambda: UUID(asset_id))
    assert harness.seeder.apply()["asset_id"] == asset_id
    authority = harness.authority
    for action, resource in (
        ("a4.discover", "a4.catalog"), ("a4.context.summary", "a4.asset"),
        ("a4.context.standard", "a4.asset"),
        ("a4.projection.read", "a4.asset"), ("a2.update", "a123.asset"), ("a6.deactivate", "a6.lifecycle"),
    ):
        authority.permit(action, resource, "a4/catalog/consumer")
    scope = Candidates(authority)
    scope.asset_id = asset_id
    lifecycle = harness.lifecycle_store
    monkeypatch.setattr(lifecycle, "latest_many", lambda ids: {key: lifecycle.latest(key) for key in ids}, raising=False)
    rows = {}

    def compare_and_set(key, previous, fingerprint, document):
        actual = rows[key][0] if key in rows else None
        assert previous == actual
        rows[key] = ((previous or 0) + 1, fingerprint, document)
        return True

    projection = Mock()
    projection.read.side_effect = lambda ids: {key: rows[key] for key in ids if key in rows}
    projection.compare_and_set.side_effect = compare_and_set
    for name, repository in (
        ("AssetRepository", harness.asset_store), ("LifecycleRepository", lifecycle),
        ("B1Repository", harness.b1_store), ("MySQLProjection", projection),
    ):
        monkeypatch.setattr(abc_provider, name, lambda _, repository=repository: repository)
    ports = OfflineScene().ports | {
        "identity_provider": authority, "policy_provider": authority, "discovery_scope": scope,
        "reviewer_verifier": authority, "cursor_key": b"x" * 32, "projection_evidence": lambda _: authority.evidence,
    }
    services = abc_provider.build_abc_providers(**ports)
    runtime = TrustedHttpRuntime(
        a4_evidence=lambda request: authority.evidence if request.headers.get("authorization") else object(),
        verify_bearer=lambda _: None,
    )
    with TestClient(compose_api(services, runtime)) as client:
        headers = {"Authorization": "Bearer fixture"}
        catalog = client.get("/api/a4/assets?limit=20&view=CONSUMER", headers=headers)
        context = client.get(f"/api/a4/assets/{asset_id}/context", headers=headers)
        assert catalog.status_code == context.status_code == 200
        assert [row["asset_id"] for row in catalog.json()["items"]] == [asset_id]
        assert context.json()["asset"]["asset_id"] == asset_id
        assert context.json()["asset"]["professional_ref"] == {"domain": "abc-val", "object_id": "supply-chain"}
        bundle = client.post("/api/a4/context-bundle", headers=headers, json={"references": [{"asset_id": asset_id}]})
        assert bundle.status_code == 200, bundle.text
        assert [row["asset_id"] for row in bundle.json()["primary"]] == [asset_id]
        assert rows == {}
        assert client.get("/api/a4/assets").status_code == 404
        search = client.get("/api/a4/assets", headers=headers, params={"query": "supply-chain", "include_related": "false"})
        assert search.status_code == 200, search.text
        assert [row["asset_id"] for row in search.json()["items"]] == [asset_id]
        assert rows[asset_id][0] == 1

    rows.clear()
    assert services.rebuild_projection((asset_id, asset_id)) == {asset_id: "REFRESHED"}
    services = abc_provider.build_abc_providers(**ports)
    assert services.rebuild_projection((asset_id,)) == {asset_id: "UNCHANGED"}
    assert rows[asset_id][0] == 1

    asset = harness.asset_store.get(asset_id)
    services.assets.update_metadata(authority.evidence, asset_id, replace(asset.metadata, name="Updated supply chain"),
                                    expected_revision=asset.metadata_revision)
    assert rows[asset_id][0] == 2
    assert rows[asset_id][2]["asset"]["name"] == "Updated supply chain"

    lifecycle_service = services.resolve_effective.__self__
    current = lifecycle.latest(asset_id)
    lifecycle_service.deactivate(authority.evidence, asset_id, expected_revision=current.revision, reason="test")
    assert rows[asset_id] == (3, None, None)
    lifecycle_service.activate(authority.evidence, asset_id, current.version.key,
                               expected_revision=current.revision + 1, reason="test")
    assert rows[asset_id][0] == 4
    assert rows[asset_id][2]["asset"]["lifecycle_revision"] == 3


def test_ttl_digest_mismatch_rejects_before_any_write():
    harness = Harness()
    harness.spec = replace(harness.spec, ttl_sha256="0" * 64)
    seeder = MinimumAssetSeeder(
        harness.b1, harness.assets, harness.lifecycle, harness.authority, harness.spec,
    )

    with pytest.raises(SeedError, match="^TTL_DIGEST_MISMATCH$"):
        seeder.apply()

    assert not harness.b1_store.models
    assert not harness.asset_store.assets
    assert not harness.lifecycle_store.records


def test_ttl_read_normalizes_windows_checkout_line_endings(tmp_path):
    content = DEFAULT_TTL.read_bytes().replace(b"\r\n", b"\n")
    checkout = tmp_path / DEFAULT_TTL.name
    checkout.write_bytes(content.replace(b"\n", b"\r\n"))
    spec = MinimumAssetSpec(
        ttl_path=checkout,
        approval_evidence_ref=APPROVAL,
    )

    assert spec.read_member() == (DEFAULT_TTL.name, content)


def test_untrusted_review_records_no_a6_activation():
    authority = SeedAuthority(
        MinimumAssetSpec(ttl_path=DEFAULT_TTL, approval_evidence_ref=APPROVAL),
        operator="seed-operator",
        application="seed-application",
    )
    authority.verify = lambda claim: ReviewerAuthorization(claim, ReviewDecision.UNKNOWN)
    harness = Harness(authority=authority)

    with pytest.raises(SeedError, match="^REVIEWER_AUTH_UNVERIFIED$"):
        harness.seeder.apply()

    assert not harness.lifecycle_store.records
    assert len(harness.asset_store.assets) == 1


def test_conflicting_asset_or_package_fails_closed_after_readiness():
    harness = Harness()
    result = harness.seeder.apply()
    asset_id = result["asset_id"]

    asset = harness.asset_store.assets[asset_id]
    harness.asset_store.assets[asset_id] = replace(
        asset, responsibility=Responsibility(SubjectRef("USER", "different-owner")),
    )
    with pytest.raises(SeedError, match="^A1_ASSET_CONFLICT$"):
        harness.seeder.check()

    harness.asset_store.assets[asset_id] = asset
    harness.authority.permit("a6.deactivate", "a6.lifecycle")
    harness.lifecycle.deactivate(
        harness.authority.evidence,
        asset_id,
        expected_revision=1,
        reason="conflict fixture",
    )
    with pytest.raises(SeedError, match="^A6_LIFECYCLE_CONFLICT$"):
        harness.seeder.check()

    version_key = next(iter(harness.b1_store.versions))
    harness.b1_store.versions[version_key] = {
        **harness.b1_store.versions[version_key],
        "digest": "b" * 64,
    }
    with pytest.raises(SeedError, match="^B1_PACKAGE_CONFLICT$"):
        harness.seeder.check()


def test_apply_confirmation_and_approval_evidence_are_required_before_database_access():
    env = {
        "MYSQL_DATABASE": "Ontology_Demo_Database",
        "MYSQL_USER": "seed-user",
        "MYSQL_PASSWORD": "must-not-appear-in-output",
        "MYSQL_PORT": "3306",
    }
    called = False

    def factory(authority, spec):
        nonlocal called
        called = True
        raise AssertionError("database services must not be constructed")

    assert main(
        ["--apply", "--approval-evidence-ref", APPROVAL],
        environ=env,
        service_factory=factory,
    ) == 2
    assert not called
    assert main(
        ["--apply", "--confirm-database", env["MYSQL_DATABASE"]],
        environ=env,
        service_factory=factory,
    ) == 2
    assert not called
    assert main(
        ["--apply", "--confirm-database", "another_database", "--approval-evidence-ref", APPROVAL],
        environ=env,
        service_factory=factory,
    ) == 2
    assert not called


def test_cli_error_output_does_not_include_environment_secrets(capsys):
    env = {"MYSQL_PASSWORD": "super-secret-value"}
    assert main(
        ["--check", "--approval-evidence-ref", APPROVAL],
        environ=env,
        service_factory=lambda authority, spec: pytest.fail("services must not be constructed"),
    ) == 2
    captured = capsys.readouterr()
    assert "super-secret-value" not in captured.out + captured.err
    assert "DATABASE_CONFIG_MISSING" in captured.out
