from dataclasses import replace
from datetime import timedelta
from types import SimpleNamespace
from uuid import UUID

import pytest

from backend.tests.fixtures.a1_seed import APPROVAL, NOW, REQUEST, SeedFixture, interrupt_after
from cognitive_platform.domains.a_assets.a123_model import AssetError, SubjectRef
from cognitive_platform.domains.a_assets.a123_service import AssetService
from cognitive_platform.domains.a_assets.a6_model import LifecycleStatus
from cognitive_platform.domains.a_assets.a6_service import LifecycleService
from cognitive_platform.domains.b_cognition.b1_model import Version
from cognitive_platform.domains.b_cognition.b1_service import B1Service
from cognitive_platform.shared.errors import AuthorizationDenied
from scripts.seeds import a1_minimum_trusted as seed


@pytest.fixture
def fixture():
    return SeedFixture()


def test_read_only_plan_and_idempotent_apply(fixture):
    first = fixture.seeder().check()
    assert first["status"] == "READY" and first["next_actions"] == seed.WRITE_ACTIONS
    assert first["asset_id"] is None and first["effective_status"] == "NOT_EFFECTIVE"
    assert fixture.storage.counts() == (0, 0, 0, 0, 0, 0)

    result = fixture.seeder().apply()
    assert result["status"] == "APPLIED" and result["applied"] == seed.WRITE_ACTIONS
    assert UUID(hex=result["asset_id"]).version == 4
    record = fixture.storage.assets.get(result["asset_id"])
    assert record.metadata.name == REQUEST.label
    assert record.metadata.business_domains == (seed.MODEL.domain,)
    assert record.metadata.technical_types == ("SEMANTIC_MODEL",)
    assert record.responsibility.owner == REQUEST.owner
    assert result["professional_ref"] == seed.REFERENCE.scope()
    assert (result["version"], result["digest"], result["ttl_sha256"]) == ("1.1.0", seed.PACKAGE_DIGEST, seed.TTL_SHA256)
    assert result["digest"] != result["ttl_sha256"]
    assert result["activation_revision"] == 1 and result["effective_status"] == "EFFECTIVE"
    assert result["tenant"] == "tenant_issue_fix" and result["evidence_source"] == "OFFLINE_FIXTURE"
    assert APPROVAL not in str(result)
    assert fixture.storage.counts() == (1, 1, 1, 1, 1, 1)
    repeat = fixture.seeder().apply()
    assert repeat == {**result, "status": "ALREADY_READY", "applied": ()}
    assert fixture.storage.counts() == (1, 1, 1, 1, 1, 1)


@pytest.mark.parametrize("failure", (
    "missing", "made_up_reference", "expired", "future", "revoked", "other_operator", "other_application",
    "other_tenant", "other_owner", "other_instance", "other_scope", "other_digest", "no_a6_action", "unavailable",
))
def test_invalid_approval_never_opens_storage(fixture, monkeypatch, failure):
    approval = fixture.approvals.decision
    reference = APPROVAL
    request_changes = {
        "other_operator": {"operator": "second_operator"}, "other_application": {"application": "second_app"},
        "other_tenant": {"tenant": "tenant_issue_fix_other"}, "other_owner": {"owner": SubjectRef("USER", "other")},
        "other_instance": {"target": replace(REQUEST.target, instance_id=UUID("22222222-2222-4222-8222-222222222222"))},
    }
    if failure in request_changes:
        approval = replace(approval, request=replace(REQUEST, **request_changes[failure]))
    elif failure in ("other_scope", "other_digest"):
        values = dict(vars(REQUEST), **({"scope": "a1/ref/other"} if failure == "other_scope" else {"digest": "a" * 64}))
        approval = replace(approval, request=SimpleNamespace(**values))
    elif failure == "missing":
        approval = None
    elif failure == "made_up_reference":
        reference = "valid-looking-but-not-approved"
    elif failure == "expired":
        approval = replace(approval, expires_at=NOW)
    elif failure == "future":
        approval = replace(approval, valid_from=NOW + timedelta(seconds=1))
    elif failure == "revoked":
        approval = replace(approval, revoked=True)
    elif failure == "no_a6_action":
        approval = replace(approval, actions=approval.actions - {"a6.activate"})
    elif failure == "unavailable":
        fixture.approvals.available = False
    fixture.approvals.decision = approval
    monkeypatch.setattr(fixture.storage, "writers", lambda _: pytest.fail("write connections were requested"))
    if failure != "no_a6_action":
        monkeypatch.setattr(fixture.storage, "exclusive", lambda: pytest.fail("storage was opened"))
    with pytest.raises(seed.SeedError, match="APPROVAL_DENIED|APPROVAL_SOURCE_UNAVAILABLE"):
        fixture.seeder(reference=reference).apply()
    assert fixture.storage.counts() == (0, 0, 0, 0, 0, 0)


def test_both_verified_identity_and_domain_policy_are_required(fixture):
    context = fixture.security.contexts[fixture.security.operator]
    fixture.security.contexts[fixture.security.operator] = replace(context, client=fixture.security.contexts[fixture.security.other].client)
    with pytest.raises(seed.SeedError, match="IDENTITY_UNVERIFIED"):
        fixture.seeder().apply()
    fixture.security.contexts[fixture.security.operator] = context
    fixture.security.denied_principals.add(context.client)
    with pytest.raises(AuthorizationDenied):
        fixture.seeder().apply()
    assert fixture.storage.counts() == (0, 0, 0, 0, 0, 0)


