"""P5-1. Mounted ABC routes, real RDF and isolated workbench SQL. No runtime reads."""

from base64 import b64encode
from types import SimpleNamespace
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient
import pytest

from backend.tests.contract.test_p1_draft_mysql import storage
from backend.tests.contract.test_p2_b1_workbench import api, call
from backend.tests.contract.test_p2_b1_browser import SC, SUPPLY, load_package
from backend.tests.contract.test_p2_b1_references import TTL, activate, document, field, ref
from backend.tests.contract.test_so1002_publication import ProfessionalStore
from backend.tests.contract.test_t04_c1_a5_structure import Catalog, NativeFeed, REF
from cognitive_platform import abc_provider as abc
from cognitive_platform.composition import TrustedHttpRuntime, compose_api
from cognitive_platform.domains.a_assets.a123_model import AssetKind, ProfessionalRef, Responsibility, SubjectRef
from cognitive_platform.domains.a_assets.a6_model import ProfessionalVersion
from cognitive_platform.domains.a_assets.be11_professional import B2Approval
from cognitive_platform.domains.b_cognition.b2_model import Metric, Key, Snapshot, fingerprint
from cognitive_platform.domains.c_resources.c1_model import C1Error
from cognitive_platform.domains.c_resources.c1_structure import MySQLRelationReader
from cognitive_platform.shared.errors import AuthorizationDenied
from cognitive_platform.shared.security_context import CallMode, Principal, PrincipalKind, SecurityContext


ROOT = "/api/b2/workbench/metrics/"
BASIC = dict(kind="B2_METRIC", name="书价", domain="orders")
RESOURCE = dict(source_id="results", resource_id="orders", source_revision=1, resource_revision=1, digest="a"*64)


@pytest.fixture
def metrics(api, storage):
    identity = api.scene.providers["identity_provider"]
    direct = identity.authenticate.side_effect
    client_principal = Principal(PrincipalKind.APPLICATION, "workbench")
    identity.authenticate.side_effect = lambda token: (
        SecurityContext(CallMode.DELEGATED, direct(token[2:]).user, client_principal, source="fixture")
        if token.startswith("m:") else direct(token))
    tenant = lambda token: api.scene.tenant.get(token.removeprefix("m:"))
    def verify(token):
        if token == "direct":
            return "alice"
        return "m:" + token if token in api.scene.tenant else None

    runtime = TrustedHttpRuntime(lambda _: None, verify)
    store = ProfessionalStore(lambda row: row.key)
    reviews = SimpleNamespace(read_approval=lambda _, target: B2Approval(target, 1, "fixture"))
    deps = abc.ModelWorkbenchDependencies(lambda: storage, tenant, lambda _, owner: owner,
                                          api.events.append)
    columns = dict(value="decimal", period_start="date", period_end="date", plant_id="varchar", customer_grade="varchar",
                   result_id="varchar", qualified_count="int", eligible_count="int", weight="decimal")

    def structure(user, selection):
        if user != "m:alice":
            raise AuthorizationDenied()
        if selection.model_dump() != RESOURCE:
            raise C1Error("STRUCTURE_CHANGED")
        return dict(kind="RELATIONAL", columns=[dict(name=k, data_type=v) for k, v in columns.items()])

    resources = SimpleNamespace(structure=structure, actor=lambda token: (tenant(token), direct(token[2:]).user.subject))
    mappings = Mock()

    def build(catalog=None):
        options = {}
        if catalog:
            api.host.c1 = catalog
            feed = NativeFeed()
            feed.columns.append((4, "fee", "decimal", "decimal(18,4)", None, 18, 4, None, None, "YES", "Fee"))
            options["resource_workbench"] = abc.C1WorkbenchDependencies(
                tenant, api.events.append, lambda *_: (), MySQLRelationReader(feed.connect))

        with patch.object(abc, "B2Repository", return_value=store):
            providers = api.host.build(model_workbench=deps, metric_workbench=True,
                                       b2=abc.B2Dependencies(lambda: None, reviews),
                                       reviewer_verifier=api.verifier,
                                       responsibility_directory=SimpleNamespace(eligible=lambda *_: True),
                                       **options, **api.scene.providers)
        if not catalog:
            providers.metric_workbench._resources = resources
        providers.metric_workbench._mappings = mappings
        return providers, compose_api(providers, runtime)

    providers, app = build()
    with TestClient(app) as client:
        yield SimpleNamespace(client=client, build=build, providers=providers, store=store, columns=columns,
                              resources=resources, mappings=mappings, scene=api.scene)


