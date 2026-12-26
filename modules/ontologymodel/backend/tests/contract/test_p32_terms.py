"""B2.1 P3-2 through the ABC HTTP provider with isolated stores and trusted review ports."""

from datetime import UTC, datetime, timedelta
import json

import pytest

from backend.tests.contract.test_p3_term_workbench import (
    PREFIX, activate, api, load_package, post, ref, revision, seed, storage, terms,
)
from cognitive_platform.domains.a_assets.a123_model import AssetKind, ProfessionalRef, Responsibility, SubjectRef
from cognitive_platform.domains.a_assets.a6_model import ProfessionalVersion
from cognitive_platform.domains.a_assets.be11_professional import B2Approval
from cognitive_platform.domains.b_cognition.b2_model import B1Reference, Key, Metric, Snapshot, fingerprint
from cognitive_platform.domains.b_cognition.b2_reviews import ReviewAuthority, ReviewGrant


@pytest.fixture
def room(terms, api):
    key = load_package(api, PREFIX + """
        ex:Place a owl:Class .
        ex:Room a owl:Class ; rdfs:subClassOf ex:Place ; rdfs:label "Room"@en, "房间"@zh ;
            rdfs:comment "可预订的空间"@zh .
        ex:Other a owl:Class ; rdfs:label "外部" .
        ex:code a owl:DatatypeProperty ; rdfs:domain ex:Place ; rdfs:label "编号" .
        ex:noLabel a owl:DatatypeProperty ; rdfs:domain ex:Room .
        ex:secret a owl:DatatypeProperty ; rdfs:domain ex:Other ; rdfs:label "无关" .
    """, domain="facilities")
    activate(api, key)
    return dict(kind="B2_TERM", domain="facilities", subject=ref(key, "urn:test:Room"),
                name_source=dict(kind="OBJECT"))


def test_select_and_publish(terms, room):
    query = dict(domain=room["domain"], subject=room["subject"])
    names = post(terms, "name-candidates", query)["items"]
    assert {r["display_name"] for r in names} == {"房间", "编号"}
    post(terms, "save", dict(room, name="自填"), "forged", status=400)
    saved = post(terms, "save", dict(room, aliases=["ROOM A"]), "one")
    assert not saved["issues"] and "publish" in saved["allowed_actions"]
    view = post(terms, "read", dict(draft_id=saved["draft_id"]))
    assert view["name"] == "房间" and view["definition"] == "" and view["source_description"] == "可预订的空间"
    result = post(terms, "publish", revision(saved), "pub")
    assert result["display_status"] == "EFFECTIVE" and result["revision"] == 1
    assert result == post(terms, "publish", revision(saved), "pub")
    assert post(terms, "read", result["base"])["name_source"] == room["name_source"]
    found = post(terms, "search", dict(domain=room["domain"], query="room a"))
    assert found["items"][0]["matched_fields"] == ["aliases"]
    lookup = terms.providers.term_workbench.execution_targets
    choices = lookup("alice", "facilities", "room a")
    assert len(choices) == 1 and choices[0]["subject"] == room["subject"]
    assert not lookup("alice", "facilities", "room")


def test_confirm_exact_set_and_revision(terms, room):
    seed(terms, "one", "房间")
    saved = post(terms, "save", room, "one")
    post(terms, "publish", revision(saved), "missing", status=409)
    confirm = dict(revision(saved), confirmation=saved["confirmation"])
    seed(terms, "two", "预订", ("房间",))
    post(terms, "publish", confirm, "stale", status=409)
    checked = post(terms, "conflicts", dict(room, draft_id=saved["draft_id"]))
    assert len(checked["conflicts"]) == 2
    changed = post(terms, "save", dict(room, **revision(saved), aliases=["客房"]), "two")
    post(terms, "publish", dict(revision(changed), confirmation=checked["confirmation"]), "old", status=409)
    request = dict(revision(changed), confirmation=changed["confirmation"])
    terms.scene.blocked.add(("alice", "b2.confirm_conflicts"))
    post(terms, "publish", request, "pub", status=403)
    terms.scene.blocked.clear()
    post(terms, "publish", request, "pub")
    post(terms, "publish", revision(changed), "pub", status=409)