def test_independent_review_evidence_is_required_to_register_or_activate(fixture):
    fixture.approvals.observe = lambda claim: None
    with pytest.raises(AssetError, match="REVIEWER_AUTH_UNVERIFIED"):
        fixture.seeder().apply()
    assert fixture.storage.counts() == (1, 1, 1, 0, 0, 0)
    with pytest.raises(AssetError, match="REVIEWER_AUTH_UNVERIFIED"):
        fixture.seeder().apply()
    assert fixture.storage.counts() == (1, 1, 1, 0, 0, 0)


def test_ttl_digest_and_windows_bytes(fixture, tmp_path, monkeypatch):
    path = tmp_path / seed.TTL.name
    path.write_bytes(seed.TTL.read_bytes().replace(b"\n", b"\r\n"))
    monkeypatch.setattr(seed, "TTL", path)
    assert fixture.seeder().check()["status"] == "READY"
    path.write_bytes(b"wrong bytes")
    with pytest.raises(seed.SeedError, match="TTL_DIGEST_MISMATCH"):
        fixture.seeder().apply()
    assert fixture.storage.counts() == (0, 0, 0, 0, 0, 0)


@pytest.mark.parametrize(("service", "method", "remaining"), (
    (B1Service, "register", seed.WRITE_ACTIONS[1:]),
    (B1Service, "import_package", seed.WRITE_ACTIONS[2:]),
    (B1Service, "record_review", seed.WRITE_ACTIONS[3:]),
    (AssetService, "register_asset", seed.WRITE_ACTIONS[4:]),
    (LifecycleService, "activate", ()),
))
def test_resumes_each_committed_stage(fixture, monkeypatch, service, method, remaining):
    with monkeypatch.context() as patch:
        interrupt_after(patch, service, method)
        with pytest.raises(InterruptedError):
            fixture.seeder().apply()
    partial = fixture.seeder().check()
    assert partial["next_actions"] == remaining
    final = fixture.seeder().apply()
    assert final["applied"] == remaining and final["activation_revision"] == 1
    assert not partial["asset_id"] or final["asset_id"] == partial["asset_id"]
    assert fixture.storage.counts() == (1, 1, 1, 1, 1, 1)


def test_revocation_prevents_further_writes_and_resume(fixture, monkeypatch):
    register = B1Service.register

    def revoke(*args):
        register(*args)
        fixture.approvals.decision = replace(fixture.approvals.decision, revoked=True)

    monkeypatch.setattr(B1Service, "register", revoke)
    with pytest.raises(seed.SeedError, match="APPROVAL_DENIED"):
        fixture.seeder().apply()
    with pytest.raises(seed.SeedError, match="APPROVAL_DENIED"):
        fixture.seeder().apply()
    assert fixture.storage.counts() == (1, 0, 0, 0, 0, 0)


@pytest.mark.parametrize(("conflict", "code"), (
    ("owner", "A1_ASSET_CONFLICT"), ("asset_name", "A1_ASSET_CONFLICT"), ("model_name", "B1_MODEL_CONFLICT"),
    ("version", "B1_VERSION_CONFLICT"), ("digest", "B1_PACKAGE_CONFLICT"), ("inactive", "A6_LIFECYCLE_CONFLICT"),
))
def test_existing_conflicting_state_is_never_overwritten(fixture, conflict, code):
    asset_id = fixture.seeder().apply()["asset_id"]
    storage = fixture.storage
    asset = storage.assets.get(asset_id)
    if conflict == "owner":
        storage.assets.assets[asset_id] = replace(asset, responsibility=replace(asset.responsibility, owner=SubjectRef("USER", "other")))
    elif conflict == "asset_name":
        storage.assets.assets[asset_id] = replace(asset, metadata=replace(asset.metadata, name="different name"))
    elif conflict == "model_name":
        storage.b1.models[seed.MODEL]["label"] = "different name"
    elif conflict == "version":
        storage.b1.versions[Version(seed.MODEL, "2.0.0")] = {}
    elif conflict == "digest":
        storage.b1.versions[seed.VERSION]["digest"] = "a" * 64
    else:
        event = storage.lifecycle.latest(asset_id)
        storage.lifecycle.append(replace(event, revision=2, status=LifecycleStatus.INACTIVE, request_id="b" * 32))
    before = storage.counts()
    with pytest.raises(seed.SeedError, match=code):
        fixture.seeder().apply()
    assert storage.counts() == before


def test_second_apply_cannot_enter_while_another_run_holds_the_lease(fixture):
    with fixture.storage.exclusive():
        with pytest.raises(seed.SeedError, match="SEED_ALREADY_RUNNING"):
            fixture.seeder().apply()
    assert fixture.storage.counts() == (0, 0, 0, 0, 0, 0)


def test_cli_without_injected_host_is_closed(capsys):
    assert seed.main(["--check", "--approval-evidence-ref", APPROVAL]) == 2
    output = capsys.readouterr().out
    assert "APPROVAL_SOURCE_REQUIRED" in output and APPROVAL not in output