def post(metrics, path, data, key=None, status=200, user="alice"):
    headers = {"Authorization": "Bearer " + user}
    if key:
        headers["Idempotency-Key"] = key
    response = metrics.client.post(ROOT + path, json=data, headers=headers)
    assert response.status_code == status, response.text
    assert response.headers["cache-control"] == "no-store"
    return response.json()


@pytest.fixture
def supply(api):
    ontology = document("manifest")["ontology"]
    key = {k: ontology[k] for k in ("domain", "model", "version")}
    member = dict(name=SUPPLY.name, content_base64=b64encode(SUPPLY.read_bytes()).decode())
    key["digest"] = call(api, "import", dict(key, name=key["domain"], members=[member]))["digest"]
    activate(api, key)
    return key


def test_minimum_shared_replay_and_conflicts(metrics):
    saved = post(metrics, "save", BASIC, "one")
    assert post(metrics, "save", BASIC, "one") == saved
    assert saved["display_status"] == "PENDING" and saved["check_status"] == "INCOMPLETE"
    assert saved["allowed_actions"] == ["read", "save"]
    key = dict(draft_id=saved["draft_id"])
    change = dict(BASIC, **key, expected_draft_revision=1, definition="含税定价")
    updated = post(metrics, "save", change, "two", user="bob")
    assert updated["draft_revision"] == 2
    assert post(metrics, "read", key)["form"]["definition"] == "含税定价"
    rows = post(metrics, "drafts", dict(domain="orders", query="书"))
    assert rows["total"] == 1 and rows["items"][0]["draft_revision"] == 2
    post(metrics, "read", key, status=404, user="other")
    post(metrics, "save", change, "stale", 409)
    post(metrics, "save", dict(BASIC, name="其他"), "one", 409)
    post(metrics, "save", dict(change, expected_draft_revision=2, domain="other"), "bad", 400)
    post(metrics, "save", BASIC, status=400)
    post(metrics, "check", BASIC, status=401, user="anonymous")
    post(metrics, "save", BASIC, "direct", 401, user="direct")
    assert metrics.client.post(ROOT + "publish", json=key).status_code == 404


def otd(key):
    return dict(kind="B2_METRIC", domain=key["domain"], name="履约及时率", unit="%", scale=2,
                subject=ref(key, SC + "CustomerOrder"), date_policy="FIELD",
                source=dict(mode="RESULT", resource=RESOURCE, measure="value", row_key=["result_id"],
                            grain=["plant_id", "customer_grade", "period_start"],
                            dimensions=["plant_id", "customer_grade"], batch="t04-otd-20260702-v1",
                            fixed=dict(plant_id="P-N", customer_grade="STRATEGIC", period_start="2026-06-01",
                                       period_end="2026-07-01"), date_column="period_start",
                            time_role="COMMITTED_DATE", merge="RATIO", numerator="qualified_count",
                            denominator="eligible_count"))


def test_otd_exact_slice_restart_and_revocation(metrics, supply):
    data = otd(supply)
    assert post(metrics, "check", data)["check_status"] == "CHECKED"
    receipt = post(metrics, "save", data, "otd")
    key = dict(draft_id=receipt["draft_id"])
    with TestClient(metrics.build()[1]) as client:
        view = post(SimpleNamespace(client=client), "read", key)
        assert view["form"]["source"] == data["source"] and not view["executable"]
    del metrics.columns["value"]
    hidden = post(metrics, "read", key)
    assert hidden["redacted"] and "source" not in hidden["form"]
    post(metrics, "save", data, "blocked", 422)
    metrics.columns["value"] = "decimal"
    data["source"]["resource"] = dict(RESOURCE, source_revision=2)
    post(metrics, "save", data, "stale", 409)


