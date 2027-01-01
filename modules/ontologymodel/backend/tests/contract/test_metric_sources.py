"""Source-level review and V3 publication. No live database, grants or service."""
from datetime import date, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from backend.tests.contract.test_p2_b1_browser import PREFIX, load_package
from backend.tests.contract.test_p2_b1_references import activate, field, ref
from backend.tests.contract.test_p51_metric_workbench import RESOURCE
from backend.tests.contract.test_p52_metric_publication import api, metrics, post, published, selector, storage
from cognitive_platform.domains.a_assets.a123_model import AssetKind, ProfessionalRef
from cognitive_platform.domains.a_assets.a4_model import ConsumerContextQuery, ContextReference, ExactReference
from cognitive_platform.domains.c_resources.c2_model import C2Error, ConfigRef, RuntimeKey, digest
from cognitive_platform.metric_sources import Measure, SourceWindow, WindowAuthority


support = SimpleNamespace(supports_rule=lambda *_: False, program_support=SimpleNamespace(supports=lambda _: True),
                          issuer=lambda grants: WindowAuthority(grants, lambda evidence: grants.windows))
pytestmark = pytest.mark.parametrize("published", [support], indirect=True)
DIMENSIONS = dict(plant_id="工厂", item_id="物料", po_id="采购行")
COLUMNS = {**dict.fromkeys(DIMENSIONS, "string"), "ordered_quantity": "decimal", "received_quantity": "decimal"}


@pytest.fixture
def supply(api):
    ttl = PREFIX + """@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .
ex:PurchaseOrder a owl:Class ; rdfs:label "采购订单"@zh .
"""
    for name, dtype in COLUMNS.items():
        ttl += (f"ex:{name} a owl:DatatypeProperty, owl:FunctionalProperty "
                f"; rdfs:domain ex:PurchaseOrder ; rdfs:range xsd:{dtype} .\n")
    model = load_package(api, ttl)
    activate(api, model)
    return model


@pytest.fixture
def orders(published, supply):
    p = published
    subject = ref(supply, "urn:test:PurchaseOrder")
    model_id = p.wb._assets.find_by_professional_ref("m:alice", ProfessionalRef(
        AssetKind.B1_MODEL, subject["model"], subject["domain"]))
    items = p.mappings.read.return_value["candidate"]["items"]
    items[:] = [dict(kind="CLASS", item_id="purchase", resource_id="orders", keys=["po_id"], iri=subject["iri"]),
                *(dict(kind="DATA_PROPERTY", subject="purchase", column=c, item_id=c, iri="urn:test:" + c)
                  for c in COLUMNS)]
    p.structure = dict(kind="RELATIONAL", digest=RESOURCE["digest"], primary_key=["po_id"],
                       columns=[dict(name=k, data_type="varchar" if v == "string" else v) for k, v in COLUMNS.items()])

    def structure(evidence, selection):
        assert evidence == "m:alice" and selection.model_dump() == RESOURCE
        return p.structure

    p.wb._resources.structure = structure
    p.rows = [dict(plant_id="P-N", item_id="M002", po_id=f"PO-0{i+1}", ordered_quantity=str(q), received_quantity="5")
              for i, q in enumerate((20, 30, 35))]
    mapping = p.form["source"]["mapping"]
    measure = Measure(unit="EA", scale=4, operations=("SUM",))
    p.window = SourceWindow(
        subject=subject, mapping=mapping, resource=RESOURCE, root="purchase", mode="FACTS",
        config=ConfigRef(key=RuntimeKey(asset_id=model_id, mapping_id="result"), revision=1, digest="c"*64),
        batch="purchase", observation="june", date_role="SNAPSHOT", grain="row", keys=("po_id",),
        start=date(2026, 6, 1), end=date(2026, 7, 1), valid_until=p.authority.until,
        measures=dict(ordered_quantity=measure, received_quantity=measure), dimensions=DIMENSIONS,
        groups=((), ("plant_id",), tuple(DIMENSIONS)), filters=tuple(DIMENSIONS), scopes=("north",),
        count=len(p.rows), content_digest=digest(p.rows))
    p.authority.windows = (p.window,)
    p.authority.read = lambda e, r: dict(request_digest=r.request_digest, batch=r.batch, observation=r.observation,
                                         complete=True, collections={"purchase": p.rows})
    p.authority.record = lambda e, r, rec: dict(rec, evidence_ref="proof")
    p.form = dict(kind="B2_METRIC", domain=subject["domain"], subject=subject, name="采购行订购件数",
                  source=dict(mode="FACTS", dimensions=[dict(field=field(supply, c)) for c in DIMENSIONS],
                              expression=dict(op="SUM", id="qty", field=dict(field=field(supply, "ordered_quantity")))))
    return p


