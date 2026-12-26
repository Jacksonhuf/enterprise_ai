"""Provider-side workbench HTTP contract. No network or real database required."""

from dataclasses import replace
import json
from pathlib import Path
from types import SimpleNamespace

from fastapi.testclient import TestClient
import pytest

from backend.tests.contract.test_p1_draft_mysql import storage
from backend.tests.contract.test_p1_workbench import make_scene
from backend.tests.fixtures.int02_provider import OfflineScene
from cognitive_platform.abc_provider import WorkbenchDependencies
from cognitive_platform.composition import TrustedHttpRuntime, compose_api
from cognitive_platform.domains.b_cognition.b1_model import Model, Version
from cognitive_platform.domains.b_cognition.draft_mysql import MySQLRepository

ROOT = Path(__file__).resolve().parents[5] / "docs/07-optimization/asset-workbench"
CASES = {c["id"]: c for c in json.loads((ROOT / "workbench-cases.json").read_text(encoding="utf-8"))["cases"]}
SPEC = json.loads((ROOT / "workbench.openapi.json").read_text(encoding="utf-8"))
PREFIX = "/api/workbench/v1"
PATHS = {v["post"]["operationId"]: k for k, v in SPEC["paths"].items()}
KIND = "B31_EXPERIENCE"
PROFILE = {"X-Workbench-Profile": "0.14.1"}
SEARCH = {"domain_id": "finance", "kind": KIND}


@pytest.fixture
def api(storage, monkeypatch):
    scene = make_scene()
    host = OfflineScene()
    events = []
    instance = Version(Model("finance", "expense"), "v1")
    deps = WorkbenchDependencies(connect=lambda: storage, tenant_for=scene.tenant.get,
                                 packages=lambda evidence, domain: ((instance, "b" * 64),),
                                 owner_display=lambda evidence, owner: "业务员-" + owner,
                                 professional=scene.prof, audit=events.append)
    runtime = TrustedHttpRuntime(lambda _: None, lambda token: token if token in scene.tenant else None)
    entities = [
        dict(iri="urn:finance:Expense", kinds=["CLASS"], labels=[("报销申请", "", "")],
             external_placeholder=False, domains=[], ranges=[], superclasses=[]),
        dict(iri="urn:finance:Expense.period", kinds=["DATATYPE_PROPERTY"], labels=[("归属期间", "", "")],
             external_placeholder=False, domains=["urn:finance:Expense"], ranges=[], superclasses=[]),
    ]

    def index(self, evidence, key, digest, *, iri=None):
        assert key == instance and digest == "b" * 64
        return [e for e in entities if not iri or e["iri"] == iri]

    monkeypatch.setattr("cognitive_platform.domains.b_cognition.b1_service.B1Service.read_search_index", index)
    monkeypatch.setattr("cognitive_platform.abc_provider.LifecycleService", lambda *a, **kw: scene.lifecycle)
    monkeypatch.setattr("cognitive_platform.abc_provider.AssetService", lambda *a, **kw: scene.assets)
    scene.prof.validate_activation = lambda *args: None

    def build(bindings=deps, http=runtime):
        providers = host.build(workbench=bindings, cursor_key=b"x" * 32, **scene.providers)
        return compose_api(providers, http)

    with TestClient(build()) as client:
        yield SimpleNamespace(client=client, build=build, scene=scene, events=events, deps=deps)


def post(api, op, body, *, user="alice", key=None, profile=False, rid="attempt"):
    headers = {"X-Request-ID": rid}
    if profile:
        headers.update(PROFILE)
    if user:
        headers["Authorization"] = "Bearer " + user
    if key:
        headers["Idempotency-Key"] = key
    response = api.client.post(PREFIX + PATHS.get(op, op), headers=headers, json=body)
    assert response.headers["cache-control"] == "no-store"
    return response


