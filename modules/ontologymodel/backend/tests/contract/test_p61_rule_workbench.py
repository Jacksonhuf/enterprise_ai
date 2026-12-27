"""P6-1: ABC HTTP, real RDF models and isolated SQL drafts. No business queries."""

from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient
import pytest

from backend.tests.contract.test_p1_draft_mysql import storage
from backend.tests.contract.test_p2_b1_workbench import api
from backend.tests.contract.test_p2_b1_browser import SC, load_package
from backend.tests.contract.test_p2_b1_references import TTL, activate, field, ref
from backend.tests.contract.test_p51_metric_workbench import books, metrics, supply
from cognitive_platform import abc_provider as abc
from cognitive_platform.composition import TrustedHttpRuntime, compose_api
from cognitive_platform.domains.a_assets.a123_model import AssetKind, ProfessionalRef, Responsibility, SubjectRef
from cognitive_platform.domains.a_assets.a6_model import ProfessionalVersion
from cognitive_platform.domains.a_assets.be11_professional import B2Approval
from cognitive_platform.domains.b_cognition import b2_model as b


ROOT = "/api/b2/workbench/rules/"
MIN = dict(kind="B2_RULE", name="条件", domain="orders")


@pytest.fixture
def rules(api, storage, metrics, monkeypatch):
    def search_index(self, stored_id, iri):
        return tuple(r for r in self.browse(stored_id)["entities"] if iri is None or r["iri"] == iri)

    monkeypatch.setattr(type(api.host.b1), "search_index", search_index, raising=False)

    def verify(token):
        if token == "direct":
            return "alice"
        return "m:" + token if token in api.scene.tenant else None

    deps = abc.ModelWorkbenchDependencies(lambda: storage, lambda token: api.scene.tenant.get(token[2:]),
                                          lambda _, owner: owner, api.events.append)
    reviews = SimpleNamespace(read_approval=lambda _, target: B2Approval(target, 1, "fixture"))

    def build():
        with patch.object(abc, "B2Repository", return_value=metrics.store):
            providers = api.host.build(model_workbench=deps, rule_workbench=True,
                                       b2=abc.B2Dependencies(lambda: None, reviews),
                                       reviewer_verifier=api.verifier,
                                       responsibility_directory=SimpleNamespace(eligible=lambda *_: True),
                                       **api.scene.providers)
        return compose_api(providers, TrustedHttpRuntime(lambda _: None, verify))

    with TestClient(build()) as client:
        yield SimpleNamespace(client=client, build=build, store=metrics.store, providers=metrics.providers,
                              blocked=api.scene.blocked)


def post(host, path, data, key=None, status=200, user="alice"):
    headers = {"Authorization": "Bearer " + user}
    if key:
        headers["Idempotency-Key"] = key
    response = host.client.post(ROOT + path, json=data, headers=headers)
    assert response.status_code == status, response.text
    assert response.headers["cache-control"] == "no-store"
    return response.json()


def reopen(host, saved, user="alice"):
    with TestClient(host.build()) as client:
        return post(SimpleNamespace(client=client), "read", dict(draft_id=saved["draft_id"]), user=user)


def register(host, name, definition):
    row = b.Snapshot(b.Key(kind=definition.kind, object_id=name), 1, b.fingerprint(definition), definition)
    host.store.append(row)
    key = ProfessionalRef(AssetKind["B2_" + definition.kind], name)
    asset = host.providers.assets.register_asset("alice", key, responsibility=Responsibility(SubjectRef("USER", "alice")))
    host.providers.resolve_effective.__self__.activate(
        "alice", asset, ProfessionalVersion(key, "1"), expected_revision=0, reason="fixture")
    return dict(source="B2", kind=definition.kind, object_id=name, revision=1, digest=row.digest), dict(
        asset_id=asset, revision=1, lifecycle_revision=1, digest=row.digest)


def clause(subject, test, **extra):
    return dict(MIN, domain=subject["domain"], subject=subject, constraint="HARD",
                groups=[dict(id="C1", name="比较", test=test, **extra)], combination=dict(op="GROUP", id="C1"))


