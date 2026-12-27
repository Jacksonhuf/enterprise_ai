"""P1 isolated professional provider with real A1, A6 and G1 services."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from cognitive_platform.domains.a_assets.a123_model import AssetError, AssetKind, ProfessionalRef, ProfessionalSnapshot
from cognitive_platform.domains.a_assets.a123_service import AssetService
from cognitive_platform.domains.a_assets.a6_model import ProfessionalVersion
from cognitive_platform.domains.a_assets.a6_service import LifecycleService
from cognitive_platform.domains.a_assets.workbench import BindingProof, Candidate, Workbench
from cognitive_platform.domains.b_cognition.drafts import DraftError, Reference
from cognitive_platform.domains.g_governance.access_control import Grant
from cognitive_platform.shared.errors import AuthorizationDenied
from cognitive_platform.shared.security_context import CallMode, Principal, PrincipalKind, SecurityContext


class Store:
    def __init__(self):
        self.assets = {}
        self.events = {}

    def transaction(self, **kwargs):
        return nullcontext(self)

    def insert(self, asset, initial):
        self.assets[asset.asset_id] = asset

    def get(self, asset_id):
        return self.assets.get(asset_id)

    def find(self, ref):
        return next((a.asset_id for a in self.assets.values() if a.snapshot.ref == ref), None)

    def latest(self, asset_id):
        events = self.events.get(asset_id)
        return events[-1] if events else None

    def history(self, asset_id, after_revision, limit):
        return tuple(self.events.get(asset_id, [])[after_revision:after_revision + limit])

    def append(self, event):
        self.events.setdefault(event.version.asset_id, []).append(event)


class Professional:
    def __init__(self):
        self.versions = {}
        self.approved = True
        self.valid = True

    def prepare(self, evidence, draft):
        if not draft.content:
            raise AssetError("INCOMPLETE_DEFINITION")
        ref = ProfessionalRef(AssetKind[draft.kind], draft.object_id)
        key = (draft.id, draft.revision)
        if key not in self.versions:
            number = 1 + sum(c.key.ref == ref for c in self.versions.values())
            digest = sha256(draft.content.encode()).hexdigest()
            self.versions[key] = Candidate(ProfessionalVersion(ref, str(number)), digest,
                                           draft.kind in ("B2_METRIC", "B2_RULE"))
        return self.versions[key]

    def read(self, evidence, ref):
        return ProfessionalSnapshot(ref, "Budget", ref.kind.name, 1)

    def scope(self, key):
        return key.ref.scope()

    def read_approval(self, evidence, key):
        if not self.approved:
            raise AssetError("APPROVAL_REQUIRED")
        return next(c.digest for c in self.versions.values() if c.key == key), 1, "review"

    def binding(self, evidence, candidate):
        if self.valid:
            return BindingProof(candidate, "1", candidate.dependencies, datetime.now(UTC) + timedelta(minutes=5))


@pytest.fixture
def scene():
    return make_scene()


def make_scene():
    store, prof = Store(), Professional()
    tenant = {"alice": "one", "bob": "one", "other": "two"}
    identity, policy, directory = Mock(), Mock(), Mock()
    identity.authenticate.side_effect = lambda user: SecurityContext(
        CallMode.DIRECT, Principal(PrincipalKind.USER, user), source="test") if user in tenant else None
    blocked = set()

    def grant(principal, request):
        if (principal.subject, request.action) in blocked:
            return None
        if principal.subject == "bob" and request.action not in ("draft.read", "draft.save"):
            return None
        return Grant(principal, request.action, request.resource, request.scope)

    policy.grant.side_effect = grant
    providers = dict(identity_provider=identity, policy_provider=policy)
    directory.eligible.return_value = True
    assets = AssetService(store, prof, directory=directory, **providers)
    lifecycle = LifecycleService(store, assets, prof, **providers)
    def reopen(repository):
        return Workbench(assets, lifecycle, prof, tenant_for=tenant.get, draft_repository=repository, **providers)

    wb = reopen(None)
    drafts = wb.drafts
    return SimpleNamespace(store=store, prof=prof, drafts=drafts, wb=wb, lifecycle=lifecycle,
                           tenant=tenant, blocked=blocked, reopen=reopen, assets=assets, providers=providers)


def create(scene, kind="B2_METRIC", key="one"):
    return scene.drafts.create("alice", "Budget", "finance", kind, key=key)


def ready(scene, kind="B2_METRIC", key="one"):
    doc = create(scene, kind, key)
    scene.drafts.save("alice", doc.id, 1, name="Budget", content="amount", key="save")
    return doc.id


def test_shared_draft_isolation_and_replay(scene):
    d = scene.drafts
    doc = create(scene)
    assert doc == create(scene)
    with pytest.raises(DraftError, match="IDEMPOTENCY_CONFLICT"):
        create(scene, "B2_TERM")
    assert doc.display_status == "PENDING" and doc.issues
    assert doc.allowed_actions == ("read", "save", "publish")
    assert not scene.store.assets
    with pytest.raises(DraftError, match="INVALID"):
        d.create("alice", "  ", "finance", "B2_TERM", key="empty")
    with pytest.raises(AuthorizationDenied):
        d.create("bob", "Budget", "finance", "B2_TERM", key="x")
    assert d.read("bob", doc.id).owner == "alice"
    assert not d.can_create("bob", "finance", "B2_METRIC")
    assert scene.wb.search("bob").items[0].allowed_actions == ("read", "save")
    with pytest.raises(AuthorizationDenied):
        scene.wb.publish("bob", doc.id, 1, key="publish")
    with pytest.raises(DraftError, match="ASSET_UNAVAILABLE"):
        d.read("other", doc.id)
    assert scene.wb.search("other").total == 0
    save = dict(name="Budget", content="amount", key="save")
    with pytest.raises(DraftError, match="ASSET_UNAVAILABLE"):
        d.save("other", doc.id, 1, **save)
    receipt = d.save("bob", doc.id, 1, **save)
    assert receipt.allowed_actions == ("read", "save")
    assert d.save("bob", doc.id, 1, **save) == receipt
    assert receipt.revision == 2 and receipt.owner == "alice" and receipt.editor == "bob"
    with pytest.raises(DraftError, match="IDEMPOTENCY_CONFLICT"):
        d.save("bob", doc.id, 1, **dict(save, content="other"))
    with pytest.raises(DraftError, match="REVISION_CONFLICT"):
        d.save("alice", doc.id, 1, **save)
    scene.blocked.add(("bob", "draft.save"))
    with pytest.raises(AuthorizationDenied):
        d.save("bob", doc.id, 1, **save)
    del scene.tenant["bob"]
    with pytest.raises(DraftError, match="AUTHENTICATION_REQUIRED"):
        d.read("bob", doc.id)


def test_masked_reference_can_only_be_retained_in_place(scene):
    d = scene.drafts
    ref = Reference("r1", "background", "protected")
    doc = d.create("alice", "Budget", "finance", "B31_EXPERIENCE", key="x", references=(ref,))
    masked, = d.read("bob", doc.id).references
    assert masked.target is None and masked.redacted
    other = create(scene)
    with pytest.raises(DraftError, match="UNRESOLVED_REFERENCE"):
        d.save("bob", other.id, 1, name="B", content="text", references=(masked,), key="bad")
    with pytest.raises(DraftError, match="UNRESOLVED_REFERENCE"):
        d.save("bob", doc.id, 1, name="B", content="text",
               references=(replace(masked, position="other"),), key="bad")
    d.save("bob", doc.id, 1, name="B", content="text", references=(masked,), key="ok")
    d.save("bob", doc.id, 2, name="B", content="new text", key="text-only")
    assert d.read("alice", doc.id).references == (ref,)


def test_publish_switches_exact_versions_and_stop_preserves_history(scene):
    wb = scene.wb
    first = wb.publish("alice", ready(scene), 2, key="p1")
    assert first.display_status == "EFFECTIVE"
    assert wb.publish("alice", first.id, 2, key="p1") == first
    with pytest.raises(DraftError, match="ASSET_UNAVAILABLE"):
        wb.revise("other", first.asset_id, first.version, key="unauthorized")
    draft = wb.revise("alice", first.asset_id, first.version, key="r")
    assert wb.search("alice", status="EFFECTIVE").items[0].allowed_actions == ("read",)
    copy = scene.drafts.read("alice", draft.id)
    assert copy.content == "amount"
    assert (copy.base_version, copy.base_digest) == (first.version, first.digest)
    with pytest.raises(DraftError, match="REVISION_CONFLICT"):
        wb.revise("alice", first.asset_id, first.version, key="another")
    assert sorted(row.display_status for row in wb.search("alice").items) == ["EFFECTIVE", "PENDING"]
    assert wb.search("alice", limit=1).total == 2
    assert wb.search("bob").total == 1
    assert wb.search("other").total == 0
    scene.drafts.save("alice", draft.id, 1, name="Budget", content="new", key="s2")
    for field, reason in (("approved", "APPROVAL_REQUIRED"), ("valid", "BINDING_REQUIRED")):
        setattr(scene.prof, field, False)
        with pytest.raises(AssetError, match=reason):
            wb.publish("alice", draft.id, 2, key="p2")
        assert scene.store.latest(first.asset_id).revision == 1
        setattr(scene.prof, field, True)
    second = wb.publish("alice", draft.id, 2, key="p2")
    assert first.asset_id == second.asset_id
    assert wb.search("alice", status="INACTIVE").items[0].version == first.version
    assert wb.search("alice", status="EFFECTIVE").items[0].version == second.version
    assert scene.drafts.read_version("alice", first.asset_id, first.version).content == "amount"
    assert scene.drafts.read_version("alice", first.asset_id, second.version).content == "new"
    with pytest.raises(AuthorizationDenied):
        scene.drafts.read_version("bob", first.asset_id, first.version)
    assert len(scene.store.assets) == 1 and len(scene.prof.versions) == 2
    scene.lifecycle.deactivate("alice", first.asset_id, expected_revision=2, reason="stop")
    assert wb.search("alice", status="INACTIVE").total == 2
    assert wb.search("alice", status="EFFECTIVE").total == 0
    history = wb.revise("alice", first.asset_id, first.version, key="from-history")
    original = scene.drafts.read("alice", history.id)
    assert original.base_revision == 3 and original.base_version == first.version
    assert original.base_digest == first.digest and original.content == "amount"


def test_incomplete_rejected_and_knowledge_does_not_require_handler(scene):
    doc = create(scene, "B2_TERM")
    with pytest.raises(AssetError, match="INCOMPLETE_DEFINITION"):
        scene.wb.publish("alice", doc.id, 1, key="p")
    assert not scene.store.assets
    scene.prof.valid = False
    assert scene.wb.publish("alice", ready(scene, "B2_TERM"), 2, key="ok").display_status == "EFFECTIVE"


@pytest.mark.parametrize("stopped", [False, True])
def test_recover_lost_activation_result(scene, monkeypatch, stopped):
    draft_id = ready(scene)
    original = scene.lifecycle.activate

    def lost(*args, **kwargs):
        original(*args, **kwargs)
        raise TimeoutError

    monkeypatch.setattr(scene.lifecycle, "activate", lost)
    with pytest.raises(DraftError, match="COMMIT_UNKNOWN"):
        scene.wb.publish("alice", draft_id, 2, key="p")
    with pytest.raises(DraftError, match="COMMIT_UNKNOWN"):
        scene.drafts.save("bob", draft_id, 2, name="B", content="changes", key="x")
    with pytest.raises(DraftError, match="COMMIT_UNKNOWN"):
        scene.wb.search("alice")
    with pytest.raises(DraftError, match="COMMIT_UNKNOWN"):
        scene.drafts.read("bob", draft_id)
    assert scene.wb.search("other").total == 0
    asset_id, = scene.store.assets
    if stopped:
        scene.lifecycle.deactivate("alice", asset_id, expected_revision=1, reason="stop")
    receipt = scene.wb.publish("alice", draft_id, 2, key="p")
    assert receipt.lifecycle_revision == 1
    assert len(scene.store.events[receipt.asset_id]) == 1 + int(stopped)
    assert scene.wb.search("alice", status="INACTIVE" if stopped else "EFFECTIVE").total == 1


def test_revision_race_creates_one_pending_version(scene):
    first = scene.wb.publish("alice", ready(scene), 2, key="v1")

    def revise(key):
        try:
            return scene.wb.revise("alice", first.asset_id, first.version, key=key).display_status
        except DraftError as error:
            return error.code

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(revise, ["a", "b"])) == ["PENDING", "REVISION_CONFLICT"]
    assert scene.wb.search("alice", status="PENDING").total == 1


@pytest.mark.parametrize("bad", ["expired", "other", "stale"])
def test_binding_proof_requires_current_candidate(scene, monkeypatch, bad):
    draft = ready(scene)
    binding = scene.prof.binding

    def invalid(evidence, candidate):
        proof = binding(evidence, candidate)
        if bad == "expired":
            return replace(proof, expires_at=datetime.now(UTC) - timedelta(seconds=1))
        if bad == "other":
            return replace(proof, candidate=replace(candidate, digest="0" * 64))
        return replace(proof, dependencies=("old-resource@1",))

    monkeypatch.setattr(scene.prof, "binding", invalid)
    with pytest.raises(AssetError, match="BINDING_REQUIRED"):
        scene.wb.publish("alice", draft, 2, key="p")
    assert not scene.store.events
    assert scene.wb.search("alice", status="PENDING").total == 1


def test_stale_approval_and_changed_content(scene, monkeypatch):
    draft = ready(scene)
    monkeypatch.setattr(scene.prof, "read_approval", lambda *args: ("0" * 64, 1, "old"))
    with pytest.raises(AssetError, match="PROFESSIONAL_EVIDENCE_CHANGED"):
        scene.wb.publish("alice", draft, 2, key="p")
    assert not scene.store.events
    scene.drafts.save("bob", draft, 2, name="B", content="edited", key="new")
    with pytest.raises(DraftError, match="REVISION_CONFLICT"):
        scene.wb.publish("alice", draft, 2, key="p")
    change = scene.drafts.changes("alice", draft)[-1]
    assert (change.actor, change.previous_revision, change.revision) == ("bob", 2, 3)


def test_status_failure_does_not_become_pending(scene, monkeypatch):
    scene.wb.publish("alice", ready(scene), 2, key="p")
    monkeypatch.setattr(scene.lifecycle, "get_lifecycle", lambda *args: None)
    with pytest.raises(AssetError, match="STATUS_UNAVAILABLE"):
        scene.wb.search("alice")


def test_stale_base_cannot_reactivate_after_stop(scene):
    first = scene.wb.publish("alice", ready(scene), 2, key="p")
    rev = scene.wb.revise("alice", first.asset_id, first.version, key="r")
    scene.lifecycle.deactivate("alice", first.asset_id, expected_revision=1, reason="stop")
    with pytest.raises(DraftError, match="REVISION_CONFLICT"):
        scene.wb.publish("alice", rev.id, 1, key="again")
    assert scene.wb.search("alice", status="EFFECTIVE").total == 0


def test_publish_right_rechecked_after_binding(scene, monkeypatch):
    draft = ready(scene)
    binding = scene.prof.binding

    def revoke(*args):
        scene.blocked.add(("alice", "draft.publish"))
        return binding(*args)

    monkeypatch.setattr(scene.prof, "binding", revoke)
    with pytest.raises(AuthorizationDenied):
        scene.wb.publish("alice", draft, 2, key="p")
    assert not scene.store.events


def test_competing_saves_preserve_one_editor(scene):
    draft = create(scene)

    def edit(actor):
        try:
            return scene.drafts.save(actor, draft.id, 1, name="B", content=actor, key="s").editor
        except DraftError as error:
            return error.code

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(edit, ("alice", "bob")))
    doc = scene.drafts.read("alice", draft.id)
    assert set(results) == {doc.editor, "REVISION_CONFLICT"}
    assert doc.content == doc.editor and doc.revision == 2


def test_cannot_skip_rule_binding_by_declaring_knowledge(scene, monkeypatch):
    draft = ready(scene, "B2_RULE")
    prepare = scene.prof.prepare
    monkeypatch.setattr(scene.prof, "prepare", lambda *args: replace(prepare(*args), executable=False))
    with pytest.raises(AssetError, match="INVALID_BINDING"):
        scene.wb.publish("alice", draft, 2, key="p")
    assert not scene.store.events


def test_registered_candidate_reused_after_rejection(scene):
    draft = ready(scene)
    scene.prof.approved = False
    with pytest.raises(AssetError, match="APPROVAL_REQUIRED"):
        scene.wb.publish("alice", draft, 2, key="p")
    asset_id, = scene.store.assets
    assert not scene.store.events
    scene.prof.approved = True
    assert scene.wb.publish("alice", draft, 2, key="p").asset_id == asset_id
    assert len(scene.prof.versions) == len(scene.store.assets) == 1
    assert len(scene.store.events[asset_id]) == 1