def sample(api, n, uid=None, user="alice"):
    c = CASES[f"W{n:02d}"]
    body = dict(c["request"])
    if isinstance(uid, dict):
        body = uid
    elif uid:
        body["draft_id"] = uid
    r = post(api, c["op"], body, user=user, rid=c["id"], key=c["headers"].get("Idempotency-Key"))
    assert r.status_code == c["status"], (n, r.text)
    row = r.json()
    if not r.is_success:
        assert row["error"]["code"] == c["response"]["error"]["code"]
    elif "issues" in row:
        assert {i["path"] for i in row["issues"]} == {i["path"] for i in c["response"]["issues"]}
    return row


def test_legacy_round_trip(api):
    assert sample(api, 1)["total"] == 0
    assert sample(api, 28) == CASES["W28"]["response"]
    assert sample(api, 2) == CASES["W02"]["response"]
    created = sample(api, 3)
    assert created["allowed_actions"] == ["read", "save"]
    uid = created["draft_id"]
    assert sample(api, 4, uid)["content"] == CASES["W03"]["request"]["content"]
    saved = sample(api, 5, uid)
    assert saved == sample(api, 6, uid)
    assert saved["request_id"] == "W05"
    sample(api, 7, uid)
    sample(api, 8, uid)
    with TestClient(api.build()) as second:
        prior, api.client = api.client, second
        detail = sample(api, 9, uid)
        api.client = prior
    assert detail["content"] == CASES["W05"]["request"]["content"]
    assert detail["references"] == CASES["W05"]["request"]["references"]
    assert detail["owner_display"] == "业务员-alice"
    assert api.events and "urn:finance" not in str(api.events)


def test_shared_access_and_errors(api):
    uid = sample(api, 29)["draft_id"]
    assert sample(api, 30, uid, "bob")["content"] == CASES["W30"]["response"]["content"]
    assert sample(api, 31, uid, "bob")["draft_revision"] == 2
    assert sample(api, 32, uid)["owner_display"] == "业务员-alice"
    sample(api, 33, uid, "bob")
    sample(api, 34, uid, "other")
    sample(api, 35, uid, None)
    sample(api, 36)
    sample(api, 11, user="bob")
    sample(api, 13, uid, "other")
    sample(api, 14, uid, "revoked")
    sample(api, 15, user=None)
    for n in (16, 17, 18):
        sample(api, n)
    assert post(api, "wbSearch", SEARCH, user="other").json()["total"] == 0


def test_reference_recheck_and_shared_edit(api):
    uid = sample(api, 3)["draft_id"]
    sample(api, 5, uid)
    assert sample(api, 21, user="bob")["items"] == []
    assert sample(api, 22, uid, "bob")["references"] == CASES["W22"]["response"]["references"]
    sample(api, 38, uid, "bob")
    assert sample(api, 37, uid, "bob")["draft_revision"] == 3
    read = post(api, "wbSelector", {"draft_id": uid}).json()
    assert read["references"] == CASES["W03"]["request"]["references"]
    assert read["owner_display"] == "业务员-alice"
    api.scene.blocked.add(("alice", "draft.reference"))
    masked = post(api, "wbSelector", {"draft_id": uid})
    assert "urn:finance" not in masked.text and "核对申请归属期间" not in masked.text
    assert publish(api, uid, 3).json()["error"]["code"] == "UNRESOLVED_REFERENCE"


def test_save_lost_reply_then_replay(api, storage):
    uid = sample(api, 3)["draft_id"]
    sample(api, 5, uid)
    storage.lose_commit = True
    sample(api, 19, uid)
    data = dict(CASES["W19"]["request"], draft_id=uid)
    replay = post(api, "wbSave", data, key="save-03")
    assert replay.json()["draft_revision"] == 3 and replay.json()["request_id"] == "W19"
    assert replay.headers["x-request-id"] == "attempt"
    api.scene.blocked.add(("alice", "draft.save"))
    assert post(api, "wbSave", data, key="save-03").status_code == 403


def publish(api, uid, revision, key="activate", *, user="alice", profile=True):
    return post(api, "/drafts/publish", dict(draft_id=uid, expected_draft_revision=revision),
                user=user, key=key, profile=profile)


