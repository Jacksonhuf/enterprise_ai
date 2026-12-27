"""P3-1 regression under P3-2 selection rules exercises the mounted B2.1 provider with isolated professional and draft stores."""

from base64 import b64encode
import json
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient
import pytest

from backend.tests.contract.test_p1_draft_mysql import storage
from backend.tests.contract.test_p2_b1_workbench import api, call, revision
from backend.tests.contract.test_p2_b1_browser import PREFIX, SC, SUPPLY, load_package
from backend.tests.contract.test_p2_b1_references import activate, document, ref
from backend.tests.contract.test_so1002_publication import ProfessionalStore
from cognitive_platform import abc_provider
from cognitive_platform.composition import TrustedHttpRuntime, compose_api
from cognitive_platform.domains.a_assets.a123_model import AssetKind, ProfessionalRef, Responsibility, SubjectRef
from cognitive_platform.domains.a_assets.a6_model import ProfessionalVersion
from cognitive_platform.domains.a_assets.be11_professional import B2Approval
from cognitive_platform.domains.b_cognition.b2_model import B1Reference, Key, Snapshot, Term, fingerprint


ROOT = "/api/b2/workbench/terms/"
BASIC = dict(kind="B2_TERM", domain="facilities", name_source={"kind": "OBJECT"})


@pytest.fixture
def basic(api):
    key = load_package(api, PREFIX + 'ex:Rate a owl:Class ; rdfs:label "房间使用率"@zh . '
                       'ex:Utilization a owl:Class ; rdfs:label "利用率"@zh .', domain="facilities")
    activate(api, key)
    return dict(BASIC, subject=ref(key, "urn:test:Rate"))


@pytest.fixture
def terms(api, storage, monkeypatch):
    def search_index(self, stored_id, iri):
        return tuple(r for r in self.browse(stored_id)["entities"] if iri is None or r["iri"] == iri)

    monkeypatch.setattr(type(api.host.b1), "search_index", search_index, raising=False)
    class Versions(ProfessionalStore):
        def append(self, row):
            versions[row.key, row.revision] = row
            super().append(row)

        def get(self, key, revision=None, *, lock=False):
            return versions.get((key, revision)) if revision else self.rows.get(key)

    versions = {}
    store = Versions(lambda row: row.key)
    deps = abc_provider.TermWorkbenchDependencies(lambda: storage, api.scene.tenant.get,
                                                  lambda _, owner: "user-" + owner, api.events.append)
    reviews = SimpleNamespace(read_approval=lambda _, target: B2Approval(target, 1, "isolated"))
    runtime = TrustedHttpRuntime(lambda _: None, lambda token: token if token in api.scene.tenant else None)

    built = []

    def build():
        with patch.object(abc_provider, "B2Repository", return_value=store):
            providers = api.host.build(b2=abc_provider.B2Dependencies(lambda: None, reviews),
                                       term_workbench=deps, reviewer_verifier=api.verifier,
                                       responsibility_directory=SimpleNamespace(eligible=lambda *_: True),
                                       **api.scene.providers)
        built.append(providers)
        return compose_api(providers, runtime)

    with TestClient(build()) as client:
        yield SimpleNamespace(client=client, build=build, providers=built[0], store=store,
                              scene=api.scene, reviews=reviews)


def post(terms, op, data, key=None, user="alice", status=200):
    headers = {"Authorization": "Bearer " + user}
    if key:
        headers["Idempotency-Key"] = key
    response = terms.client.post(ROOT + op, json=data, headers=headers)
    assert response.status_code == status, response.text
    assert response.headers["cache-control"] == "no-store"
    return response.json()


