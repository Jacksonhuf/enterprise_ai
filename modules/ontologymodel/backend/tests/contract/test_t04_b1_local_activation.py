"""Isolated AP-01/AP-02 authority tests. No MySQL, Windows dialog or enrolled files."""

from contextlib import nullcontext
from dataclasses import replace
from datetime import timedelta
import json
from unittest.mock import Mock

import pytest

from cognitive_platform.domains.a_assets.a123_model import AssetError
from cognitive_platform.domains.a_assets.a6_service import B1LifecycleAdapter, ReviewClaim, ReviewDecision
from cognitive_platform.domains.b_cognition.b1_model import level
from cognitive_platform.domains.b_cognition.b1_service import B1Service
from cognitive_platform.shared.errors import AuthorizationDenied
from scripts.initialization.supply_chain import local_02_activation as local


@pytest.fixture
def binding(tmp_path, monkeypatch):
    for name in ("CONSENT", "PROOF", "REVOKED"):
        monkeypatch.setattr(local, name, tmp_path / name)
    monkeypatch.setattr(local, "protect", lambda data, **kwargs: data)
    monkeypatch.setattr(local, "admin", Mock(side_effect=AssertionError("Unexpected database access")))
    stamp = local.now() - timedelta(seconds=2)
    authority = local.DevelopmentAuthority("TEST", stamp + timedelta(hours=1), lambda: False)
    consent = dict(binding=local.binding(authority, "fixture"), issued=stamp.isoformat(),
                   write_until=(stamp + timedelta(minutes=30)).isoformat(),
                   valid_until=(stamp + timedelta(days=365)).isoformat(),
                   reference="fixture.approval", request_id="a" * 32)
    local.persist(local.CONSENT, consent)
    claim = ReviewClaim(local.KEY, local.DIGEST, 3, stamp + timedelta(seconds=1))
    local.persist(local.PROOF, dict(consent=consent, reviewed_at=claim.reviewed_at.isoformat(),
                                    revision=claim.revision, outcome="APPROVED"))
    return authority, claim, consent


def test_current_review_claim_and_expired_operation_window_are_distinct(binding, monkeypatch):
    authority, claim, consent = binding
    verifier = local.LocalReviewer(authority, "fixture")
    monkeypatch.setattr(local, "now", lambda: claim.reviewed_at + timedelta(hours=1))
    with pytest.raises(ValueError):
        local.validate_consent(consent, verifier.expected, writing=True)
    assert verifier.verify(claim).evidence_ref == consent["reference"]
    assert verifier.verify(replace(claim, reviewed_at=claim.reviewed_at.replace(tzinfo=None))).decision is ReviewDecision.ALLOW


@pytest.mark.parametrize("fault", ["digest", "revision", "timestamp", "model", "instance", "expired", "revoked",
                                   "user", "application", "forged-receipt", "lost-consent"])
def test_changed_evidence_refuses_formal_approval(binding, monkeypatch, fault):
    authority, claim, _ = binding
    verifier = local.LocalReviewer(authority, "other" if fault == "instance" else "fixture")
    if fault == "digest":
        claim = replace(claim, digest="0" * 64)
    elif fault == "revision":
        claim = replace(claim, revision=4)
    elif fault == "timestamp":
        claim = replace(claim, reviewed_at=claim.reviewed_at + timedelta(microseconds=1))
    elif fault == "model":
        claim = replace(claim, key=replace(local.KEY, ref=replace(local.REF, domain="fleet")))
    elif fault == "expired":
        monkeypatch.setattr(local, "now", lambda: claim.reviewed_at + timedelta(days=366))
    elif fault == "revoked":
        local.REVOKED.touch()
    elif fault in ("user", "application"):
        verifier.expected[fault] = "wrong"
    elif fault == "forged-receipt":
        local.PROOF.write_text(json.dumps({"revision": 3, "outcome": "APPROVED"}))
    elif fault == "lost-consent":
        local.CONSENT.unlink()
    assert verifier.verify(claim).decision is ReviewDecision.UNKNOWN


@pytest.mark.parametrize("missing", ["user", "app", "both"])
def test_missing_principal_grant_denies_before_repository(binding, missing):
    authority, _, _ = binding
    if missing != "both":
        authority.allow("b1.review", "b1.version", local.VERSION.scope())
        authority.policy[getattr(authority, missing)].clear()
    repo = Mock()
    service = B1Service(repo, identity_provider=authority, policy_provider=authority)
    with pytest.raises(AuthorizationDenied):
        service.record_review(authority.evidence, local.VERSION, "APPROVED")
    repo.transaction.assert_not_called()


@pytest.mark.parametrize("outcome", ["APPROVED", "REJECTED", "CHANGES_REQUESTED"])
def test_owning_adapter_requires_latest_approval_and_verifier(binding, outcome):
    authority, claim, consent = binding
    packages = Mock()
    packages.read_package.return_value = dict(
        key=local.VERSION, digest=claim.digest,
        validation=[level(stage, "PASSED" if stage < 4 else "NOT_APPLICABLE", "test") for stage in range(1, 5)],
        reviews=[dict(revision=claim.revision, created_at=claim.reviewed_at, outcome=outcome)],
    )
    approval = B1LifecycleAdapter(packages, reviewer_verifier=local.LocalReviewer(authority, "fixture"))
    if outcome == "APPROVED":
        assert approval.read_approval(authority.evidence, local.KEY) == (claim.digest, claim.revision, consent["reference"])
    else:
        with pytest.raises(AssetError, match="B1_APPROVAL_REQUIRED"):
            approval.read_approval(authority.evidence, local.KEY)
    with pytest.raises(AssetError):
        B1LifecycleAdapter(packages).read_approval(authority.evidence, local.KEY)