def test_publish_requires_opt_in_permission_and_complete_body(api):
    uid = sample(api, 29)["draft_id"]
    assert publish(api, uid, 1, profile=False).status_code == 400
    assert publish(api, uid, 1, user="bob").status_code == 403
    assert publish(api, uid, 2).status_code == 409
    failure = publish(api, uid, 1).json()["error"]
    assert failure["code"] == "INCOMPLETE_DEFINITION"
    assert failure["issues"] == CASES["W29"]["response"]["issues"]
    assert not api.scene.store.assets
    assert "publish" in post(api, "wbSearch", SEARCH, profile=True).json()["items"][0]["allowed_actions"]
    view = post(api, "wbSearch", SEARCH, user="bob", profile=True).json()
    assert not view["can_create"] and view["items"][0]["allowed_actions"] == ["read", "save"]


def test_publish_edit_and_supersede(api, monkeypatch):
    content = CASES["W24"]["response"]["content"]
    data = dict(SEARCH, name="差旅核对经验", content=content)
    created = post(api, "wbCreate", data, profile=True, key="new").json()
    assert created["allowed_actions"] == ["read", "save", "publish"]
    uid = created["draft_id"]
    first = publish(api, uid, 1)
    assert first.status_code == 200, first.text
    assert first.json() == publish(api, uid, 1).json()
    assert post(api, "wbCreate", data, profile=True, key="new").json() == created
    assert publish(api, uid, 2).status_code == 409
    api.scene.blocked.add(("alice", "draft.publish"))
    assert publish(api, uid, 1).status_code == 403
    api.scene.blocked.clear()
    base = first.json()["selector"]
    assert base["revision"] == 1
    assert post(api, "wbSelector", {"draft_id": uid}).status_code == 404
    for wrong in (dict(object_id="forged"), dict(digest="0"*64)):
        assert post(api, "wbSelector", base | wrong).status_code == 404
    assert sample(api, 24, base)["row"]["allowed_actions"] == ["read", "revise"]
    edit = dict(SEARCH, name=data["name"], base=base)
    next_id = post(api, "wbCreate", edit, key="edit").json()["draft_id"]
    assert post(api, "wbCreate", edit, key="edit").json()["draft_id"] == next_id
    assert post(api, "wbCreate", edit, key="second").status_code == 409
    saved = post(api, "wbSave", dict(data, references=[], draft_id=next_id, expected_draft_revision=1),
                 key="save", user="bob")
    assert saved.json()["draft_revision"] == 2
    draft = sample(api, 25, next_id)
    assert draft["base"] == base and draft["content"] == content
    another = sample(api, 3)["draft_id"]
    sample(api, 5, another)
    api.scene.tenant["colleague"] = "one"
    api.scene.blocked.add(("colleague", "draft.create"))
    assert sample(api, 27, another, "colleague")["draft_revision"] == 3
    rows = sample(api, 10, user="colleague")
    assert rows["total"] == 3 and not rows["can_create"]
    assert sample(api, 12, user="bob")["total"] == 2
    assert sample(api, 20)["total"] == 2
    api.scene.prof.approved = False
    assert publish(api, next_id, 2).json()["error"]["code"] == "APPROVAL_REQUIRED"
    assert post(api, "wbSelector", base).json()["row"]["display_status"] == "EFFECTIVE"
    api.scene.prof.approved = True
    second = publish(api, next_id, 2)
    assert second.json()["lifecycle_revision"] == 2
    assert second.json()["selector"]["revision"] == 2
    assert sample(api, 26)["items"][0]["selector"] == base
    assert post(api, "wbSelector", base).json()["row"]["display_status"] == "INACTIVE"
    monkeypatch.setattr(api.scene.lifecycle, "get_lifecycle", lambda *args: None)
    sample(api, 23)


