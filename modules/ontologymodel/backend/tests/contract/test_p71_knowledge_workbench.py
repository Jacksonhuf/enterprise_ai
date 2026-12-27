"""Narrative editing and protection of the exact approved projection, without MySQL."""

from dataclasses import replace
import json
from types import SimpleNamespace
from unittest.mock import Mock

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from backend.tests.contract.test_p1_workbench import make_scene
from cognitive_platform import knowledge_workbench as kw
from cognitive_platform.domains.b_cognition.b3_model import B3Error, snapshot, fingerprint
from cognitive_platform.domains.b_cognition.drafts import DraftError, _MemoryRepository
from cognitive_platform.domains.b_cognition.knowledge_drafts import Form, KINDS, POSITIONS
from cognitive_platform.domains.b_cognition.knowledge_reviews import Reviews, digest
from cognitive_platform.shared.errors import AuthorizationDenied
from cognitive_platform.shared.security_context import CallMode, Principal, PrincipalKind, SecurityContext
from cognitive_platform.workbench_rest import mount_workbench
from cognitive_platform.workbench_service import LegacyDrafts


def text(value):
    return dict(segments=[dict(text=value)])


def form(kind="B31_EXPERIENCE", position="insights", source="B1"):
    target = dict(source=source, digest="a" * 64)
    if source == "B1":
        target.update(domain="travel", model="expense", version="v1", iri="urn:business:Expense", kind="CLASS")
    elif source == "B2":
        target.update(kind="METRIC", object_id="balance", revision=1)
    else:
        target.update(kind="B3.1", object_id="experience", revision=1)
    sections = {k: [text("内容 " + k)] for k in POSITIONS[kind]}
    if position != "asset":
        sections[position] = [text("第一段"), dict(segments=[dict(text="复核"), dict(ref_id="r1"), dict(text="。")])]
    return dict(kind=kind, domain="travel", name="差旅依据", content=dict(definition="正式说明", sections=sections),
                references=[dict(ref_id="r1", position=position, target=target, purpose="报销依据")])


@pytest.fixture
def api(monkeypatch):
    scene = make_scene()
    scene.providers["identity_provider"].authenticate.side_effect = lambda user: SecurityContext(
        CallMode.DELEGATED, Principal(PrincipalKind.USER, user), Principal(PrincipalKind.APPLICATION, "app"), "test")
    repo = _MemoryRepository()
    monkeypatch.setattr(kw, "MySQLRepository", lambda _: repo)
    events = []
    deps = SimpleNamespace(connect=None, owner_display=lambda e, user: user, audit=events.append,
                           tenant_for=scene.tenant.get)
    formal = Mock()
    service = kw.KnowledgeWorkbench(deps, scene.assets, scene.lifecycle, None, None, None, None, formal,
                                    Mock(), None, Mock(), **scene.providers)
    app = FastAPI()
    mount_workbench(app, service, lambda user: user if user in scene.tenant else None, knowledge=True)
    with TestClient(app) as client:
        def post(op, body, key=None, status=200, user="alice"):
            headers = {"Authorization": "Bearer " + user}
            if key:
                headers["Idempotency-Key"] = key
            res = client.post("/api/b3/workbench/knowledge/" + op, json=body, headers=headers)
            assert res.status_code == status, (op, res.text)
            return res.json()

        yield SimpleNamespace(post=post, scene=scene, service=service, events=events, formal=formal, repo=repo)


def test_all_27_fields_roundtrip_and_compile(api):
    assert [len(v) for v in POSITIONS.values()] == [5, 7, 7, 8]
    for kind, fields in POSITIONS.items():
        for k in fields:
            body = form(kind, k, "B3" if k == "sources" else "B1")
            checks = api.post("check", body)
            assert not checks["issues"]
            assert checks["anchors"] == [dict(position=k, paragraph=1, segment=1, ref_id="r1")]
            row = api.post("save", body, kind + k)
            detail = api.post("read", dict(draft_id=row["draft_id"]))
            assert detail["content"]["sections"] == body["content"]["sections"]
            compiled = Form.model_validate(body).compile()
            assert getattr(compiled, k) == ("第一段", "复核⟦r1⟧。")
            assert compiled.summary == "正式说明" and compiled.references[0].position == k


def test_sharing_masking_conflicts_and_stale_target(api):
    body, post = form(), api.post
    created = post("save", body, "one")
    uid = created["draft_id"]
    assert created == post("save", body, "one")
    post("save", dict(body, name="冲突"), "one", 409)
    post("read", dict(draft_id=uid), status=404, user="other")
    detail = post("read", dict(draft_id=uid), user="bob")
    assert detail["references"] == [dict(ref_id="r1", position="insights", redacted=True)]
    assert "报销依据" not in str(detail) and "urn:business" not in str(detail)
    masked = dict(body, draft_id=uid, expected_draft_revision=1, references=detail["references"])
    post("save", dict(body, references=detail["references"]), "inject", 422)
    moved = form()
    moved["content"]["sections"]["insights"].reverse()
    post("save", dict(masked, content=moved["content"]), "move", 422, "bob")
    assert post("save", masked, "same", 200, "bob")["draft_revision"] == 2
    post("save", masked, "stale", 409)
    assert post("read", dict(draft_id=uid))["references"][0]["target"] == body["references"][0]["target"]
    api.formal.resolve.side_effect = AuthorizationDenied()
    post("publish", dict(kind=body["kind"], draft_id=uid, expected_draft_revision=2), "pub", 422)
    cleared = dict(masked, expected_draft_revision=2, references=[])
    cleared["content"]["sections"]["insights"] = [text("保留说明")]
    post("save", cleared, "implicit", 422)
    post("save", dict(cleared, removed_ref_ids=["r1"]), "explicit")
    assert not api.scene.store.events and "urn:business" not in str(api.events)
    assert not LegacyDrafts.accepts(None, api.repo.get("one", uid).doc)