def price_rule(books):
    key = {k: books["subject"][k] for k in ("domain", "model", "version", "digest")}
    test = dict(op="GT", left=dict(source="FIELD", field=field(key, "price")),
                right=dict(source="VALUE", datatype="decimal", scale=2, value="12.00"))
    return clause(books["subject"], test)


def test_shared_save_retry_reopen_and_isolation(rules, metrics):
    saved = post(rules, "save", MIN, "new")
    assert saved == post(rules, "save", MIN, "new")
    assert saved["allowed_actions"] == ["read", "save"] and saved["check_status"] == "INCOMPLETE"
    key = dict(draft_id=saved["draft_id"])
    edit = dict(MIN, **key, expected_draft_revision=1, definition="备注", source_note="制度")
    result = post(rules, "save", edit, "change", user="bob")
    assert result["draft_revision"] == 2
    view = reopen(rules, saved)
    assert view["form"]["source_note"] == "制度" and view["display_status"] == "PENDING"
    assert post(rules, "drafts", dict(domain="orders", query="条件"))["total"] == 1
    post(rules, "save", edit, "stale", 409)
    post(rules, "save", dict(MIN, name="不同"), "new", 409)
    post(rules, "read", key, status=404, user="other")
    post(rules, "save", MIN, status=400)
    post(rules, "check", MIN, status=401, user="anonymous")
    post(rules, "save", MIN, "direct", 401, user="direct")
    assert metrics.client.post(ROOT + "check", json=MIN).status_code == 404
    assert rules.client.post(ROOT + "publish", json=key).status_code == 404
    rules.blocked.add(("workbench", "draft.create"))
    post(rules, "save", MIN, "denied", 403)


def test_price_rule_and_revoked_reference(rules, books):
    form = price_rule(books)
    saved = post(rules, "save", form, "book")
    assert saved["check_status"] == "STATIC_PASSED" and not saved["executable"]
    key = dict(draft_id=saved["draft_id"])
    view = post(rules, "read", key)
    assert view["form"]["groups"][0]["test"]["right"]["value"] == "12.00"
    rules.blocked.add(("workbench", "draft.reference"))
    hidden = post(rules, "read", key)
    assert hidden["redacted"] and hidden["allowed_actions"] == ["read"]
    assert "urn:test" not in str(hidden)
    post(rules, "save", dict(MIN, **key, expected_draft_revision=1), "replace", 422)


def metric(host, subject, name):
    return register(host, name, b.Metric(
        name=name, domain=subject["domain"], definition="数量", population="同范围", time_basis="需求日",
        conditions="范围", unit="EA", formula="净量", references=(b.B1Reference(**subject),),
        calculation=b.QuantityCalculation(operation="SUM_DIFFERENCE_PLUS_SUM",
                                          operands=("first", "second", "third"), scale=4)))[0]


def test_inventory_metric_binding_and_inputs(rules, supply):
    subject = ref(supply, SC + "Inventory")
    target = metric(rules, subject, "projected-availability")
    query = dict(kind="METRIC", position="decision", domain=supply["domain"])
    assert post(rules, "dependencies", query)["items"][0]["reference"] == target
    test = dict(op="GE", left=dict(source="METRIC", reference=target), right=dict(source="INPUT", name="demand"))
    form = clause(subject, test)
    form["inputs"] = [dict(name="demand", datatype="decimal", unit="EA", scale=4,
                           purpose="本次需求数量", source_note="需求场景")]
    saved = post(rules, "save", form, "stock")
    assert saved["check_status"] == "STATIC_PASSED" and saved["dependencies"][0]["reference"] == target
    shared = reopen(rules, saved, user="bob")
    assert shared["redacted"] and "dependencies" not in shared and "groups" not in shared["form"]
    restored = reopen(rules, saved)
    assert restored["dependencies"] == saved["dependencies"] and restored["form"]["inputs"] == form["inputs"]
    assert "本次需求数量" in restored["summary"]["groups"][0]["decision"]
    form["inputs"][0]["unit"] = "kg"
    assert post(rules, "check", form)["issues"][0]["code"] == "TYPE_OR_UNIT_MISMATCH"
    form["inputs"][0].update(unit="EA", scale=2)
    assert post(rules, "check", form)["issues"][0]["code"] == "SCALE_MISMATCH"
    target["digest"] = "0" * 64
    post(rules, "save", form, "bad", 409)
    rules.blocked.add(("workbench", "draft.reference"))
    assert not post(rules, "dependencies", query)["items"]


