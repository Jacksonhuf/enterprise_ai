"""Same business name across kinds, graph vs relational scope and bounded reads."""
import json
from math import ceil
from time import monotonic

import pytest

from app import d2, d3
from app.errors import DeError
from test_p12_semantic import execute, host
from backend.tests.contract.test_p52_metric_publication import api, metrics, post, published, selector, storage, supply
from backend.tests.contract.test_p12_sets import runtime, scenario
from backend.tests.contract.test_t04_c1_graph_access import ASSET, BODY, GRAPH_ROUTE, HEADERS, http_graph, ledger
from cognitive_platform.domains.a_assets.a4_model import ConsumerContextQuery, ContextReference, DiscoverQuery
from cognitive_platform.shared.errors import AuthorizationDenied
from test_c1_graph_http import configured, reply, resolved, transport
from test_d2_program import term_post
from test_d3_method import support
from test_p13_acceptance import discover, prepare_catalog


@pytest.mark.parametrize("published", [support], indirect=True)
def test_otd_alias_and_current_formal_source(published, api, monkeypatch):
    p = published
    prepare_catalog(p, api, monkeypatch)
    query = dict(subject=p.form["subject"], domain=p.form["domain"])
    saved = post(p, "save", p.form, "otd")
    a4 = p.providers.a4
    search = DiscoverQuery(query="履约及时率", include_related=False)
    assert not a4.discover("m:alice", search)["items"]
    base = post(p, "publish", selector(saved), "publish-otd")["base"]
    options = term_post(p, "name-candidates", query, user="direct")["items"]
    source, = [item["name_source"] for item in options if item["name_source"]["kind"] == "METRIC"]
    draft = term_post(p, "save", dict(query, kind="B2_TERM", name_source=source, aliases=["OTD"]),
                      "alias", user="direct")
    alias = term_post(p, "publish", selector(draft), "alias-release", user="direct")["base"]
    hits = a4.discover("m:alice", search)
    assert hits["ambiguous"]
    assert {item["asset_id"] for item in hits["items"]} == {alias["asset_id"], base["asset_id"]}
    term = discover(p, "OTD", "B2_TERM")
    metric = discover(p, "履约及时率", "B2_METRIC")
    assert term.content["target_kind"] == "METRIC" and term.hit["asset_id"] != metric.hit["asset_id"]
    ref = ContextReference(alias["asset_id"], term.exact)
    bundle = a4.get_context_bundle("m:alice", ConsumerContextQuery((ref,), version=2))
    link, = [r for r in bundle["relations"] if r["position"] == "name_source"]
    assert link["target"] == metric.reference
    assert metric.hit["asset_id"] == base["asset_id"]
    assert not any(k in str(bundle) for k in ("source_json", "review_ref", "binding_id", "credential_ref"))
    revised = dict(post(p, "read", base)["form"], base=base, name="履约及时率新版")
    key = selector(post(p, "save", revised, "revise-otd"))
    current = post(p, "publish", key, "switch-otd")["base"]
    assert current["revision"] == 2 and current["asset_id"] == base["asset_id"]
    locked = ContextReference(base["asset_id"], metric.exact)
    with pytest.raises(AuthorizationDenied):
        a4.get_context_bundle("m:alice", ConsumerContextQuery((locked,), version=2))
    assert discover(p, "履约及时率新版", "B2_METRIC").exact.digest == current["digest"]


def test_d_graph_and_relational_agree_only_within_the_granted_origin(
        http_graph, ledger, configured, monkeypatch, scenario, host):
    def handler(req):
        res = http_graph.client.post(GRAPH_ROUTE, json=json.loads(req.content), headers=dict(req.headers))
        return reply(res.json(), res.status_code)

    transport(monkeypatch, handler)
    monkeypatch.setattr("test_c1_graph_http.Auth.headers", HEADERS)
    selector = {k: v for k, v in BODY.items() if k != "asset_id"}
    task = resolved(selector, limit=3, asset=dict(id=ASSET, version="1", from_a4=True))
    graph = d2.dispatch(task)
    facts = graph["data"]["c1_graph"]
    assert d3._upstream_block(task["envelope"], graph)["receipt"]["proof"] == facts["proof"]
    assert {n["iri"] for n in facts["nodes"]} == {"urn:A", "urn:B", "urn:C"}
    with pytest.raises(DeError):
        d2.dispatch(resolved(dict(selector, start="urn:D"), limit=3, asset=task["asset"]))
    with pytest.raises(DeError):
        d2.dispatch(resolved(dict(selector, depth=3), limit=3, asset=task["asset"]))
    with pytest.raises(DeError):
        d2.dispatch(resolved(dict(selector, where={"op": "NOT_EXISTS"}), limit=3, asset=task["asset"]))
    ledger.c1.get_source.return_value["revision"] += 1
    with pytest.raises(DeError):
        d2.dispatch(task)

    rt = scenario({"Entry": "ABCD"}, {}, {"next": ("Entry", "Entry", ["AB", "BC", "DC"])},
                  iri=lambda name: "urn:" + name)
    chain = dict(object_item="Entry", subject="urn:A", expand=dict(mode="ALL", path=["next", "next"]))
    result, status = execute(rt, host, chain)
    assert status == 200
    row, = result["data"]["rows"]
    assert (row["subject"], row["related_1"], row["related_2"]) == ("urn:A", "urn:B", "urn:C")
    listing, status = execute(rt, host, dict(object_item="Entry", where=dict(op="EXISTS", path=["next"])))
    assert status == 200
    assert [r["subject"] for r in listing["data"]["rows"]] == ["urn:A", "urn:B", "urn:D"]


@pytest.mark.parametrize(("size", "degree"), [(2, 1), (12, 1), (12, 4)])
def test_per_page_source_read_budget(scenario, host, size, degree):
    roots = [f"F{i:02d}" for i in range(size)]
    targets = [f"P{i}" for i in range(degree)]
    pairs = [(k, t) for k in roots for t in targets]
    rt = scenario({"Plant": roots, "Product": targets}, {"sku": ("Product", {v: v for v in targets})},
                  {"makes": ("Plant", "Product", pairs)})
    query = dict(object_item="Plant", limit=1, where=dict(op="EXISTS", path=["makes"],
                 where=dict(op="TEST", property="sku", operator="eq", value="P0")))
    times = []
    for i in range(11):
        rt.queries.clear()
        start = monotonic()
        result, status = execute(rt, host, query)
        if i:
            times.append((monotonic() - start) * 1000)
        assert status == 200 and len(rt.queries) == 3
        data = result["data"]
        assert data["row_count"] == 1 and data["c2"]["page"]["total"] == size
        assert data["c2"]["has_more"] and data["rows"] == [{"subject": "urn:example:F00"}]
    length = len(json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode())
    print(dict(subjects=size, degree=degree, reads=len(rt.queries), bytes=length,
               p95_ms=round(sorted(times)[ceil(len(times) * .95) - 1], 2)))