def test_cursor_and_strict_projection(api):
    sample(api, 3)
    sample(api, 29)
    data = dict(SEARCH, limit=1)
    first = post(api, "wbSearch", data).json()
    page = dict(data, cursor=first["next_cursor"])
    second = post(api, "wbSearch", page).json()
    assert second["next_cursor"] is None and first["items"] != second["items"]
    assert post(api, "wbSearch", page, user="bob").status_code == 409
    assert post(api, "wbSearch", page, profile=True).status_code == 409
    assert post(api, "wbSearch", dict(page, query="新")).status_code == 409
    for wrong in (dict(tenant="one"), dict(limit=True), dict(query=None), dict(kind="B2_METRIC")):
        assert post(api, "wbSearch", SEARCH | wrong).status_code == 400
    assert post(api, "wbCreate", dict(SEARCH, name="名称")).status_code == 400
    assert post(api, "wbSearch", SEARCH, user=None).status_code == 401
    assert post(api, "wbSearch", SEARCH, user="revoked").status_code == 401
    for header in ("Authorization", "X-Request-ID", "X-Workbench-Profile"):
        headers = [("Authorization", "Bearer alice"), (header, "a"), (header, "b")]
        assert api.client.post(PREFIX + PATHS["wbSearch"], headers=headers, json=data).status_code in (400, 401)
    raw = '{"domain_id":"finance","domain_id":"other","kind":"B31_EXPERIENCE"}'
    result = api.client.post(PREFIX + PATHS["wbSearch"], content=raw,
                             headers={"Content-Type": "application/json", "Authorization": "Bearer alice"})
    assert result.status_code == 400


def test_default_no_workbench():
    host = OfflineScene()
    runtime = TrustedHttpRuntime(lambda _: None, lambda _: None)
    assert not any(p.startswith(PREFIX) for p in compose_api(host.build(), runtime).openapi()["paths"])


def test_failed_host_or_audit_does_not_disclose_inputs(api):
    def unavailable(_):
        raise RuntimeError("private host error")

    runtime = TrustedHttpRuntime(lambda _: None, unavailable)
    with TestClient(api.build(http=runtime)) as client:
        response = post(SimpleNamespace(client=client), "wbSearch", SEARCH)
        assert response.status_code == 503 and "private" not in response.text
    data = dict(SEARCH, name="audit")
    with TestClient(api.build(replace(api.deps, audit=unavailable))) as client:
        response = post(SimpleNamespace(client=client), "wbCreate", data, key="audit", rid="initial")
        assert response.json()["error"]["code"] == "COMMIT_UNKNOWN"
    assert post(api, "wbCreate", data, key="audit").json()["request_id"] == "initial"
    assert post(api, "wbSearch", SEARCH).json()["total"] == 1


def test_strict_headers_body_limit_and_exact_targets(api):
    headers = {"Authorization": "Bearer alice", "X-Workbench-Profile": "unknown"}
    path = PREFIX + PATHS["wbSearch"]
    assert api.client.post(path, json=SEARCH, headers=headers).status_code == 400
    headers = {"Authorization": "Bearer alice", "Content-Type": "application/json"}
    assert api.client.post(path, content=b"x" * (3 * 1024 * 1024 + 1), headers=headers).status_code == 413
    data = CASES["W03"]["request"]
    ref = data["references"][0]
    for change in (dict(position="sources"), dict(target=dict(ref["target"], digest="c" * 64)),
                   dict(target=dict(ref["target"], annotation_revision=1)), dict(position="background")):
        response = post(api, "wbCreate", dict(data, references=[ref | change]), key="invalid")
        assert response.status_code == (400 if change.get("position") == "sources" else 422)
    assert post(api, "wbSearch", SEARCH).json()["total"] == 0


def test_other_asset_kinds_are_inaccessible(api, storage):
    drafts = api.scene.reopen(MySQLRepository(lambda: storage)).drafts
    created = drafts.create("alice", "other kind", "finance", "B2_TERM", key="outside", content="term")
    assert post(api, "wbSearch", SEARCH).json()["total"] == 0
    assert post(api, "wbSelector", {"draft_id": created.id}).status_code == 404
    data = dict(CASES["W05"]["request"], draft_id=created.id)
    assert post(api, "wbSave", data, key="save").status_code == 404
    assert publish(api, created.id, 1).status_code == 404
    assert drafts.read("alice", created.id).content == "term"