def test_bom_filters_and_count_round_trip(rules, supply):
    header = ref(supply, SC + "BOMHeader")
    conditions = [dict(op=op, left=dict(source="FIELD", unresolved=label, steps=[]), right=value)
                  for label, op, value in (
                      ("headerItem12", "EQ", dict(source="INPUT", name="item")),
                      ("headerPlant12", "EQ", dict(source="INPUT", name="plant")),
                      ("headerStatus12", "EQ", dict(source="VALUE", datatype="string", value="RELEASED")),
                      ("headerFrom12", "LE", dict(source="INPUT", name="at")),
                      ("headerEnd12", "GT", dict(source="INPUT", name="at")))]
    form = clause(header, dict(op="AND", args=conditions), mode="COUNT", count_op="EQ", count=1)
    form["inputs"] = [dict(name=k, datatype="date" if k == "at" else "string") for k in ("item", "plant", "at")]
    result = post(rules, "save", form, "count")
    assert result["check_status"] == "INCOMPLETE" and len(result["issues"]) == 5
    assert {i["code"] for i in result["issues"]} == {"UNRESOLVED_FIELD"}
    view = reopen(rules, result)
    group = view["form"]["groups"][0]
    assert group["count"] == 1 and group["test"]["args"] == conditions
    group["count"] = -1
    post(rules, "check", view["form"], status=400)


def register_rule(host, subject, name, strength="HARD"):
    expr = b.EvidenceRule(schema_version=2, constraint=strength, subject=b.B1Reference(**subject),
                          inputs=(b.RuleInput(name="at", datatype="date"),),
                          decision=(b.Comparison(name="date", left=b.Parameter(name="at"), operator="GE",
                                                 right=b.RuleLiteral(datatype="date", value="2026-01-01")),))
    return register(host, name, b.Rule(name=name, domain=subject["domain"], definition="审批",
                                       applicability="范围", decision="审核", outcomes="结果", expression=expr))