def test_retry_reuses_effective_event_and_receipt(binding):
    runner = Mock(spec=local.LocalActivation)
    runner.inspect.return_value = ([{"outcome": "APPROVED"}], [object()])
    runner.instance = "fixture"
    result = local.LocalActivation.run(runner, "apply")
    assert result["review_count"] == result["events"] == 1
    runner.review.assert_not_called()
    runner.activate.assert_not_called()
    runner.verify_review.assert_called_once()
    runner.verify_event.assert_called_once()


def test_unverified_review_blocks_activation(binding):
    runner = Mock(spec=local.LocalActivation)
    runner.inspect.return_value = ([{"outcome": "REJECTED"}], [])
    runner.verify_review.side_effect = AssetError("B1_APPROVAL_REQUIRED")
    with pytest.raises(AssetError):
        local.LocalActivation.run(runner, "apply")
    runner.activate.assert_not_called()
    runner.review.assert_not_called()


@pytest.mark.parametrize("outcome", ["matched", "unknown", "conflict"])
def test_uncertain_activation_reads_request_once_without_replay(binding, monkeypatch, outcome):
    authority, _, consent = binding
    monkeypatch.setattr(local, "temporary_insert", lambda *args: nullcontext())
    runner = Mock(spec=local.LocalActivation)
    runner.consent, runner.authority, runner.instance = consent, authority, "fixture"
    runner.evidence, runner.read, runner.write = authority.evidence, Mock(), Mock()
    reviews = [{"outcome": "APPROVED"}]
    after = [] if outcome == "unknown" else [Mock(request_id=consent["request_id"] if outcome == "matched" else "other")]
    runner.inspect.side_effect = [(reviews, []), (reviews, after)]
    writer = runner.lifecycle.return_value
    writer.activate.side_effect = AssetError("WRITE_CONFLICT" if outcome == "conflict" else "COMMIT_OUTCOME_UNKNOWN")
    if outcome == "matched":
        local.LocalActivation.activate(runner, reviews)
    else:
        with pytest.raises(AssetError):
            local.LocalActivation.activate(runner, reviews)
    assert runner.inspect.call_count == 2
    writer.activate.assert_called_once()


def test_unknown_review_commit_never_creates_proof_or_replays(binding, monkeypatch):
    authority, _, consent = binding
    local.PROOF.unlink()
    runner = Mock(spec=local.LocalActivation)
    runner.consent, runner.authority, runner.instance = consent, authority, "fixture"
    runner.evidence, runner.read, runner.providers = authority.evidence, Mock(), {}
    runner.inspect.side_effect = [([], []), ([{"outcome": "APPROVED"}], [])]
    monkeypatch.setattr(local, "temporary_insert", lambda *args: nullcontext())
    writer = Mock()
    writer.record_review.side_effect = TimeoutError()
    monkeypatch.setattr(local, "B1Service", Mock(return_value=writer))
    with pytest.raises(TimeoutError):
        local.LocalActivation.review(runner)
    assert runner.inspect.call_count == 2
    writer.record_review.assert_called_once()
    assert not local.PROOF.exists()


@pytest.mark.parametrize(("domain", "table", "action"), [
    ("b1", "b1_review", "b1.review"), ("a6", "a6_asset_lifecycle_event", "a6.activate"),
])
def test_grant_is_restored_even_when_the_business_operation_fails(binding, monkeypatch, domain, table, action):
    authority, _, consent = binding
    connections = Mock(config={"uuid": "fixture"})
    target = f"ON {local.METADATA}.{table} TO {local.account(domain)}@{local.HOST}"
    read_only = {f"GRANT SELECT {target}"}
    temporary = {f"GRANT SELECT, INSERT {target}"}
    monkeypatch.setattr(local, "grants", Mock(side_effect=[read_only, temporary, read_only]))
    monkeypatch.setattr(local, "check_serial", Mock())
    admin = Mock()
    monkeypatch.setattr(local, "admin", admin)
    with pytest.raises(TimeoutError):
        with local.temporary_insert(connections, domain, authority, consent):
            assert all(any(key[0] == action for key in policy) for policy in authority.policy.values())
            raise TimeoutError()
    assert all(not policy for policy in authority.policy.values())
    assert len(admin.call_args_list) == 2
    grant, revoke = (call.args[0] for call in admin.call_args_list)
    assert grant.startswith(f"GRANT INSERT ON {local.METADATA}.{table} TO ")
    assert revoke.startswith(f"REVOKE INSERT ON {local.METADATA}.{table} FROM ")


def test_competing_writer_blocks_all_grants(binding, monkeypatch):
    authority, _, consent = binding
    original = {f"GRANT SELECT ON {local.METADATA}.b1_review TO {local.account('b1')}@{local.HOST}"}
    monkeypatch.setattr(local, "grants", Mock(return_value=original))
    monkeypatch.setattr(local, "check_serial", Mock(side_effect=ValueError("competing session")))
    with pytest.raises(ValueError, match="competing session"):
        with local.temporary_insert(Mock(config={"uuid": "fixture"}), "b1", authority, consent):
            pytest.fail("Unexpected write")
    local.admin.assert_not_called()
