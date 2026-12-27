"""P2-1 via real ABC composition, isolated stores, RDF parser and trusted test evidence."""

from base64 import b64encode
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

from fastapi.testclient import TestClient
import pytest

from backend.tests.contract.test_authoring_rest import IMPORT, payload
from backend.tests.contract.test_p1_draft_mysql import storage
from backend.tests.contract.test_p1_workbench import make_scene
from backend.tests.fixtures.int02_provider import OfflineScene
from backend.tests.unit.test_b1_semantics import _MemoryStore
from cognitive_platform.domains.b_cognition.b1_mysql import _Store
from cognitive_platform.abc_provider import ModelWorkbenchDependencies
from cognitive_platform.composition import TrustedHttpRuntime, compose_api
from cognitive_platform.domains.a_assets.a6_service import ReviewerAuthorization, ReviewDecision

ROOT = "/api/b1/workbench/"
INFO = dict(domain="orders", kind="B1_MODEL", name="Orders", description="订单业务语义模型")
MODEL = dict(domain="orders", model="order-model")


class Packages(_MemoryStore):
    def manifest(self, stored_id):
        return [dict(name=n, size=len(raw), digest=d) for n, raw, d in self.members(stored_id)]

    def review_actors(self, stored_id, revision):
        return self.reviews(stored_id)[revision - 1]["actors"]

    def review(self, stored_id, outcome, actors):
        result = super().review(stored_id, outcome, actors)
        result["created_at"] = datetime.now(UTC)
        return result


@pytest.fixture
def api(storage):
    scene = make_scene()
    host = OfflineScene()
    host.assets = host.lifecycle = scene.store
    host.b1 = Packages()
    events = []
    deps = ModelWorkbenchDependencies(lambda: storage, scene.tenant.get, lambda _, owner: "owner-" + owner, events.append)
    verifier = SimpleNamespace(verify=lambda claim: ReviewerAuthorization(claim, ReviewDecision.ALLOW, "test"))
    runtime = TrustedHttpRuntime(lambda _: None, lambda token: token if token in scene.tenant else None)

    def build():
        providers = host.build(model_workbench=deps, reviewer_verifier=verifier,
                               responsibility_directory=SimpleNamespace(eligible=lambda *_: True), **scene.providers)
        return compose_api(providers, runtime)

    with TestClient(build()) as client:
        yield SimpleNamespace(client=client, build=build, scene=scene, verifier=verifier, events=events, host=host)


def call(api, action, data, key=None, *, user="alice", status=200):
    headers = {"Authorization": "Bearer " + user}
    if key:
        headers["Idempotency-Key"] = key
    response = api.client.post(IMPORT if action == "import" else ROOT + action, headers=headers, json=data)
    assert response.status_code == status, (action, response.text)
    assert response.headers["cache-control"] == "no-store"
    return response.json()


def package(api, version="1"):
    imported = call(api, "import", dict(payload(), version=version))
    assert imported["technical_status"] == "CANDIDATE"
    return dict(model="order-model", version=version, digest=imported["digest"])


def revision(receipt):
    return dict(draft_id=receipt["draft_id"], expected_draft_revision=receipt["draft_revision"])


def review(api, receipt, ref, expected=0, outcome="APPROVED", **kwargs):
    data = dict(revision(receipt), digest=ref["digest"], expected_review_revision=expected, outcome=outcome)
    return call(api, "review", data, "review-" + str(expected), **kwargs)


def test_three_fields_reopen_import_review_publish(api):
    first = call(api, "save", dict(domain="orders", kind="B1_MODEL", name="Orders"), "new")
    assert first["display_status"] == "PENDING" and first["issues"]
    assert not api.scene.store.assets and not api.host.b1.models
    call(api, "publish", revision(first), "early", status=422)
    uid = {"draft_id": first["draft_id"]}
    assert call(api, "drafts", {"domain": "orders"}, user="bob")["items"][0]["draft_id"] == first["draft_id"]
    with TestClient(api.build()) as client:
        assert call(SimpleNamespace(client=client), "read", uid, user="bob")["name"] == "Orders"
    ref = package(api)
    assert package(api) == ref
    data = INFO | ref | revision(first)
    saved = call(api, "save", data, "link")
    assert not saved["issues"] and saved["draft_revision"] == 2
    assert call(api, "save", data, "link") == saved
    call(api, "save", data, "stale", status=409)
    assert call(api, "read", uid)["description"] == INFO["description"]
    candidate = call(api, "versions", MODEL)["items"][0]
    assert candidate["display_status"] == "PENDING" and candidate["digest"] == ref["digest"]
    assert candidate["members"][0]["name"] == "orders.ttl"
    assert "content_base64" not in str(candidate)
    assert call(api, "publish", revision(saved), "pub", status=422)["error"]["code"] == "B1_APPROVAL_REQUIRED"
    assert review(api, saved, ref)["review_revision"] == 1
    published = call(api, "publish", revision(saved), "pub")
    assert published["display_status"] == "EFFECTIVE"
    assert published["selector"] == dict(ref, domain="orders", asset_id=published["selector"]["asset_id"])
    assert published["lifecycle_revision"] == 1
    assert published == call(api, "publish", revision(saved), "pub")
    assert call(api, "drafts", {"domain": "orders"})["items"] == []
    assert call(api, "versions", MODEL)["items"][0]["display_status"] == "EFFECTIVE"
    assert len(api.scene.store.assets) == 1 and len(next(iter(api.scene.store.events.values()))) == 1