def test_four_groups_child_scope_and_edit(rules, supply):
    subject = ref(supply, SC + "AlternativeItem")
    cert = ref(supply, SC + "QualityCertification")
    contract = ref(supply, SC + "CustomerContract")
    item = ref(supply, SC + "Item")
    cert_ref, base = register_rule(rules, cert, "cert-validity")
    contract_ref, _ = register_rule(rules, contract, "contract-allows")
    alt = metric(rules, subject, "alt-equivalent")
    query = dict(kind="RULE", position="decision", domain=supply["domain"])
    assert post(rules, "dependencies", query)["total"] == 2
    post(rules, "dependencies", dict(query, position="applies"), status=400)
    link = dict(relation=ref(supply, SC + "alt_item_ref", "OBJECT_PROPERTY"), direction="OUTGOING", target=item)
    scope = dict(op="EXISTS", steps=[link])
    test = dict(op="EQ", left=dict(source="FIELD", field=ref(supply, SC + "approval_status", "DATATYPE_PROPERTY")),
                right=dict(source="VALUE", datatype="string", value="APPROVED"))
    line = ref(supply, SC + "BOMLevel")
    route = dict(relation=ref(supply, SC + "has_line_alternative", "OBJECT_PROPERTY"),
                 direction="INCOMING", target=line)
    test["left"]["steps"] = [dict(route, direction="OUTGOING", target=subject)]
    line_test = dict(op="EQ", left=dict(source="FIELD", field=ref(supply, SC + "bom_id", "DATATYPE_PROPERTY")),
                     right=dict(source="INPUT", name="line"))
    form = clause(subject, dict(op="AND", args=[line_test, test]))
    form["groups"][0].update(subject=line, steps=[route])
    form.update(applies=scope, inputs=[dict(name="line", datatype="string"), dict(name="at", datatype="date"),
                                     dict(name="need", datatype="decimal", scale=4, unit="EA")])
    form["groups"].append(dict(id="C2", applies=scope, test=dict(
        op="GE", left=dict(source="METRIC", reference=alt), right=dict(source="INPUT", name="need"))))
    for name, obj, target in (("C3", cert, cert_ref), ("C4", contract, contract_ref)):
        form["groups"].append(dict(id=name, subject=obj, test=dict(
            op="RULE", expected="SATISFIED", reference=target, bindings={"at": "at"})))
    form["combination"] = dict(op="AND", args=[dict(op="GROUP", id=g["id"]) for g in form["groups"]])
    saved = post(rules, "save", form, "cr03")
    assert len(saved["dependencies"]) == 3
    assert [i["path"] for i in saved["issues"] if i["code"] == "PATH_REQUIRED"] == ["groups.2", "groups.3"]
    assert any(i["code"] == "UNKNOWN_CARDINALITY" for i in saved["issues"])
    restored = reopen(rules, saved)["form"]
    assert restored["groups"][0]["steps"] == [route]
    assert restored["groups"][1]["applies"] == scope and restored["combination"] == form["combination"]
    child = form["groups"][2]["test"]
    post(rules, "check", dict(form, applies=child), status=422)
    child["bindings"] = {}
    assert "INVALID_BINDING" in {i["code"] for i in post(rules, "check", form)["issues"]}
    original = post(rules, "read", base)
    assert original["original"]["expression"]["constraint"] == "HARD"
    post(rules, "save", dict(form, base=base), "self", 422)
    draft = post(rules, "save", dict(original["form"], base=base), "edit")
    view = post(rules, "read", dict(draft_id=draft["draft_id"]))
    assert view["base"] == base and view["original"] == original["original"]
    post(rules, "read", dict(base, lifecycle_revision=2), status=409)


def test_paths_and_nested_logic(rules, books):
    book = books["subject"]
    key = {k: book[k] for k in ("domain", "model", "version", "digest")}
    who = ref(key, "urn:test:Author")
    step = dict(relation=ref(key, "urn:test:writer", "OBJECT_PROPERTY"), direction="OUTGOING", target=who)
    query = dict(key, position="condition", start=book, steps=[step], kind="DATATYPE_PROPERTY")
    assert post(rules, "reference-candidates", query)["items"][0]["field"] == field(key, "name")
    form = price_rule(books)
    test = dict(op="CONTAINS", left=dict(source="FIELD", field=field(key, "name")),
                right=dict(source="VALUE", datatype="string", value="Chen"))
    form["groups"].append(dict(id="author", subject=who, steps=[step], test=test))
    form["combination"] = dict(op="OR", args=[form["combination"],
                                               dict(op="NOT", args=[dict(op="GROUP", id="author")])])
    saved = post(rules, "save", form, "paths")
    assert saved["check_status"] == "STATIC_PASSED"
    view = reopen(rules, saved)
    assert view["form"]["combination"] == form["combination"]
    assert view["paths"] == saved["paths"] and all(p["cardinality"] == "SINGLE" for p in view["paths"])
    step["direction"] = "INCOMING"
    post(rules, "check", form, status=422)
    step["direction"] = "OUTGOING"
    form["groups"].pop()
    assert post(rules, "check", form)["issues"] == [dict(path="combination", code="GROUP_MISMATCH")]