def test_minimal_save_and_publication_gates(api):
    post = api.post
    item = post("save", dict(name="简要", kind="B35_ACTION", domain="travel"), "min")
    assert len(item["issues"]) == 9
    publish = dict(kind="B35_ACTION", draft_id=item["draft_id"], expected_draft_revision=1)
    post("publish", publish, "incomplete", 422)
    post("publish", dict(publish, kind="B34_DECISION"), "wrong", 404)
    post("save", dict(form(), kind="B32_METHOD"), "not-enabled", 400)
    post("save", dict(form(), sql="SELECT 1"), "invalid", 400)
    post("save", dict(form(), kind="B33_JUDGMENT"), "mixed", 422)
    post("save", form(position="sources"), "source", 422)
    post("save", form(position="background", source="B3"), "context", 422)
    post("save", form(), status=400)
    post("save", form(), "denied", 403, "bob")
    assert not api.scene.store.events


def test_deterministic_use_requires_support_and_does_not_execute(api):
    body = form(source="B2")
    assert api.post("check", body)["issues"] == []
    body["references"][0]["usage"] = "DETERMINISTIC"
    assert api.post("check", body)["issues"][0]["code"] == "BINDING_REQUIRED"
    item = api.post("save", body, "metric")
    ask = dict(kind=body["kind"], draft_id=item["draft_id"], expected_draft_revision=1)
    assert api.post("publish", ask, "publish", 422)["error"]["code"] == "BINDING_REQUIRED"
    api.service.support = lambda e, t: t.object_id == "balance" and t.revision == 1
    assert not api.post("check", body)["issues"]
    api.service.reviews.stage.assert_not_called()
    assert not api.scene.store.events


def test_local_basis_and_asset_gate_are_independent(api):
    body = form("B34_DECISION", "factors", "B3")
    link = body["references"][0]
    link["target"].update(kind="B3.2", local=dict(kind="STEP", local_id="S1"))
    link.update(necessity="CONDITIONAL", condition="需要核实时")
    api.post("check", body, status=400)
    rule = dict(source="B2", kind="RULE", object_id="eligible", revision=1, digest="b" * 64)
    link["basis"] = dict(rule=rule, inputs=["qty"], evidence=["approved"])
    body["references"].append(dict(ref_id="r2", position="asset", target=rule, purpose="整体准入"))
    assert not api.post("check", body)["issues"]
    definition = Form.model_validate_json(json.dumps(body)).compile()
    assert [u.necessity for u in definition.references] == ["CONDITIONAL", "REQUIRED"]
    assert definition.references[0].criterion().target == definition.references[1].target
    api.service.condition_check.side_effect = AuthorizationDenied()
    assert api.post("check", body)["issues"][0]["path"] == "references.0"
    link["mode"] = "LATEST_COMPATIBLE"
    api.post("check", body, status=400)


def test_scene_picker_matches_html(api):
    for kind, field in (("B33_JUDGMENT", "scenarios"), ("B35_ACTION", "situations")):
        data = form(kind, field, "B2")
        data["references"][0]["target"]["kind"] = "RULE"
        assert not api.post("check", data)["issues"]
        api.post("check", form(kind, field, "B3"), status=422)


def test_approval_integrity():
    value = Form.model_validate(form())
    definition = value.compile()
    kind = "B3.1"
    row = snapshot(kind, "sample", 1, fingerprint(kind, definition), definition)
    event = dict(version=[kind, "sample", 1, row.digest], draft=["key", 3], decision="APPROVED",
                 user="user", client="app", form=value.model_dump(mode="json", exclude_none=True))

    def record():
        return 1, row.digest, "key", 3, json.dumps(event), digest(event)

    assert Reviews.verified(row, record()) == value
    with pytest.raises(B3Error):
        Reviews.verified(replace(row, revision=2), record())
    event["form"]["content"]["definition"] = "changed"
    with pytest.raises(B3Error):
        Reviews.verified(row, record())
    with pytest.raises(DraftError):
        invalid = form()
        invalid["content"]["sections"]["limitations"] = [text("⟦r1⟧")]
        Form.model_validate(invalid).compile()


def test_whole_asset_rule_must_be_explicitly_removed(api):
    first = form("B34_DECISION", "asset", "B2")
    first["references"][0]["target"]["kind"] = "RULE"
    stored = api.post("save", first, "asset")
    edit = dict(form("B34_DECISION", "factors", "B2"), draft_id=stored["draft_id"], expected_draft_revision=1)
    use = edit["references"][0]
    use["target"]["kind"] = "RULE"
    use["necessity"] = "OPTIONAL"
    api.post("save", edit, "silent", 422)
    use["ref_id"] = "r2"
    edit["content"]["sections"]["factors"][1]["segments"][1]["ref_id"] = "r2"
    api.post("save", dict(edit, removed_ref_ids=["r1"]), "explicit")


def test_imported_snapshot_stays_readonly_and_hides_unauthorized_target(api):
    definition = Form.model_validate(form()).compile()
    row = snapshot("B3.1", "legacy", 1, fingerprint("B3.1", definition), definition)
    detail = api.service._legacy("bob", row, "B31_EXPERIENCE", dict(allowed_actions=["read"]))
    assert detail["readonly_reason"] == "NO_EDIT_PROJECTION" and "urn:business" not in str(detail)
    assert detail["references"] == [dict(ref_id="legacy-0", position="insights", redacted=True)]