def test_result_mapping_and_column_diagnostics(metrics, supply):
    data = otd(supply)
    src = data["source"]
    src["mapping"] = dict(mapping_id="result", revision=1, generation=1, mapping_digest="b"*64)
    row = dict(mapping_digest="b"*64, formal=dict(mapping_id="result", revision=1,
                                                  generation=1, status="PUBLISHED"),
               candidate=dict(kind="RELATIONAL", b1=supply, items=[
                   dict(kind="CLASS", item_id="result", resource_id="orders", keys=["result_id"]),
                   *(dict(kind="DATA_PROPERTY", subject="result", column=c) for c in metrics.columns)
               ], resources=[dict(source_id="results",
                               source_revision=1, resource_id="orders", revision=1)]))
    metrics.mappings.read.return_value = row
    assert not post(metrics, "check", data)["issues"]
    src["measure"] = "weight"
    row["candidate"]["items"].pop()
    post(metrics, "check", data, status=422)
    src["measure"] = "value"
    row["formal"]["generation"] = 2
    post(metrics, "check", data, status=409)
    del src["mapping"], src["denominator"]
    src.update(measure="plant_id", date_column="weight")
    issues = post(metrics, "check", data)["issues"]
    assert {"source.measure", "source.date_column", "source.merge"} <= {i["path"] for i in issues}
    src["sql"] = "SELECT 1"
    post(metrics, "save", data, "bad", 400)


def test_inventory_independent_sums_filter_scope_and_pending_status(metrics, supply):
    def attr(name, *steps):
        return dict(field=ref(supply, SC + name, "DATATYPE_PROPERTY"), steps=list(steps))

    route = dict(relation=ref(supply, SC + "in_transit_details", "OBJECT_PROPERTY"),
                 direction="OUTGOING", target=ref(supply, SC + "InTransitItem"))
    sums = [dict(op="SUM", id=i, unit="EA", field=path, collection="INDEPENDENT") for i, path in (
        ("on-hand", attr("inventory_on_hand")), ("reserved", attr("inventory_reserved")),
        ("inbound", attr("in_transit_detail_quantity", route)))]
    sums[2]["where"] = dict(op="AND", args=[
        dict(op="LE", field=attr("expected_arrival", route), value=dict(parameter="need_date", datatype="date")),
        dict(op="IN", field=dict(unresolved="在途状态", steps=[]), value=["SHIPPED", "CONFIRMED"])])
    expr = dict(op="ADD", left=dict(op="SUB", left=sums[0], right=sums[1]), right=sums[2])
    data = dict(name="预计可用", kind="B2_METRIC", domain=supply["domain"], subject=ref(supply, SC+"Inventory"),
                unit="EA", date_policy="NONE", source=dict(mode="FACTS", expression=expr,
                dimensions=[attr("inventory_plant_id"), dict(steps=[dict(direction="OUTGOING",
                relation=ref(supply, SC+"inventory_item_ref", "OBJECT_PROPERTY"), target=ref(supply, SC+"Item"))])]))
    receipt = post(metrics, "save", data, "stock")
    assert receipt["parameters"] == {"need_date": "date"}
    assert dict(code="BIND_FIELD", path="source.expression.right.where.args.1.field") in receipt["issues"]
    view = post(metrics, "read", dict(draft_id=receipt["draft_id"]))
    saved = view["form"]["source"]["expression"]
    assert saved["right"]["where"] == sums[2]["where"] and "where" not in saved["left"]["left"]
    assert saved["right"]["field"]["steps"] == [route]
    route["direction"] = "INCOMING"
    post(metrics, "check", data, status=422)


@pytest.fixture
def books(api):
    key = load_package(api, TTL)
    activate(api, key)
    price = dict(field=field(key, "price"))
    amount = dict(op="SUM", id="total", field=price, unit="CNY")
    subset = dict(amount, id="high", where=dict(op="GT", field=price, value="30.50"))
    return dict(BASIC, subject=ref(key, "urn:test:Book"), unit="CNY", date_policy="NONE",
                source=dict(mode="FACTS", expression=dict(op="SUB", left=amount, right=subset),
                            where=dict(op="NOT", args=[dict(op="IS_NULL", field=price)])))