def publish_first(api):
    ref = package(api)
    saved = call(api, "save", INFO | ref, "save1")
    review(api, saved, ref)
    return call(api, "publish", revision(saved), "pub1")


def test_second_version_and_history(api):
    first = publish_first(api)
    asset_id = first["selector"]["asset_id"]
    ref = package(api, "1.2.0")
    edit = dict(INFO | ref, description="新版本订单业务说明", asset_id=asset_id, expected_lifecycle_revision=1)
    call(api, "save", INFO | ref, "no-base", status=409)
    call(api, "save", dict(edit, expected_lifecycle_revision=0), "old", status=409)
    saved = call(api, "save", edit, "edit")
    call(api, "save", edit, "edit2", status=409)
    assert review(api, saved, ref, outcome="CHANGES_REQUESTED")["review_revision"] == 1
    call(api, "publish", revision(saved), "pub2", status=422)
    assert [v["display_status"] for v in call(api, "versions", MODEL)["items"]] == ["EFFECTIVE", "PENDING"]
    review(api, saved, ref, expected=1)
    api.verifier.verify = lambda claim: None
    denied = call(api, "publish", revision(saved), "pub2", status=422)
    assert denied["error"]["code"] == "REVIEWER_AUTH_UNVERIFIED"
    assert len(api.scene.store.events[asset_id]) == 1
    api.verifier.verify = lambda claim: ReviewerAuthorization(claim, ReviewDecision.ALLOW, "trusted")
    second = call(api, "publish", revision(saved), "pub2")
    assert second["selector"]["asset_id"] == asset_id and second["lifecycle_revision"] == 2
    assert second["selector"]["version"] == "1.2.0"
    items = call(api, "versions", MODEL)["items"]
    assert [v["display_status"] for v in items] == ["INACTIVE", "EFFECTIVE"]
    assert [v["description"] for v in items] == [INFO["description"], edit["description"]]
    call(api, "save", dict(edit, expected_lifecycle_revision=2), "duplicate", status=409)


def test_review_is_exact_authorized_and_repeatable(api):
    ref = package(api)
    saved = call(api, "save", INFO | ref, "save")
    review(api, saved, dict(ref, digest="0" * 64), status=409)
    review(api, dict(saved, draft_revision=2), ref, status=409)
    api.scene.blocked.add(("alice", "b1.review"))
    review(api, saved, ref, status=403)
    api.scene.blocked.clear()
    assert review(api, saved, ref)["review_revision"] == 1
    assert review(api, saved, ref)["review_revision"] == 1
    review(api, saved, ref, outcome="REJECTED", status=409)
    assert len(api.host.b1.reviews(1)) == 1
    assert any(event.get("review_revision") == 1 for event in api.events)
    assert "content_base64" not in str(api.events) and INFO["description"] not in str(api.events)
    for action in ("draft.publish", "a6.activate"):
        api.scene.blocked.add(("alice", action))
        call(api, "publish", revision(saved), "pub", status=403)
        api.scene.blocked.clear()
    assert not api.scene.store.events
    call(api, "publish", revision(saved), "pub")
    api.scene.blocked.add(("alice", "draft.publish"))
    call(api, "publish", revision(saved), "pub", status=403)


def test_restricted_collaboration_and_cross_tenant(api):
    ref = package(api)
    saved = call(api, "save", INFO | ref, "save")
    uid = {"draft_id": saved["draft_id"]}
    call(api, "read", uid, user="other", status=404)
    call(api, "save", INFO | revision(saved), "other", user="other", status=404)
    call(api, "publish", revision(saved), "pub", user="other", status=404)
    masked = call(api, "read", uid, user="bob")
    assert masked["package_redacted"] and ref["digest"] not in str(masked)
    updated = call(api, "save", dict(INFO | revision(saved), description="补充说明"), "edit", user="bob")
    detail = call(api, "read", uid)
    assert detail["description"] == "补充说明" and detail["digest"] == ref["digest"]
    assert detail["owner_display"] == "owner-alice"
    review(api, updated, ref, user="bob", status=403)
    call(api, "publish", revision(updated), "pub", user="bob", status=403)
    call(api, "save", INFO, "new", user="bob", status=403)
    call(api, "drafts", dict(domain="orders"), user="expired", status=401)