def release(p, form, key):
    saved = post(p, "save", form, key)
    assert saved["check_status"] == "CHECKED" and not saved["executable"], saved["issues"]
    assert "publish" in saved["allowed_actions"]
    result = post(p, "publish", selector(saved), key + "-pub")
    assert post(p, "publish", selector(saved), key + "-pub") == result
    view = post(p, "read", result["base"])
    assert view["executable"]
    assert (view["form"]["unit"], view["form"]["scale"], view["form"]["execution_version"]) == ("EA", 4, 3)
    return result["base"]


def test_source_reused_without_metric_allowlist(orders, supply):
    p = orders
    first = release(p, p.form, "first")
    received = dict(op="SUM", id="received", field=dict(field=field(supply, "received_quantity")))
    remaining = dict(op="SUB", left=p.form["source"]["expression"], right=received)
    second = release(p, dict(p.form, name="采购未收件数", source=dict(p.form["source"], expression=remaining)), "next")
    assert first != second and len(p.ledger.events) == 4
    assert p.wb.metric_task("m:alice", second, "calc")["mode"] == "FACTS"
    exact = ExactReference(str(first["revision"]), first["digest"], first["lifecycle_revision"])
    query = ConsumerContextQuery((ContextReference(first["asset_id"], exact),))
    bundle = p.providers.a4.get_context_bundle("m:alice", query)
    assert p.form["name"] in str(bundle) and "_source_snapshot" not in str(bundle)


@pytest.mark.parametrize("code", ["SOURCE_MISSING", "SOURCE_AMBIGUOUS", "SOURCE_UNIT", "SOURCE_PRECISION",
                                  "SOURCE_EXPIRED", "SOURCE_MEASURE", "SOURCE_GRAIN", "SOURCE_MISMATCH"])
def test_save_explains_and_publish_rejects(orders, code):
    p = orders
    if code == "SOURCE_MISSING":
        p.authority.windows = ()
    elif code == "SOURCE_AMBIGUOUS":
        p.authority.windows += (p.window.model_copy(update=dict(batch="other")),)
    elif code == "SOURCE_UNIT":
        p.form["unit"] = "kg"
    elif code == "SOURCE_PRECISION":
        p.form["scale"] = 2
    elif code == "SOURCE_EXPIRED":
        p.authority.windows = (p.window.model_copy(update=dict(valid_until=p.authority.until - timedelta(days=1))),)
    elif code == "SOURCE_MEASURE":
        p.form["source"]["expression"]["op"] = "AVG"
    elif code == "SOURCE_GRAIN":
        p.mappings.read.return_value["candidate"]["items"][0]["keys"] = ["item_id"]
    else:
        p.structure["digest"] = "d"*64
    saved = post(p, "save", p.form, "save")
    assert saved["issues"][0]["code"] == code and saved["issues"][0]["message"]
    assert saved["check_status"] == "INCOMPLETE"
    error = post(p, "publish", selector(saved), "pub", 422)["error"]
    assert error["code"] == code and error["issues"][0]["path"] == saved["issues"][0]["path"]
    assert not p.ledger.events


def test_result_infers_grain_keys_batch_and_merge(orders):
    p = orders
    p.authority.windows = (p.window.model_copy(update=dict(
        mode="RESULT", result_grain=("po_id",), disjoint=True,
        measures=dict(ordered_quantity=Measure(unit="EA", scale=4, merge="SUM")))),)
    source = dict(mode="RESULT", resource=RESOURCE, measure="ordered_quantity", dimensions=["plant_id"])
    base = release(p, dict(p.form, source=source), "result")
    result = post(p, "read", base)["form"]["source"]
    assert result["grain"] == result["row_key"] == ["po_id"]
    assert result["merge"] == "SUM" and result["batch"] == "purchase"


def test_change_between_save_and_publish_requires_resave(orders):
    p = orders
    saved = post(p, "save", p.form, "draft")
    p.authority.windows = (p.window.model_copy(update=dict(observation="new")),)
    error = post(p, "publish", selector(saved), "pub", 422)["error"]
    assert error["code"] == "SOURCE_CHANGED" and not p.ledger.events
    draft = post(p, "read", dict(draft_id=saved["draft_id"]))
    assert "_source_snapshot" not in draft["form"] and draft["issues"][0]["code"] == "SOURCE_CHANGED"
    release(p, dict(p.form, **selector(saved)), "resaved")