def test_selected_fields_shared_edit_reopen_and_replay(terms, basic):
    saved = post(terms, "save", basic, "one")
    assert saved["display_status"] == "PENDING" and not saved["issues"]
    assert saved == post(terms, "save", basic, "one")
    assert saved["allowed_actions"] == ["read", "save", "publish"]
    draft = dict(draft_id=saved["draft_id"])
    post(terms, "read", draft, user="other", status=404)
    post(terms, "save", basic, "two", user="bob", status=422)
    edit = dict(basic, **revision(saved), definition="  统计期内房间的使用比例。 ", aliases=[" 利用率 ", "Room use"])
    post(terms, "save", edit, "bob", user="bob", status=422)
    terms.scene.blocked.add(("alice", "b2.check_conflicts"))
    next_save = post(terms, "save", edit, "alice")
    terms.scene.blocked.clear()
    assert not next_save["issues"] and next_save["check_status"] == "DENIED"
    post(terms, "save", edit, "stale", status=409)
    post(terms, "save", dict(edit, domain="finance"), "cross", status=400)
    with TestClient(terms.build()) as client:
        view = post(SimpleNamespace(client=client), "read", draft)
    assert view["owner_display"] == "user-alice" and view["editor_display"] == "user-alice"
    assert view["aliases"] == ["利用率", "Room use"] and view["definition"] == edit["definition"].strip()
    assert not terms.store.rows and len(terms.scene.store.assets) == 1
    assert post(terms, "drafts", dict(domain="facilities", query="ROOM"))["total"] == 1
    assert post(terms, "drafts", dict(domain="facilities", query="统计期内"))["total"] == 0
    assert not post(terms, "drafts", dict(domain="facilities"), user="bob")["can_create"]
    post(terms, "save", dict(basic, **revision(next_save), aliases=[]), "remove")
    assert post(terms, "read", draft)["aliases"] == []


def seed(terms, uid, name, aliases=(), domain="facilities", references=(), definition="正式定义"):
    term = Term(name=name, definition=definition, aliases=aliases, domain=domain, references=references)
    row = Snapshot(Key(kind="TERM", object_id=uid), 1, fingerprint(term), term)
    terms.store.append(row)
    return row


def test_authorized_conflict_matrix_before_definition(terms, basic):
    seed(terms, "one", "Weekly rate", ("房间使用率",))
    seed(terms, "two", "房间使用率", domain="support")
    seed(terms, "three", "占用率", ("Room use",), "support")
    seed(terms, "hidden", "Room use")
    policy = terms.scene.providers["policy_provider"]
    grant = policy.grant.side_effect
    policy.grant.side_effect = lambda actor, req: (
        None if any("hidden" in scope for scope in req.scope) else grant(actor, req))
    request = dict(basic, aliases=["ROOM USE"])
    matches = post(terms, "conflicts", request)["conflicts"]
    assert {item["object_id"] for item in matches} == {"one", "two"}
    assert "hidden" not in str(matches)
    saved = post(terms, "save", request, "one")
    assert saved["check_status"] == "CHECKED" and matches == saved["conflicts"]
    post(terms, "conflicts", request, user="bob", status=422)
    post(terms, "save", dict(request, confirm_conflicts=True), "forged", status=400)


def test_required_class_binding_and_restricted_edit(terms, api):
    key = load_package(api, PREFIX + 'ex:Room a owl:Class ; rdfs:label "房间"@zh .', domain="facilities")
    activate(api, key)
    subject = ref(key, "urn:test:Room")
    data = dict(BASIC, subject=subject, definition="统计期内使用比例")
    saved = post(terms, "save", data, "room")
    draft = dict(draft_id=saved["draft_id"])
    assert post(terms, "read", draft)["subject"] == subject
    assert post(terms, "read", draft)["subject_name"] == "房间"
    limited = post(terms, "read", draft, user="bob")
    assert limited["subject_redacted"] and "urn:test" not in str(limited) and "subject_name" not in limited
    edit = dict(data, **revision(saved), aliases=["比例"])
    post(terms, "save", edit, "edit", user="bob", status=422)
    assert post(terms, "read", draft)["subject"] == subject
    wrong = post(terms, "save", dict(data, subject=dict(subject, digest="0"*64)), "wrong", status=422)
    assert wrong["error"]["issues"][0]["path"] == "subject"
    post(terms, "save", dict(data, subject=dict(subject, iri="urn:test:Other")), "absent", status=422)
    post(terms, "save", dict(data, **revision(saved), clear_subject=True), "clear", status=400)
    assert "subject" in post(terms, "read", draft)


def formal_base(terms, row):
    service = terms.providers
    ref = ProfessionalRef(AssetKind.B2_TERM, row.key.object_id)
    owner = Responsibility(SubjectRef("USER", "steward"))
    asset_id = service.assets.register_asset("alice", ref, responsibility=owner)
    service.resolve_effective.__self__.activate(
        "alice", asset_id, ProfessionalVersion(ref, str(row.revision)), expected_revision=0, reason="fixture")
    return dict(asset_id=asset_id, revision=row.revision, digest=row.digest, lifecycle_revision=1)