def test_invalid_package_and_forged_fields_do_not_change_draft(api):
    saved = call(api, "save", INFO, "start")
    invalid = call(api, "import", payload(b"bad TTL"), status=422)
    assert invalid["validation"]
    ref = package(api)
    different = payload(b"<urn:other> a <http://www.w3.org/2002/07/owl#Class> .")
    call(api, "import", different, status=409)
    for change in (dict(owner="x"), dict(checked=True), dict(status="EFFECTIVE"),
                   dict(annotations={}), dict(kind="B31_EXPERIENCE"), dict(version="2")):
        call(api, "save", INFO | revision(saved) | change, "change", status=400)
    call(api, "save", dict(INFO | revision(saved) | ref, digest="f" * 64), "bad", status=409)
    assert call(api, "read", {"draft_id": saved["draft_id"]})["draft_revision"] == 1
    linked = call(api, "save", INFO | revision(saved) | ref, "updated")
    call(api, "save", dict(INFO | revision(linked) | ref, domain="wrong"), "wrong", status=400)
    call(api, "save", dict(INFO | revision(linked) | ref, model="different"), "wrong", status=400)
    assert call(api, "versions", MODEL)["items"][0]["review_outcome"] is None


def test_lost_activation_reply_reconciles_without_a_second_event(api, monkeypatch):
    ref = package(api)
    saved = call(api, "save", INFO | ref, "save")
    review(api, saved, ref)
    append = api.scene.store.append

    def lose_response(event):
        append(event)
        raise TimeoutError()

    monkeypatch.setattr(api.scene.store, "append", lose_response)
    failure = call(api, "publish", revision(saved), "pub", status=503)
    assert failure["error"]["code"] == "COMMIT_UNKNOWN"
    call(api, "publish", revision(saved), "different", status=503)
    with TestClient(api.build()) as client:
        receipt = call(SimpleNamespace(client=client), "publish", revision(saved), "pub")
    assert receipt["lifecycle_revision"] == 1
    assert len(next(iter(api.scene.store.events.values()))) == 1


def test_verify_original_ttl_before_approval_and_activation(api):
    ref = package(api)
    saved = call(api, "save", INFO | ref, "save")
    files = api.host.b1.packages[1][0]
    original = files[0]
    files[0] = (original[0], original[1] + b" ", original[2])
    review(api, saved, ref, status=422)
    assert not api.host.b1.reviews(1)
    api.host.b1.packages[1][0][0] = original
    review(api, saved, ref)
    api.host.b1.packages[1][0][0] = (original[0], original[1], "0" * 64)
    assert call(api, "publish", revision(saved), "pub", status=422)["error"]["code"] == "SOURCE_INTEGRITY_ERROR"
    assert not api.scene.store.events


def test_supply_chain_v120_import_and_independent_activation(api):
    source = Path(__file__).resolve().parents[3] / "scripts/initialization/supply_chain/package/ontology"
    ttl = source / "B1_supply_chain_ontology_v1.2.0.ttl"
    data = dict(domain="supply", model="supply-chain", version="1.2.0", name="供应链业务语义模型")
    imported = call(api, "import", dict(data, members=[dict(name=ttl.name, content_base64=b64encode(ttl.read_bytes()).decode())]))
    assert [v["status"] for v in imported["validation"][:3]] == ["PASSED"] * 3
    saved = call(api, "save", dict(data, kind="B1_MODEL", digest=imported["digest"]), "supply")
    review(api, saved, imported)
    result = call(api, "publish", revision(saved), "publish")
    assert result["selector"]["version"] == "1.2.0"
    assert result["selector"]["digest"] == imported["digest"]
    assert not any("mapping" in event["operation"] for event in api.events)


def test_rejects_an_inconsistent_lifecycle_without_inventing_state(api, monkeypatch):
    publish_first(api)
    monkeypatch.setattr(api.scene.store, "history", lambda *_: ())
    assert call(api, "versions", MODEL, status=503)["error"]["code"] == "STATUS_UNAVAILABLE"


def test_manifest_and_actor_queries_use_exact_version_and_revision(storage):
    storage.db.create_function("OCTET_LENGTH", 1, len)
    storage.db.executescript("""
        CREATE TABLE b1_member (version_id, name, content, digest);
        CREATE TABLE b1_review (version_id, revision, actors);
        INSERT INTO b1_review VALUES (1, 1, '{"user":"old"}'), (1, 2, '{"user":"current"}');
        INSERT INTO b1_review VALUES (2, 2, '{"user":"other"}');
    """)
    storage.db.executemany("INSERT INTO b1_member VALUES (?, ?, ?, ?)",
                           [(1, b"one.ttl", b"data", "a"), (2, b"two.ttl", b"other", "b")])
    store = _Store(storage)
    assert store.manifest(1) == [dict(name="one.ttl", size=4, digest="a")]
    assert store.review_actors(1, 2) == {"user": "current"}