def test_partial_draft_and_hidden_source_fields(orders):
    p = orders
    saved = post(p, "save", dict(p.form, source=dict(mode="FACTS")), "partial")
    assert saved["check_status"] == "INCOMPLETE"
    assert "unit" not in {issue["path"] for issue in saved["issues"]}
    post(p, "check", dict(p.form, _source_snapshot="a"*64), status=400)
    p.structure["columns"][-2]["data_type"] = "varchar"
    assert post(p, "check", p.form)["issues"][0]["code"] == "SOURCE_MEASURE"


def test_recheck_runtime_and_deny_unreviewed_filters(orders, supply):
    p = orders
    where = dict(op="EQ", field=dict(field=field(supply, "plant_id")), value="P-N")
    form = dict(p.form, source=dict(p.form["source"], where=where))
    assert post(p, "check", form)["issues"][0]["code"] == "SOURCE_FIELD"
    p.authority.windows = (p.window.model_copy(update=dict(condition_columns=("plant_id",))),)
    saved = post(p, "save", form, "form")
    assert saved["check_status"] == "CHECKED"
    p.mappings.runtime.side_effect = lambda *_: dict(current=None)
    assert post(p, "publish", selector(saved), "offline", 422)["error"]["code"] == "SOURCE_MISMATCH"
    assert not p.ledger.events


def test_grants_and_revocation(orders):
    p = orders
    saved = post(p, "save", p.form, "draft")
    p.blocked.add(("workbench", "b2.source.review"))
    post(p, "publish", selector(saved), "denied", 403)
    p.blocked.clear()
    base = post(p, "publish", selector(saved), "retry")["base"]
    p.blocked.add(("workbench", "c2.fact.read"))
    post(p, "read", base, status=403)
    p.blocked.clear()
    p.authority.windows = ()
    post(p, "read", base, status=403)


def test_committed_retry_does_not_reissue_approval(orders):
    p = orders
    key = selector(post(p, "save", p.form, "save"))
    activate = p.wb._lifecycle.activate

    def lost(*args, **kwargs):
        activate(*args, **kwargs)
        raise TimeoutError

    with patch.object(p.wb._lifecycle, "activate", side_effect=lost):
        assert post(p, "publish", key, "same", 503)["error"]["code"] == "COMMIT_UNKNOWN"
    p.authority.windows = ()
    assert post(p, "publish", key, "same")["display_status"] == "EFFECTIVE"
    assert len(p.ledger.events) == 2


@pytest.fixture
def engine(monkeypatch):
    root = Path(__file__).resolve().parents[5]
    if not (root / "ontoexec/app/metric_program.py").is_file():
        pytest.skip("D source tree unavailable")
    monkeypatch.syspath_prepend(str(root))
    from ontoexec.app import metric_program as d
    return d


@pytest.mark.parametrize("value,params,expected", [
    (20, {}, "65.0000"),
    (dict(parameter="threshold", datatype="decimal"), dict(threshold=30), "35.0000"),
])
def test_fixed_and_runtime_conditions(orders, engine, value, params, expected):
    p = orders
    p.wb.program_support = engine
    p.authority.windows = (p.window.model_copy(update=dict(condition_columns=("ordered_quantity",))),)
    source = p.form["source"]
    source["where"] = dict(op="GT", field=source["expression"]["field"], value=value)
    base = release(p, p.form, "cutoff")
    task = p.wb.metric_task("m:alice", base, "filter")
    assert [v["name"] for v in engine.describe(task)["parameters"]] == list(params)
    bound = engine.bind(task, dict(parameters=params))
    rows, _ = p.wb.read_window("m:alice", base, task["request"], bound["query_digest"])
    assert engine.evaluate(bound, rows)["value"] == expected


def test_d_executes_reviewed_window(orders, engine):
    d = engine

    p = orders
    p.wb.program_support = d
    base = release(p, p.form, "d")
    task = p.wb.metric_task("m:alice", base, "calc")
    for po, expected in [(None, "85.0000"), ("PO-01", "20.0000"), ("PO-02", "30.0000"), ("PO-03", "35.0000")]:
        filters = [dict(property=f"d{i}", operator="eq", value=v)
                   for i, v in enumerate(("P-N", "M002", po))] if po else []
        bound = d.bind(task, dict(parameters={}, filters=filters))
        rows, receipt = p.wb.read_window("m:alice", base, task["request"], bound["query_digest"])
        assert receipt and d.evaluate(bound, rows)["value"] == expected
    p.rows.pop()
    with pytest.raises(C2Error, match="FACT_MISMATCH"):
        p.wb.read_window("m:alice", base, task["request"], bound["query_digest"])