def test_review_activation_retry_history_and_deactivation(terms, room):
    saved = post(terms, "save", dict(room, aliases=["旧词"]), "one")
    first = post(terms, "publish", revision(saved), "first")
    edit = dict(room, aliases=["新词"], base=first["base"], definition="人工补充")
    next_save = post(terms, "save", edit, "two")
    assert not next_save["conflicts"]
    query = dict(domain=room["domain"], query="旧词")
    terms.scene.blocked.add(("alice", "a6.activate"))
    post(terms, "publish", revision(next_save), "second", status=403)
    terms.scene.blocked.clear()
    assert post(terms, "search", query)["items"][0]["base"] == first["base"]
    assert not post(terms, "search", dict(query, query="新词"))["total"]
    second = post(terms, "publish", revision(next_save), "second")
    assert second["asset_id"] == first["asset_id"] and second["revision"] == second["lifecycle_revision"] == 2
    assert not post(terms, "search", query)["total"]
    assert post(terms, "search", dict(query, query="新词"))["total"] == 1
    assert not post(terms, "search", dict(query, query="人工补充"))["total"]
    versions = dict(asset_id=first["asset_id"])
    assert [r["display_status"] for r in post(terms, "versions", versions)["items"]] == ["INACTIVE", "EFFECTIVE"]
    terms.providers.resolve_effective.__self__.deactivate("alice", first["asset_id"], expected_revision=2,
                                                         reason="stop")
    assert not post(terms, "search", dict(domain=room["domain"]))["total"]
    assert all(r["display_status"] == "INACTIVE" for r in post(terms, "versions", versions)["items"])


def test_trusted_first_review_and_withdrawal(terms, room, monkeypatch):
    now = datetime.now(UTC)
    ledger = {}
    saved = post(terms, "save", room, "one")
    reviews = ReviewAuthority(
        latest=lambda _, ref: ledger.get(ref), approval=B2Approval, clock=lambda: now,
        authorized=lambda actor, grant, decision: actor == "alice",
        commit=lambda _, grant, decision: ledger.update({grant.reference: (grant, decision, fingerprint(decision))}),
    )
    monkeypatch.setattr(terms.reviews, "read_approval", reviews.read_approval)
    monkeypatch.setattr(terms.reviews, "issue_first", reviews.issue_first, raising=False)
    assert post(terms, "publish", revision(saved), "first", status=422)["error"]["code"] == "APPROVAL_REQUIRED"
    assert not post(terms, "search", dict(domain=room["domain"]))["total"]
    assert post(terms, "read", dict(draft_id=saved["draft_id"]))["display_status"] == "PENDING"

    def grant_for(actor, ref):
        return ReviewGrant(reference=ref, reviewer="a"*64, client="b"*64, client_kind="application",
                           scope="c"*64, issued=now, deadline=now+timedelta(minutes=2), expires=now+timedelta(days=1))

    monkeypatch.setattr(terms.providers.term_workbench, "_grant_for", grant_for)
    terms.scene.blocked.add(("alice", "b2.review"))
    post(terms, "publish", revision(saved), "first", status=403)
    assert not ledger
    terms.scene.blocked.clear()
    result = post(terms, "publish", revision(saved), "first")
    assert result["revision"] == 1 and len(ledger) == 1
    assert post(terms, "search", dict(domain=room["domain"]))["total"] == 1
    reviews.authorized = lambda *_: False
    assert not post(terms, "search", dict(domain=room["domain"]))["total"]


def test_metric_and_property_exact_binding(terms, room):
    subject = B1Reference(**room["subject"])
    for uid, links in (("used", (subject,)), ("unrelated", ())):
        metric = Metric(name="使用率", domain=room["domain"], references=links, definition="指标说明",
                        population="可用房间", time_basis="日", conditions="开放", unit="%", formula="占用数量占比")
        row = Snapshot(Key(kind="METRIC", object_id=uid), 1, fingerprint(metric), metric)
        terms.store.append(row)
        ref_key = ProfessionalRef(AssetKind.B2_METRIC, uid)
        asset = terms.providers.assets.register_asset("alice", ref_key,
                                                     responsibility=Responsibility(SubjectRef("USER", "alice")))
        terms.providers.resolve_effective.__self__.activate(
            "alice", asset, ProfessionalVersion(ref_key, "1"), expected_revision=0, reason="fixture")
    query = dict(domain=room["domain"], subject=room["subject"])
    choices = post(terms, "name-candidates", query)["items"]
    assert len(choices) == 3
    sources = {c["name_source"]["kind"]: c["name_source"] for c in choices}
    metric = sources["METRIC"]
    assert metric["target"]["object_id"] == "used"
    post(terms, "save", dict(room, name_source=dict(metric, asset_id=asset)), "wrong", status=422)
    field = sources["PROPERTY"]
    wrong = dict(field, target=dict(field["target"], iri="urn:test:secret"))
    post(terms, "save", dict(room, name_source=wrong), "wrong2", status=422)
    for source in (metric, field):
        saved = post(terms, "save", dict(room, name_source=source, aliases=["别称" + source["kind"]]), source["kind"])
        released = post(terms, "publish", revision(saved), "pub-" + source["kind"])
        assert post(terms, "read", released["base"])["name_source"] == source
    lookup = terms.providers.term_workbench.execution_targets
    assert len(lookup("alice", room["domain"], "使用率")) == 2
    unique = lookup("alice", room["domain"], "使用率", subject=room["subject"])
    assert unique == lookup("alice", room["domain"], "别称metric")
    assert len(unique) == 1 and unique[0]["target"]["asset_id"] == metric["asset_id"]
    assert lookup("alice", room["domain"], "别称PROPERTY")[0]["field"] == field["target"]
    terms.providers.resolve_effective.__self__.deactivate("alice", metric["asset_id"], expected_revision=1,
                                                         reason="stop")
    assert not lookup("alice", room["domain"], "别称metric")


