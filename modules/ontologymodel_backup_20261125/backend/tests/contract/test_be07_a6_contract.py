"""Check BE-07 against the A1 and B1 public services and mocked MySQL calls."""

from contextlib import nullcontext
from dataclasses import asdict, replace
from datetime import UTC, datetime
from json import dumps
from pathlib import Path
from unittest.mock import Mock

from mysql.connector import Error, IntegrityError, errorcode
import pytest

from cognitive_platform.domains.a_assets.a123_model import (
    Actor, Asset, AssetError, AssetKind, Metadata, ProfessionalRef, ProfessionalSnapshot, Responsibility, SubjectRef,
)
from cognitive_platform.domains.a_assets.a123_service import AssetService
from cognitive_platform.domains.a_assets.a6_model import (
    AssetVersion, CompatibilityProof, ConsumerDependency, LifecycleEvent, LifecycleStatus, ProfessionalVersion,
)
from cognitive_platform.domains.a_assets.a6_mysql import MySQLRepository
from cognitive_platform.domains.a_assets.a6_service import (
    B1LifecycleAdapter, LifecycleService, ReviewClaim, ReviewDecision, ReviewerAuthorization,
)
from cognitive_platform.domains.b_cognition.b1_model import Model, Version, level
from cognitive_platform.domains.b_cognition.b1_service import B1Service
from cognitive_platform.domains.g_governance.access_control import Grant
from cognitive_platform.shared.errors import AuthorizationDenied
from cognitive_platform.shared.security_context import CallMode, Principal, PrincipalKind, SecurityContext


EVIDENCE = object()
USER = Principal(PrincipalKind.USER, "contract-user")
AGENT = Principal(PrincipalKind.AGENT, "contract-agent")
ASSET = "c" * 32
ASSET_SCOPE = f"a1/asset/{ASSET}"
KEY = Version(Model("supply", "orders"), "v1")
REF = ProfessionalRef(AssetKind.B1_MODEL, KEY.model.model, KEY.model.domain)
PROFESSIONAL_KEY = ProfessionalVersion(REF, KEY.version)
DIGEST = "8" * 64
REVIEWED_AT = datetime(2026, 11, 20, 8)
CLAIM = ReviewClaim(PROFESSIONAL_KEY, DIGEST, 4, REVIEWED_AT)
PROOF_REF = "review-proof-4"
DEPENDENCY = ConsumerDependency("c2.config", "orders-runtime", "rev-7")


def repository(store):
    repo = Mock()
    repo.transaction.side_effect = lambda **kwargs: nullcontext(store)
    return repo


@pytest.fixture
def public_boundary():
    scopes = {
        ("a6.activate", "a6.lifecycle"): frozenset({ASSET_SCOPE, KEY.scope()}),
        ("a6.resolve", "a6.lifecycle"): frozenset({ASSET_SCOPE, KEY.scope()}),
        ("a123.read", "a123.asset"): frozenset({ASSET_SCOPE}),
        ("b1.read", "b1.version"): frozenset({KEY.scope()}),
    }
    blocked = set()
    identity, policy = Mock(), Mock()
    identity.authenticate.side_effect = lambda evidence: (
        SecurityContext(CallMode.DELEGATED, USER, AGENT, "be07-contract") if evidence is EVIDENCE else None
    )

    def grant(principal, request):
        target = (request.action, request.resource)
        if (principal, target) not in blocked and target in scopes:
            return Grant(principal, request.action, request.resource, scopes[target])

    policy.grant.side_effect = grant
    providers = {"identity_provider": identity, "policy_provider": policy}
    asset_store, b1_store, a6_store = Mock(), Mock(), Mock()
    recorded = datetime.now(UTC)
    asset_store.get.return_value = Asset(
        ASSET, ProfessionalSnapshot(REF, "Orders", "SEMANTIC_MODEL"),
        recorded, recorded, Actor(DIGEST), Metadata("Orders"), Responsibility(SubjectRef("USER", USER.subject)),
    )
    b1_store.version.side_effect = lambda key: {
        "id": 1, "digest": DIGEST, "validation": (
            level(1, "PASSED", "packager"), level(2, "PASSED", "rdf"), level(3, "PASSED", "profile"),
            level(4, "NOT_APPLICABLE", "shacl"),
        ),
    } if key == KEY else None
    b1_store.members.return_value = [("fixture.ttl", b"professional body", DIGEST)]
    b1_store.reviews.return_value = [
        {"revision": 4, "outcome": "APPROVED", "provenance": "G1", "created_at": REVIEWED_AT},
    ]
    a6_store.latest.return_value = None
    assets = AssetService(repository(asset_store), Mock(), **providers)
    b1 = B1Service(repository(b1_store), **providers)
    compatibility, reviewer = Mock(), Mock()
    compatibility.check.side_effect = lambda evidence, dependency, version: CompatibilityProof(
        dependency, version, dependency == DEPENDENCY
    )
    reviewer.verify.return_value = ReviewerAuthorization(CLAIM, ReviewDecision.ALLOW, PROOF_REF)
    adapter = B1LifecycleAdapter(b1, reviewer_verifier=reviewer)
    app = LifecycleService(repository(a6_store), assets, adapter, compatibility=compatibility, **providers)
    return app, a6_store, asset_store, b1_store, blocked, reviewer, b1


