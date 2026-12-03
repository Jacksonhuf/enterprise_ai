"""Verify the controlled minimum B1 -> A1 -> A6 seed and A4 visibility."""

from dataclasses import replace
from datetime import UTC, datetime

import pytest

from backend.tests.unit.test_b1_semantics import _MemoryStore
from backend.tests.unit.test_be06_a123_service import MemoryRepository as AssetStore
from backend.tests.unit.test_be07_a6_service import MemoryRepository as LifecycleStore
from cognitive_platform.domains.a_assets.a123_model import Responsibility, SubjectRef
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