def test_exact_formal_edit_preserves_owner_and_excludes_self(terms, basic):
    term = seed(terms, "current", "房间使用率", ("Room use",))
    base = formal_base(terms, term)
    view = post(terms, "read", base)
    assert view["display_status"] == "EFFECTIVE" and view["aliases"] == ["Room use"]
    post(terms, "read", dict(base, digest="0"*64), status=409)
    post(terms, "save", dict(basic, base=dict(base, lifecycle_revision=2)), "stale", status=409)
    assert not post(terms, "conflicts", dict(basic, base=base))["conflicts"]
    terms.scene.blocked.add(("alice", "draft.revise"))
    post(terms, "save", dict(basic, base=base), "start", status=403)
    terms.scene.blocked.clear()
    data = dict(basic, base=base, definition="修正统计范围")
    saved = post(terms, "save", data, "start")
    assert not saved["conflicts"] and post(terms, "save", data, "start") == saved
    draft = post(terms, "read", dict(draft_id=saved["draft_id"]))
    assert draft["base"] == base and draft["owner_display"] == "user-steward"
    assert draft["aliases"] == ["Room use"] and draft["definition"] == data["definition"]
    post(terms, "save", data, "parallel", status=409)
    assert view["allowed_actions"] == ["read", "revise"]
    assert post(terms, "read", base) == dict(view, allowed_actions=["read"])
    assert terms.store.get(term.key) == term


def test_single_picker_cannot_drop_existing_multiple_links(terms, basic, storage):
    key = dict(domain="archive", model="prior", version="v1", digest="1"*64)
    links = tuple(B1Reference(**ref(key, "urn:hidden:" + name)) for name in ("A", "B"))
    base = formal_base(terms, seed(terms, "current", "房间使用率", references=links))
    saved = post(terms, "save", dict(basic, base=base, aliases=["Other"]), "start")
    view = post(terms, "read", dict(draft_id=saved["draft_id"]))
    assert view["has_preserved_references"] and "urn:hidden" not in str(view)
    post(terms, "save", dict(basic, **revision(saved), clear_subject=True), "clear", status=400)
    stored, = storage.db.execute("SELECT document_json FROM b_workbench_draft WHERE draft_id = ?",
                                 (saved["draft_id"],)).fetchone()
    assert [json.loads(r["target"]) for r in json.loads(stored)["references"] if r["position"] == "related"] == [r.model_dump() for r in links]


@pytest.mark.parametrize("extra,path", [
    (dict(aliases=["房间使用率 "]), "aliases.0"),
    (dict(aliases=["Straße", "STRASSE"]), "aliases.1"),
    (dict(aliases=["  "]), "aliases.0"),
    (dict(aliases=["a"*161]), "aliases.0"),
    (dict(aliases=["alias"+str(i) for i in range(33)]), "aliases"),
    (dict(aliases=["authorization: private"]), "aliases.0"),
    (dict(aliases="one,two"), "aliases"),
    (dict(name="  "), "name"),
    (dict(definition="x"*2001), "definition"),
    (dict(definition="password=private"), "definition"),
    (dict(subject=None), "request"),
])
def test_invalid_inputs_return_field_without_content(terms, basic, extra, path):
    error = post(terms, "save", basic | extra, "bad", status=400)["error"]
    assert error["issues"][0]["path"] == path and "private" not in str(error)
    assert post(terms, "drafts", dict(domain="facilities"))["total"] == 0


def test_limit_partial_rename_and_isolated_routes(terms, basic, api):
    aliases = ["alias"+str(i) for i in range(32)]
    saved = post(terms, "save", dict(basic, aliases=aliases, definition="x"*2000), "limit")
    post(terms, "save", dict(basic, **revision(saved), name="alias31"), "rename", status=400)
    post(terms, "save", dict(basic, aliases=[]), "limit", status=409)
    post(terms, "save", basic, status=400)
    post(terms, "read", dict(draft_id=saved["draft_id"]), user="expired", status=401)
    assert api.client.post(ROOT+"save", json=basic).status_code == 404
    assert terms.client.post(ROOT+"publish", json=revision(saved)).status_code == 401