def test_public_services_supply_the_exact_asset_package_and_review(public_boundary):
    service, a6_store, assets, b1, _, reviewer, _ = public_boundary
    event = service.activate(EVIDENCE, ASSET, PROFESSIONAL_KEY, expected_revision=0, reason="审核通过")
    assets.get.assert_called_once_with(ASSET)
    b1.version.assert_called_once_with(KEY)
    b1.reviews.assert_called_once_with(1)
    reviewer.verify.assert_called_once_with(CLAIM)
    a6_store.append.assert_called_once_with(event)
    assert event.status is LifecycleStatus.EFFECTIVE and event.version.review_revision == 4
    assert "professional body" not in repr(event)
    a6_store.latest.return_value = event
    resolved = service.resolve_effective(EVIDENCE, ASSET, dependency=DEPENDENCY)
    assert resolved == AssetVersion(ASSET, 1, PROFESSIONAL_KEY, DIGEST, 4, PROOF_REF)


@pytest.mark.parametrize("target", (("a123.read", "a123.asset"), ("b1.read", "b1.version")))
def test_a6_grant_does_not_replace_a1_or_b1_grant(public_boundary, target):
    service, a6_store, _, _, blocked, _, _ = public_boundary
    blocked.add((AGENT, target))
    with pytest.raises(AuthorizationDenied):
        service.activate(EVIDENCE, ASSET, PROFESSIONAL_KEY, expected_revision=0, reason="未授权")
    a6_store.append.assert_not_called()


def test_existing_b1_review_projection_requires_separate_historical_verification(public_boundary):
    _, _, _, _, _, _, b1 = public_boundary
    with pytest.raises(AssetError, match="^REVIEWER_AUTH_UNVERIFIED$"):
        B1LifecycleAdapter(b1).read_approval(EVIDENCE, PROFESSIONAL_KEY)


def test_owner_still_requires_a6_grant(public_boundary):
    service, a6_store, assets, b1, blocked, _, _ = public_boundary
    assert assets.get.return_value.responsibility.owner == SubjectRef("USER", USER.subject)
    blocked.add((USER, ("a6.activate", "a6.lifecycle")))
    with pytest.raises(AuthorizationDenied):
        service.activate(EVIDENCE, ASSET, PROFESSIONAL_KEY, expected_revision=0, reason="责任人请求")
    assets.get.assert_not_called()
    b1.version.assert_not_called()
    a6_store.append.assert_not_called()


def test_policy_change_blocks_new_version_resolution(public_boundary):
    service, a6_store, _, b1, blocked, _, _ = public_boundary
    a6_store.latest.return_value = service.activate(EVIDENCE, ASSET, PROFESSIONAL_KEY, expected_revision=0, reason="生效")
    blocked.add((AGENT, ("a6.resolve", "a6.lifecycle")))
    b1.version.reset_mock()
    with pytest.raises(AuthorizationDenied):
        service.resolve_effective(EVIDENCE, ASSET, dependency=DEPENDENCY)
    b1.version.assert_not_called()


def test_exact_package_scope_and_asset_identity_are_required(public_boundary):
    service, a6_store, assets, b1, _, reviewer, _ = public_boundary
    key = replace(PROFESSIONAL_KEY, version="missing")
    with pytest.raises(AuthorizationDenied):
        service.activate(EVIDENCE, ASSET, key, expected_revision=0, reason="缺少版本范围")
    assets.get.assert_not_called()
    assets.get.return_value = replace(assets.get.return_value, asset_id="d" * 32)
    with pytest.raises(AuthorizationDenied):
        service.activate(EVIDENCE, ASSET, PROFESSIONAL_KEY, expected_revision=0, reason="资产不匹配")
    b1.version.assert_not_called()
    reviewer.verify.assert_not_called()
    a6_store.append.assert_not_called()


@pytest.fixture
def db():
    connection, cursor = Mock(), Mock()
    connection.cursor.return_value = cursor
    version = AssetVersion(ASSET, 3, PROFESSIONAL_KEY, DIGEST, 4, PROOF_REF)
    event = LifecycleEvent(3, version, LifecycleStatus.EFFECTIVE, LifecycleStatus.INACTIVE,
                           Actor(DIGEST), datetime.now(UTC), "生效", "2" * 32)
    return MySQLRepository(lambda: connection), connection, cursor, event