def test_unknown_activation_replays_without_duplicate(terms, room, monkeypatch):
    saved = post(terms, "save", room, "one")
    original = terms.scene.store.append

    def timeout(event):
        original(event)
        raise TimeoutError()

    with monkeypatch.context() as scoped:
        scoped.setattr(terms.scene.store, "append", timeout)
        post(terms, "publish", revision(saved), "pub", status=503)
    changed = dict(revision(saved), confirmation="0"*64)
    post(terms, "publish", changed, "pub", status=409)
    result = post(terms, "publish", revision(saved), "pub")
    assert len(terms.scene.store.events[result["asset_id"]]) == 1
    assert result["revision"] == 1


def test_legacy_draft_requires_explicit_reselection(terms, room, storage):
    saved = post(terms, "save", room, "one")
    current = dict(draft_id=saved["draft_id"])
    stored, = storage.db.execute("SELECT document_json FROM b_workbench_draft WHERE draft_id = ?",
                                 (saved["draft_id"],)).fetchone()
    legacy = dict(json.loads(stored), references=[], name="历史名称", content='{"definition":"原说明"}')
    storage.db.execute("UPDATE b_workbench_draft SET document_json = ? WHERE draft_id = ?",
                       (json.dumps(legacy), saved["draft_id"]))
    storage.db.commit()
    opened = post(terms, "read", current)
    assert opened["name"] == "历史名称" and "publish" not in opened["allowed_actions"]
    post(terms, "publish", revision(saved), "pub", status=422)
    post(terms, "save", dict(kind="B2_TERM", domain=room["domain"], **revision(saved)), "old", status=400)
    updated = post(terms, "save", dict(room, **revision(saved)), "edit")
    assert not updated["issues"] and post(terms, "read", current)["definition"] == "原说明"


def test_failed_candidate_can_be_corrected_and_authorization_is_live(terms, room):
    saved = post(terms, "save", room, "one")
    terms.scene.blocked.add(("alice", "draft.publish"))
    post(terms, "publish", revision(saved), "pub", status=403)
    assert not terms.store.rows
    terms.scene.blocked.clear()
    terms.scene.blocked.add(("alice", "b2.review"))
    post(terms, "publish", revision(saved), "pub", status=403)
    terms.scene.blocked.clear()
    updated = post(terms, "save", dict(room, **revision(saved), definition="修正"), "edit")
    assert not updated["conflicts"]
    result = post(terms, "publish", revision(updated), "corrected")
    assert result["revision"] == 2 and result["lifecycle_revision"] == 1
    terms.scene.blocked.add(("alice", "draft.reference"))
    masked = post(terms, "read", result["base"])
    assert masked["name"] is None and "urn:test:" not in str(masked)
    assert not post(terms, "search", dict(domain=room["domain"]))["total"]
    assert post(terms, "versions", dict(asset_id=result["asset_id"]))["items"][0]["name"] is None


def test_invalid_selections_and_confirmation_cannot_bypass_checks(terms, room):
    for field in ("subject", "name_source"):
        data = {k: v for k, v in room.items() if k != field}
        post(terms, "save", data, field, status=400)
    post(terms, "save", dict(room, name_source={"kind": "RULE"}), "rule", status=400)
    saved = post(terms, "save", room, "one")
    for attempt in (dict(confirmation=True), dict(approved=True), dict(review_ref="self")):
        post(terms, "publish", dict(revision(saved), **attempt), "forged", status=400)
    assert not terms.store.rows