def test_other_model_repeated_measure_and_filter_scope(metrics, books):
    saved = post(metrics, "save", books, "book")
    assert not saved["issues"]
    key = dict(draft_id=saved["draft_id"])
    view = post(metrics, "read", key)["form"]["source"]
    assert view["where"]["op"] == "NOT"
    assert "where" not in view["expression"]["left"]
    assert view["expression"]["right"]["where"]["value"] == "30.50"
    metrics.scene.blocked.add(("alice", "draft.reference"))
    redacted = post(metrics, "read", key)
    assert redacted["redacted"] and "urn:test:" not in str(redacted)
    post(metrics, "save", books, "blocked", 422)
    assert redacted["allowed_actions"] == ["read"]
    post(metrics, "save", dict(redacted["form"], **key, expected_draft_revision=1), "erase", 422)
    metrics.scene.blocked.clear()
    assert post(metrics, "read", key)["form"]["source"] == view


def test_unsafe_expressions_and_types(metrics, books):
    src = books["source"]
    expr = src["expression"]
    expr["right"].update(id="total", unit="USD")
    expr["right"]["where"]["value"] = "abc"
    codes = {i["code"] for i in post(metrics, "check", books)["issues"]}
    assert {"TYPE_MISMATCH", "UNIT_MISMATCH", "DUPLICATE_TERM"} <= codes
    expr.update(op="DIV", right=dict(op="NUMBER", value="0.00"))
    assert "ZERO_DIVISOR" in {i["code"] for i in post(metrics, "check", books)["issues"]}
    for bad in ("SUM(price)", dict(op="PYTHON"), dict(op="NUMBER", value="NaN")):
        src["expression"] = bad
        post(metrics, "save", books, "bad", 400)


def test_real_c1_workbench_delegation_and_two_measures(metrics, books):
    catalog = Catalog()
    catalog.source["enabled"] = True
    providers, app = metrics.build(catalog)
    selection = dict(source_id=REF.source_id, source_revision=3, resource_id=REF.resource_id, resource_revision=7)
    with TestClient(app) as client:
        host = SimpleNamespace(client=client)
        response = client.post("/api/c1/workbench/resources/structure", json=selection,
                               headers={"Authorization": "Bearer alice"})
        assert response.status_code == 200, response.text
        resource = dict(selection, digest=response.json()["digest"])
        references = []
        for measure, dims in (("amount", ["ledger_id", "entry_id"]), ("fee", ["ledger_id"])):
            source = dict(mode="RESULT", measure=measure, dimensions=dims, resource=resource,
                          row_key=["ledger_id", "entry_id"], grain=["ledger_id"], batch="sample")
            saved = post(host, "save", dict(books, source=source), measure)
            assert not saved["issues"]
            references.append(dict(draft_id=saved["draft_id"]))
        first, second = (post(host, "read", r)["form"]["source"] for r in references)
        assert first["dimensions"] == ["ledger_id", "entry_id"] and second["dimensions"] == ["ledger_id"]
        metrics.scene.blocked.add(("workbench", "c1.structure.read"))
        assert post(host, "read", references[0])["redacted"]
        post(host, "save", dict(books, source=source), "revoked", 403)
        metrics.scene.blocked.clear()
        catalog.resource["revision"] += 1
        assert post(host, "read", references[0])["check_status"] == "STALE"