def test_append_parameterizes_one_immutable_event_and_commits(db):
    repo, conn, cursor, event = db
    with repo.transaction() as store:
        store.append(event)
    sql, args = cursor.execute.call_args.args
    assert sql.lstrip().startswith("INSERT INTO a6_asset_lifecycle_event") and event.reason not in sql
    assert args[:12] == (ASSET, 3, "EFFECTIVE", "INACTIVE", 3, "B1_MODEL", KEY.model.domain,
                         KEY.model.model, KEY.version, DIGEST, 4, PROOF_REF)
    assert args[-2:] == ("生效", event.request_id)
    conn.commit.assert_called_once()
    conn.rollback.assert_not_called()
    conn.close.assert_called_once()
    cursor.close.assert_called_once()


def test_latest_and_history_query_only_requested_asset(db):
    repo, conn, cursor, event = db
    stopped = replace(event, revision=4, status=LifecycleStatus.INACTIVE, previous_status=LifecycleStatus.EFFECTIVE)
    row = {
        "asset_id": ASSET, "revision": 4, "asset_status": "INACTIVE", "previous_status": "EFFECTIVE",
        "activated_revision": 3, "professional_kind": "B1_MODEL", "professional_domain": KEY.model.domain,
        "professional_object": KEY.model.model, "professional_version": KEY.version, "version_digest": DIGEST,
        "review_revision": 4, "review_ref": PROOF_REF, "actor": dumps(asdict(event.actor)),
        "changed_at": event.changed_at.replace(tzinfo=None), "reason": event.reason, "request_id": event.request_id,
    }
    cursor.fetchone.return_value = row
    cursor.fetchall.return_value = [dict(row, revision=3, asset_status="EFFECTIVE", previous_status="INACTIVE"), row]
    with repo.transaction(readonly=True) as store:
        assert store.latest(ASSET) == stopped
        assert store.history(ASSET, 2, 5) == (event, stopped)
    latest, history = (call.args for call in cursor.execute.call_args_list)
    assert "WHERE asset_id = %s" in latest[0] and "ORDER BY revision DESC LIMIT 1" in latest[0]
    assert latest[1] == (ASSET,)
    assert "AND revision > %s ORDER BY revision LIMIT %s" in history[0] and history[1] == (ASSET, 2, 5)
    conn.start_transaction.assert_called_once_with(isolation_level="READ COMMITTED", readonly=True)


@pytest.mark.parametrize(("error", "code"), (
    (IntegrityError(errno=errorcode.ER_DUP_ENTRY, msg="private duplicate detail"), "WRITE_CONFLICT"),
    (Error("private driver detail"), "STORAGE_ERROR"),
))
def test_driver_failure_rolls_back_and_is_redacted(db, error, code):
    repo, conn, cursor, event = db
    cursor.execute.side_effect = error
    with pytest.raises(AssetError, match=f"^{code}$") as failure, repo.transaction() as store:
        store.append(event)
    assert failure.value.__context__ is None
    conn.rollback.assert_called_once()
    conn.commit.assert_not_called()
    conn.close.assert_called_once()


def test_manual_ddl_has_one_a_domain_table_and_revision_key():
    root = Path(__file__).resolve().parents[3]
    sql = (root / "scripts/migrations/a6/001_create_a6_lifecycle.sql").read_text(encoding="utf-8")
    assert sql.count("CREATE TABLE ") == 1 and "CREATE TABLE a6_asset_lifecycle_event" in sql
    assert "PRIMARY KEY (asset_id, revision)" in sql
    assert "REFERENCES a1_asset (asset_id)" in sql
    assert "activated_revision < revision" in sql and "review_ref" in sql and "request_id" in sql
    assert not any(keyword in sql for keyword in ("CREATE DATABASE", "ALTER TABLE", "DROP", "CASCADE"))


def test_commit_failure_attempts_rollback_and_reports_unknown_outcome(db):
    repo, conn, cursor, event = db
    pending = []
    cursor.execute.side_effect = lambda _sql, args: pending.append(args)
    conn.commit.side_effect = Error("private commit detail")
    conn.rollback.side_effect = pending.clear
    with pytest.raises(AssetError, match="^COMMIT_OUTCOME_UNKNOWN$") as failure, repo.transaction() as store:
        store.append(event)
        assert len(pending) == 1
    assert failure.value.__context__ is None
    assert not pending
    conn.commit.assert_called_once()
    conn.rollback.assert_called_once()
    conn.close.assert_called_once()
