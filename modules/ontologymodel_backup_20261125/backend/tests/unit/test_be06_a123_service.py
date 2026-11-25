"""Exercise BE-06 use cases with synthetic sources, identities, and transactions."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import replace
from hashlib import sha256
from threading import Barrier, RLock
from unittest.mock import Mock

import pytest

from cognitive_platform.domains.a_assets.a123_model import (
    AssetError, AssetKind, DuplicateBinding, Metadata, ProfessionalRef, ProfessionalSnapshot, Responsibility, SubjectRef,
)
from cognitive_platform.domains.a_assets.a123_service import AssetService
from cognitive_platform.domains.g_governance.access_control import Grant
from cognitive_platform.shared.errors import AuthorizationDenied
from cognitive_platform.shared.security_context import CallMode, Principal, PrincipalKind, SecurityContext


MODEL = ProfessionalRef(AssetKind.B1_MODEL, "orders", "supply-chain")
RESOURCE = ProfessionalRef(AssetKind.C1_RESOURCE, "orders-table")
MAPPING = ProfessionalRef(AssetKind.A5_MAPPING, "order-mapping")
OWNER = SubjectRef("GROUP", "supply-team")
MAINTAINER = SubjectRef("USER", "maintainer")
NEW_OWNER = SubjectRef("USER", "new-owner")
USER = Principal(PrincipalKind.USER, "operator")
CLIENT = Principal(PrincipalKind.AGENT, "asset-agent")
EVIDENCE = object()
DIRECT = SecurityContext(CallMode.DIRECT, USER, source="be06-test")
DELEGATED = SecurityContext(CallMode.DELEGATED, USER, CLIENT, "be06-test")
SNAPSHOTS = {
    MODEL: ProfessionalSnapshot(MODEL, "订单模型", "SEMANTIC_MODEL"),
    RESOURCE: ProfessionalSnapshot(RESOURCE, "订单表", "RELATIONAL", 1),
    MAPPING: ProfessionalSnapshot(MAPPING, "订单映射", "RELATIONAL_MAPPING", 1),
}


class MemoryRepository:
    """Simulate transactions with staged immutable records and a unique professional key."""

    def __init__(self):
        self.assets = {}
        self.changes = {}
        self.lock = RLock()
        self.fail_history = False
        self.lookup_barrier = None
        self.calls = 0

    @contextmanager
    def transaction(self, *, readonly=False):
        with self.lock:
            self.calls += 1
            saved = self.assets.copy(), self.changes.copy()
            try:
                yield self
            except Exception:
                self.assets, self.changes = saved
                raise
        if readonly and self.lookup_barrier is not None and not self.assets:
            self.lookup_barrier.wait(timeout=5)

    def find(self, ref):
        return next((key for key, asset in self.assets.items() if asset.snapshot.ref == ref), None)

    def get(self, asset_id):
        return self.assets.get(asset_id)

    def list_assets(self, asset_ids):
        return tuple(self.assets[key] for key in sorted(asset_ids) if key in self.assets)

    def insert(self, asset, initial):
        if self.find(asset.snapshot.ref) is not None:
            raise DuplicateBinding()
        self.assets[asset.asset_id] = asset
        self.append_history(asset.asset_id, initial)

    def update_metadata(self, asset_id, metadata, expected):
        asset = self.assets[asset_id]
        if asset.metadata_revision != expected:
            return False
        self.assets[asset_id] = replace(asset, metadata=metadata, metadata_revision=expected + 1)
        return True

    def update_responsibility(self, asset_id, responsibility, expected):
        asset = self.assets[asset_id]
        if asset.responsibility_revision != expected:
            return False
        self.assets[asset_id] = replace(asset, responsibility=responsibility, responsibility_revision=expected + 1)
        return True

    def update_snapshot(self, asset_id, snapshot, verified_at, expected):
        asset = self.assets[asset_id]
        if asset.snapshot_revision != expected:
            return False
        self.assets[asset_id] = replace(asset, snapshot=snapshot, verified_at=verified_at, snapshot_revision=expected + 1)
        return True

    def append_history(self, asset_id, change):
        if self.fail_history:
            raise AssetError("STORAGE_ERROR")
        self.changes[asset_id] = (*self.changes.get(asset_id, ()), change)

    def history(self, asset_id, after, limit):
        return tuple(change for change in self.changes.get(asset_id, ()) if change.revision > after)[:limit]


class Policy:
    def __init__(self):
        self.denied = set()

    def grant(self, principal, request):
        scope = request.scope - {item for item in request.scope if (principal, request.action, item) in self.denied}
        return Grant(principal, request.action, request.resource, scope) if scope else None


@pytest.fixture
def setup():
    repository = MemoryRepository()
    sources = Mock()
    sources.read.side_effect = lambda evidence, ref: SNAPSHOTS[ref]
    identity = Mock()
    identity.authenticate.side_effect = lambda evidence: DELEGATED if evidence is EVIDENCE else None
    policy = Policy()
    directory = Mock()
    directory.eligible.side_effect = lambda evidence, subject: subject in (OWNER, MAINTAINER, NEW_OWNER)
    service = AssetService(repository, sources, identity_provider=identity, policy_provider=policy,
                           directory=directory, business_domains=("procurement",), tags=("reference",))
    return service, repository, sources, policy, directory


def register(service, ref=MODEL, owner=OWNER):
    return service.register_asset(EVIDENCE, ref, responsibility=Responsibility(owner))


@pytest.mark.parametrize("ref", (MODEL, RESOURCE, MAPPING))
def test_registration_and_owner_preview(setup, ref):
    service, repo, sources, _, directory = setup
    preview = service.prepare_registration(EVIDENCE, ref)
    assert preview.missing_fields == ("owner",) and preview.existing_asset_id is None
    assert preview.proposed_metadata.name == SNAPSHOTS[ref].title
    assert preview.proposed_metadata.technical_types == (SNAPSHOTS[ref].technical_type,)
    if ref == MODEL:
        assert preview.proposed_metadata.business_domains == (MODEL.domain,)
        assert preview.proposed_metadata.cognition_categories == ("B1",)
    with pytest.raises(AssetError, match="^OWNER_REQUIRED$"):
        service.register_asset(EVIDENCE, ref)
    assert not repo.assets
    directory.eligible.assert_not_called()

    asset_id = register(service, ref)
    asset = service.get_asset(EVIDENCE, asset_id)
    assert asset.asset_id == asset_id and len(asset_id) == 32
    assert asset.snapshot == SNAPSHOTS[ref] and asset.metadata == preview.proposed_metadata
    assert asset.responsibility == Responsibility(OWNER)
    assert service.find_by_professional_ref(EVIDENCE, ref) == asset_id
    assert service.prepare_registration(EVIDENCE, ref).missing_fields == ()
    sources.read.assert_called_with(EVIDENCE, ref)
    directory.eligible.assert_called_once_with(EVIDENCE, OWNER)


def test_unverified_owner_and_unauthorized_assignment_fail_closed(setup):
    service, repo, _, policy, directory = setup
    with pytest.raises(AuthorizationDenied):
        register(service, owner=SubjectRef("USER", "unknown"))
    with pytest.raises(AssetError, match="^INVALID_SUBJECT$"):
        register(service, owner=SubjectRef("SERVICE", "sql-account"))
    policy.denied.add((CLIENT, "a3.assign", OWNER.scope()))
    directory.eligible.reset_mock()
    with pytest.raises(AuthorizationDenied):
        register(service)
    directory.eligible.assert_not_called()
    assert not repo.assets


def test_default_deny_and_forged_context_leave_storage_untouched(setup):
    service, repo, sources, _, _ = setup
    for app, evidence in ((AssetService(repo, sources), EVIDENCE), (service, DIRECT), (service, DELEGATED)):
        with pytest.raises(AuthorizationDenied):
            app.prepare_registration(evidence, MODEL)
    assert repo.calls == 0
    sources.read.assert_not_called()


def test_reference_read_gate_has_same_denial_before_or_after_registration(setup):
    service, repo, sources, policy, _ = setup
    for exists in (False, True):
        if exists:
            policy.denied.clear()
            register(service)
        policy.denied.add((CLIENT, "a1.read", MODEL.scope()))
        calls = repo.calls
        sources.read.reset_mock()
        for endpoint in (service.prepare_registration, service.find_by_professional_ref, service.register_asset):
            with pytest.raises(AuthorizationDenied, match="^Authorization denied$"):
                endpoint(EVIDENCE, MODEL)
        assert repo.calls == calls
        sources.read.assert_not_called()


def test_duplicate_does_not_reset_enrichment_or_responsibility(setup):
    service, _, _, _, directory = setup
    asset_id = register(service)
    service.update_metadata(EVIDENCE, asset_id, Metadata("通用名称"), expected_revision=1)
    service.update_responsibility(EVIDENCE, asset_id, Responsibility(NEW_OWNER), expected_revision=1, reason="调整归属")
    before = service.get_asset(EVIDENCE, asset_id)
    directory.eligible.reset_mock()
    assert register(service, owner=MAINTAINER) == asset_id
    assert service.register_asset(EVIDENCE, MODEL) == asset_id
    assert service.get_asset(EVIDENCE, asset_id) == before
    directory.eligible.assert_not_called()


def test_simultaneous_registrations_share_the_winning_id(setup):
    service, repo, _, _, _ = setup
    repo.lookup_barrier = Barrier(2)
    with ThreadPoolExecutor(max_workers=2) as pool:
        one, two = tuple(pool.map(lambda owner: register(service, owner=owner), (OWNER, NEW_OWNER)))
    assert one == two
    assert tuple(repo.assets) == (one,)
    assert len(repo.changes[one]) == 1
    assert repo.changes[one][0].current == repo.assets[one].responsibility


def test_metadata_is_multidimensional_and_filtered_by_authorized_ids(setup):
    service, repo, _, policy, _ = setup
    first = register(service)
    second = register(service, RESOURCE)
    metadata = Metadata("订单资产", "通用说明", ("procurement", MODEL.domain), ("B1", "B2", "B2"),
                        ("SEMANTIC_MODEL", "RELATIONAL"), ("reference",))
    assert service.update_metadata(EVIDENCE, first, metadata, expected_revision=1) == 2
    assert service.get_asset(EVIDENCE, first).metadata.cognition_categories == ("B1", "B2")
    for options in ({"kind": MODEL.kind}, {"business_domain": "procurement"}, {"cognition_category": "B2"},
                    {"technical_type": "SEMANTIC_MODEL"}, {"tag": "reference"}):
        assert tuple(asset.asset_id for asset in service.list_assets(EVIDENCE, (first, second), **options)) == (first,)
    with pytest.raises(AssetError, match="^INVALID_CLASSIFICATION$"):
        service.update_metadata(EVIDENCE, first, replace(metadata, tags=("arbitrary",)), expected_revision=2)
    with pytest.raises(AssetError, match="^WRITE_CONFLICT$"):
        service.update_metadata(EVIDENCE, first, Metadata("陈旧修改"), expected_revision=1)
    calls = repo.calls
    policy.denied.add((CLIENT, "a123.read", f"a1/asset/{second}"))
    with pytest.raises(AuthorizationDenied):
        service.get_asset(EVIDENCE, second)
    with pytest.raises(AuthorizationDenied):
        service.list_assets(EVIDENCE, (first, second), kind=MODEL.kind)
    assert repo.calls == calls


def test_owner_history_and_cas_require_independent_entitlements(setup):
    service, _, _, policy, _ = setup
    asset_id = register(service)
    changed = Responsibility(NEW_OWNER, MAINTAINER)
    assert service.update_responsibility(EVIDENCE, asset_id, changed, expected_revision=1, reason="轮值") == 2
    assert service.update_responsibility(EVIDENCE, asset_id, Responsibility(NEW_OWNER), expected_revision=2,
                                         reason="移除维护责任") == 3
    for stale in (1, 4):
        with pytest.raises(AssetError, match="^WRITE_CONFLICT$"):
            service.update_responsibility(EVIDENCE, asset_id, changed, expected_revision=stale, reason="无效修订")
    events = service.responsibility_history(EVIDENCE, asset_id)
    assert [event.revision for event in events] == [1, 2, 3]
    assert events[0].previous is None and events[0].current == Responsibility(OWNER)
    assert events[1].previous == events[0].current and events[1].current == changed
    assert events[1].reason == "轮值" and events[1].changed_at.tzinfo is not None
    assert events[1].actor.user_digest == sha256(USER.subject.encode()).hexdigest()
    assert events[1].actor.client_kind == "agent"
    assert events[2].previous == changed and events[2].current == Responsibility(NEW_OWNER)
    assert service.responsibility_history(EVIDENCE, asset_id, after_revision=1, limit=1) == (events[1],)

    scope = f"a1/asset/{asset_id}"
    identity = Mock()
    identity.authenticate.return_value = SecurityContext(CallMode.DIRECT, Principal(PrincipalKind.USER, NEW_OWNER.subject),
                                                         source="be06-test")
    owner_policy = Mock()
    owner_policy.grant.return_value = None
    owner_service = AssetService(Mock(), Mock(), identity_provider=identity, policy_provider=owner_policy)
    with pytest.raises(AuthorizationDenied):
        owner_service.get_asset(EVIDENCE, asset_id)
    policy.denied.update({(CLIENT, "a3.update", scope), (USER, "a3.history", scope)})
    with pytest.raises(AuthorizationDenied):
        service.update_responsibility(EVIDENCE, asset_id, changed, expected_revision=3, reason="未授权")
    with pytest.raises(AuthorizationDenied):
        service.responsibility_history(EVIDENCE, asset_id)


def test_failure_rolls_back_registration_and_owner_change(setup):
    service, repo, _, _, _ = setup
    repo.fail_history = True
    with pytest.raises(AssetError, match="^STORAGE_ERROR$"):
        register(service)
    assert not repo.assets and not repo.changes
    repo.fail_history = False
    asset_id = register(service)
    before = service.get_asset(EVIDENCE, asset_id)
    repo.fail_history = True
    with pytest.raises(AssetError, match="^STORAGE_ERROR$"):
        service.update_responsibility(EVIDENCE, asset_id, Responsibility(NEW_OWNER), expected_revision=1, reason="失败示例")
    assert service.get_asset(EVIDENCE, asset_id) == before and len(repo.changes[asset_id]) == 1


def test_snapshot_refresh_updates_only_source_fields_and_rejects_invalid_or_failed_source(setup):
    service, repo, sources, policy, _ = setup
    asset_id = register(service, RESOURCE)
    service.update_metadata(EVIDENCE, asset_id, Metadata("独立名称"), expected_revision=1)
    before = service.get_asset(EVIDENCE, asset_id)
    newer = ProfessionalSnapshot(RESOURCE, "专业新名称", "RELATIONAL", 2)
    sources.read.side_effect = None
    sources.read.return_value = newer
    assert service.refresh_professional_snapshot(EVIDENCE, asset_id, expected_revision=1) == 2
    after = service.get_asset(EVIDENCE, asset_id)
    assert after == replace(before, snapshot=newer, verified_at=after.verified_at, snapshot_revision=2)
    assert after.verified_at >= before.verified_at and len(repo.changes[asset_id]) == 1
    with pytest.raises(AssetError, match="^WRITE_CONFLICT$"):
        service.refresh_professional_snapshot(EVIDENCE, asset_id, expected_revision=1)
    sources.read.return_value = SNAPSHOTS[MODEL]
    with pytest.raises(AuthorizationDenied):
        service.refresh_professional_snapshot(EVIDENCE, asset_id, expected_revision=2)
    sources.read.side_effect = TimeoutError("private connection detail")
    with pytest.raises(AssetError, match="^SOURCE_UNAVAILABLE$") as failure:
        service.refresh_professional_snapshot(EVIDENCE, asset_id, expected_revision=2)
    assert failure.value.__context__ is None
    policy.denied.add((CLIENT, "a1.refresh", f"a1/asset/{asset_id}"))
    with pytest.raises(AuthorizationDenied):
        service.refresh_professional_snapshot(EVIDENCE, asset_id, expected_revision=2)
    assert service.get_asset(EVIDENCE, asset_id) == after