def test_draft_switch_mapping_matches_occurrences_and_revalidates(metrics, books):
    src = books["source"]
    subject = books["subject"]
    ref_key = {k: subject[k] for k in ("domain", "model", "version", "digest")}
    src["mappings"] = [dict(mapping_id="books", mapping_digest="b"*64, generation=2, revision=1)]
    metrics.mappings.read.return_value = dict(mapping_digest="b"*64,
        formal=dict(mapping_id="books", revision=1, generation=2, status="PUBLISHED"),
        candidate=dict(kind="RELATIONAL", b1=ref_key, items=[
            dict(kind="CLASS", item_id="book", iri="urn:test:Book", resource_id="library"),
            dict(kind="DATA_PROPERTY", item_id="amount", subject="book", iri="urn:test:price", column="amount")]))
    saved = post(metrics, "save", books, "facts")
    assert len(saved["fields"]) == 4
    assert all(row["mapping_candidates"][0]["column"] == "amount" for row in saved["fields"])
    key = dict(draft_id=saved["draft_id"])
    changed = dict(books, **key, expected_draft_revision=1, source=dict(mode="RESULT"))
    post(metrics, "save", changed, "result")
    current = post(metrics, "read", key)
    assert current["form"]["source"]["mode"] == "RESULT" and "expression" not in current["form"]["source"]
    assert not current["fields"] and not current["parameters"]


def test_types_and_model_revision(metrics, api, books):
    src = books["source"]
    price = src["expression"]["left"]["field"]
    src["where"] = dict(op="GE", field=price, value=price)
    src["date_field"] = price
    books["date_policy"] = "FIELD"
    result = post(metrics, "check", books)
    assert result["issues"] == [dict(path="source.date_field", code="TYPE_MISMATCH")]
    key = post(metrics, "save", books, "old")
    version = {k: books["subject"][k] for k in ("domain", "model", "version", "digest")}
    wrong = dict(price, field=dict(price["field"], digest="0"*64))
    src["where"]["value"] = wrong
    failed = post(metrics, "check", books, status=422)
    assert failed["error"]["issues"][0]["path"] == "source.where.value"
    src["where"]["value"] = price
    ref_key = ProfessionalRef(AssetKind.B1_MODEL, version["model"], version["domain"])
    asset = metrics.providers.assets.find_by_professional_ref("alice", ref_key)
    activate(api, load_package(api, TTL, version="2"), asset_id=asset, expected_lifecycle_revision=1)
    assert post(metrics, "read", dict(draft_id=key["draft_id"]))["check_status"] == "STALE"
    post(metrics, "check", books, status=409)


def test_candidates_and_bounded_tree(metrics, api, books):
    subject = books["subject"]
    key = {k: subject[k] for k in ("domain", "model", "version", "digest")}
    data = dict(key, start=subject, position="measure", kind="DATATYPE_PROPERTY")
    assert post(metrics, "reference-candidates", data)["total"] == 2
    nested = books["source"]["expression"]
    for _ in range(35):
        nested = dict(op="ADD", left=nested, right=dict(op="NUMBER", value="1"))
    post(metrics, "check", dict(books, source=dict(mode="FACTS", expression=nested)), status=400)
    metrics.scene.blocked.add(("workbench", "draft.create"))
    post(metrics, "save", books, "denied", 403)


def test_formal_edit_preserves_original_without_inventing_bindings(metrics):
    metric = Metric(name="使用率", domain="orders", definition="指标说明", population="可用房间", time_basis="日",
                    conditions="开放", unit="%", formula="占用数量占比")
    row = Snapshot(Key(kind="METRIC", object_id="rate"), 1, fingerprint(metric), metric)
    metrics.store.append(row)
    ref_key = ProfessionalRef(AssetKind.B2_METRIC, "rate")
    asset = metrics.providers.assets.register_asset("alice", ref_key,
                                                   responsibility=Responsibility(SubjectRef("USER", "alice")))
    metrics.providers.resolve_effective.__self__.activate(
        "alice", asset, ProfessionalVersion(ref_key, "1"), expected_revision=0, reason="fixture")
    base = dict(asset_id=asset, revision=1, lifecycle_revision=1, digest=row.digest)
    original = post(metrics, "read", base)
    assert original["original"]["formula"] == metric.formula and "source" not in original["form"]
    pending = post(metrics, "save", dict(original["form"], base=base), "edit")
    view = post(metrics, "read", dict(draft_id=pending["draft_id"]))
    assert view["original"] == original["original"] and view["base"] == base
    post(metrics, "read", dict(base, lifecycle_revision=2), status=409)
    assert post(metrics, "read", base)["display_status"] == "EFFECTIVE"