def test_strict_requests_and_status(rules, books, api):
    form = price_rule(books)
    for extra in (dict(sql="unsafe"), dict(service="forecast"), dict(approved=True), dict(policy="REQUIRE_COMPLETE")):
        post(rules, "save", dict(form, **extra), "bad", 400)
    post(rules, "check", dict(form, groups=form["groups"] * 2), status=400)
    node = form["combination"]
    post(rules, "check", dict(form, combination=dict(op="NOT", args=[node, node])), status=400)
    for _ in range(9):
        node = dict(op="NOT", args=[node])
    post(rules, "check", dict(form, combination=node), status=400)
    key = post(rules, "save", form, "old")
    book = books["subject"]
    asset = rules.providers.assets.find_by_professional_ref(
        "alice", ProfessionalRef(AssetKind.B1_MODEL, book["model"], book["domain"]))
    activate(api, load_package(api, TTL, version="2"), asset_id=asset, expected_lifecycle_revision=1)
    assert post(rules, "read", dict(draft_id=key["draft_id"]))["check_status"] == "STALE"
    post(rules, "check", form, status=409)


def test_date_cardinality_quantifier_and_typed_list(rules, books):
    subject = books["subject"]
    key = {k: subject[k] for k in ("domain", "model", "version", "digest")}
    left = dict(source="FIELD", field=field(key, "date"))
    test = dict(op="IN", left=left, right=[dict(source="VALUE", datatype="date", value="2026-06-01")])
    form = clause(subject, test)
    assert post(rules, "check", form)["issues"][0]["code"] == "UNKNOWN_CARDINALITY"
    left["quantifier"] = "ANY"
    result = post(rules, "check", form)
    assert not result["issues"] and "2026-06-01" in result["summary"]["groups"][0]["decision"]
    test["right"][0]["value"] = "2026-02-29"
    post(rules, "save", form, "date", 400)
    test["right"] = [dict(source="VALUE", datatype="string", value="2026-06-01")]
    assert post(rules, "check", form)["issues"][0]["code"] == "TYPE_OR_UNIT_MISMATCH"
    left["field"]["digest"] = "0" * 64
    error = post(rules, "save", form, "wrong", 422)
    assert error["error"]["issues"][0]["path"] == "groups.0.test.left"


def test_soft_child_binding_and_authority(rules, books):
    subject = books["subject"]
    target, _ = register_rule(rules, subject, "soft", "SOFT")
    child = dict(op="RULE", reference=target, bindings={"at": "date"}, expected="UNSATISFIED")
    form = clause(subject, child)
    form["inputs"] = [dict(name="date", datatype="date", purpose="申请日期")]
    assert post(rules, "check", form)["issues"] == [dict(path="groups.0.test", code="SOFT_CHILD")]
    form["constraint"] = "SOFT"
    saved = post(rules, "save", form, "child")
    assert saved["issues"] == [] and saved["summary"]["groups"][0]["decision"] == "soft不满足"
    key = dict(draft_id=saved["draft_id"])
    assert post(rules, "read", key)["form"]["inputs"] == form["inputs"]
    rules.blocked.add(("workbench", "draft.formal.read"))
    assert post(rules, "read", key)["check_status"] == "RESTRICTED"
    post(rules, "save", dict(form, **key, expected_draft_revision=1), "denied", 403)


def test_complete_count_and_nested_filter(rules, books):
    book = books["subject"]
    form = price_rule(books)
    test = form["groups"][0]["test"]
    group = form["groups"][0]
    group.update(mode="COUNT", count_op="NE", count=0, test=dict(
        op="AND", args=[test, dict(op="NOT", args=[dict(op="IS_NULL", left=test["left"])])]))
    result = post(rules, "save", form, "count")
    assert result["check_status"] == "STATIC_PASSED" and not result["executable"]
    assert "去重计数" in result["summary"]["groups"][0]["decision"]
    assert post(rules, "read", dict(draft_id=result["draft_id"]))["form"]["subject"] == book
    group["mode"] = "DIRECT"
    assert post(rules, "check", form)["issues"][0]["code"] == "UNEXPECTED_COUNT"
    group["mode"] = "COUNT"
    group["count"] = True
    err = post(rules, "save", form, "bad", 400)
    assert err["error"]["issues"][0]["path"] == "groups.0.count"