def test_revoked_class_blocks_save_without_leaking_on_reopen(terms, api):
    key = load_package(api, PREFIX + 'ex:Room a owl:Class ; rdfs:label "房间" .', domain="buildings")
    opened = activate(api, key)
    data = dict(BASIC, subject=ref(key, "urn:test:Room"))
    saved = post(terms, "save", data, "room")
    draft = dict(draft_id=saved["draft_id"])
    next_key = load_package(api, PREFIX + "ex:Room a owl:Class .", domain="buildings", version="2")
    activate(api, next_key, asset_id=opened["selector"]["asset_id"], expected_lifecycle_revision=1)
    masked = post(terms, "read", draft)
    assert masked["subject_redacted"] and "urn:test" not in str(masked)
    entry, = post(terms, "drafts", dict(domain=data["domain"]))["items"]
    assert entry["name"] is None and entry["name_source_redacted"] and "publish" not in entry["allowed_actions"]
    assert post(terms, "drafts", dict(domain=data["domain"], query="房间"))["total"] == 0
    post(terms, "save", dict(data, **revision(saved)), "stale", status=422)
    post(terms, "save", dict(BASIC, **revision(saved), definition="只修改正文"), "text", status=400)
    assert post(terms, "read", draft)["subject_redacted"]


def test_supply_chain_seed_round_trip_in_isolation(terms, api):
    manifest = document("manifest")["ontology"]
    key = {k: manifest[k] for k in ("domain", "model", "version")}
    member = dict(name=SUPPLY.name, content_base64=b64encode(SUPPLY.read_bytes()).decode())
    key["digest"] = call(api, "import", dict(key, name=key["domain"], members=[member]))["digest"]
    activate(api, key)
    seeds = [a for a in document("knowledge/seeds")["assets"] if a["category"] == "B2.1"]
    for row in seeds:
        subject = B1Reference(**ref(key, SC + row["semantic"]))
        entry = seed(terms, row["id"], row["name"], tuple(row["aliases"]), key["domain"], (subject,),
                     definition=row["definition"])
        base = formal_base(terms, entry)
        read = post(terms, "read", base)
        assert read["definition"] == row["definition"] and read["aliases"] == row["aliases"]
        assert read["name"] == row["name"] and "name_source" not in read
        assert read["subject"] == subject.model_dump()
    result = post(terms, "search", dict(domain=key["domain"], limit=3))
    assert result["total"] == len(seeds) == 11 and len(result["items"]) == 3
    assert not post(terms, "drafts", dict(domain=key["domain"]))["total"]
    choices = post(terms, "name-candidates", dict(domain=key["domain"], subject=ref(key, SC + "Inventory")))
    assert "库位" in {r["display_name"] for r in choices["items"]}
    assert "inventory_on_hand" not in str(choices)


def test_advisory_check_outage_and_retry_do_not_rewrite_draft(terms, basic, monkeypatch):
    def unavailable(*args):
        raise TimeoutError()

    with monkeypatch.context() as scoped:
        scoped.setattr(terms.store, "current", unavailable)
        saved = post(terms, "save", basic, "retry")
        assert saved["check_status"] == "UNAVAILABLE" and "conflicts" not in saved
        post(terms, "conflicts", basic, status=503)
    retried = post(terms, "save", basic, "retry")
    assert retried["draft_id"] == saved["draft_id"] and retried["draft_revision"] == 1
    assert retried["check_status"] == "CHECKED"
    post(terms, "save", dict(basic, **revision(saved), aliases=["New alias"]), "update")
    assert post(terms, "save", basic, "retry")["check_status"] == "STALE"
    assert post(terms, "drafts", dict(domain=basic["domain"]))["total"] == 1


def test_visible_alias_conflicts_and_wrong_cross_domain_classification(terms, basic):
    seed(terms, "same", "房间使用率")
    seed(terms, "shared", "房间占用", ("利用率",))
    seed(terms, "other", "楼宇使用率", ("利用率",), domain="buildings")
    matches = post(terms, "conflicts", dict(basic, aliases=["利用率"]))["conflicts"]
    assert {m["object_id"]: m["reason"] for m in matches} == {"same": "SAME_NAME", "shared": "ALIAS"}
    assert next(m for m in matches if m["object_id"] == "shared")["matched"] == ["利用率"]
    result = post(terms, "conflicts", dict(basic, subject=dict(basic["subject"], iri="urn:test:Utilization")))["conflicts"]
    assert [m["object_id"] for m in result] == ["shared"]
