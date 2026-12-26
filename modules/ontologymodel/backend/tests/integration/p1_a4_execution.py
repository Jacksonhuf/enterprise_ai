"""Explicit isolated cross-project acceptance with the existing D repair fixtures."""

import pytest
from fastapi.testclient import TestClient

from test_d2_program import selector, term_post
from test_d3_method import api, host, metrics, path, publish, published, repair, storage, supply, support
from cognitive_platform.domains.a_assets.a4_consumer_v2 import BundleRequest, REVISION
from cognitive_platform.composition import TrustedHttpRuntime, compose_api

pytestmark = pytest.mark.parametrize("published", [support], indirect=True)


def read(p, uid, steps=(), depth=1):
    data = dict(contract_revision=REVISION, references=[dict(asset_id=uid, steps=list(steps))], depth=depth)
    doc = p.providers.a4.get_context_bundle("m:alice", BundleRequest.model_validate(data).query())
    with TestClient(compose_api(p.providers, TrustedHttpRuntime(lambda r: "m:alice", lambda t: None))) as client:
        resp = client.post("/api/a4/context-bundle", json=data)
        assert resp.status_code == 200, resp.text
        assert resp.json()["contents"] == doc["contents"]
    return doc


def test_method_and_metrics(path):
    p = path
    doc = read(p, p.method_base["asset_id"], ["review"], 2)
    steps = doc["contents"][0]["content"]["steps"]
    assert [s["id"] for s in steps] == ["rate", "check", "review"]
    local = read(p, p.method_base["asset_id"], ["check"], 0)
    assert [s["id"] for s in local["contents"][0]["content"]["steps"]] == ["rate", "check"]
    assert steps[-1]["results"][0]["sources"][0]["expected_outcome"] == "UNSATISFIED"
    assert steps[1]["results"][0]["sources"][0]["row_bindings"] == {"d0": "park"}
    assert not p.reads
    uid = steps[0]["results"][0]["target"]["asset_id"]
    rules = read(p, p.rule_base["asset_id"])
    rule = rules["contents"][0]["content"]
    assert rule["input_status"] == "DESCRIBED" and len(rule["conclusions"]) == 4
    dep, = [edge for edge in rules["relations"] if edge["target"]["asset_id"] == uid]
    assert dep["input_bindings"] == [dict(start="start", end="end", d0="park")]
    doc = read(p, uid)
    inputs = doc["contents"][0]["content"]
    assert inputs["window"]["groups"] == [[], ["d0"]]
    assert {e["target"]["exact"]["iri"] for e in doc["relations"]} == {
        "urn:test:" + field for field in ("Ticket", "ticket", "onTime", "park", "due")
    }
    assert not p.reads
    rates = p.call("rate")["evidence_ref"]
    assert p.call("check", [rates])["data"]["outcome"] == "UNSATISFIED"
    assert len(p.reads) == 1


def test_results(repair):
    p = repair
    base = publish(p, p.form, "direct")
    doc = read(p, base["asset_id"])
    assert doc["contents"][0]["content"]["window"]["mode"] == "RESULT"
    hidden = ("plant_id", "source_json", "review_ref", "mapping_id", "source_id", "period_start")
    assert all(k not in str(doc) for k in hidden)
    assert not p.reads


def test_alias_to_reviewed_input(repair):
    p = repair
    metric = publish(p, p.facts, "facts")
    selection = dict(subject=p.facts["subject"], domain=p.facts["domain"])
    options = term_post(p, "name-candidates", selection, user="direct")["items"]
    source, = [it["name_source"] for it in options if it["name_source"]["kind"] == "METRIC"]
    draft = term_post(p, "save", dict(selection, kind="B2_TERM", name_source=source,
                                      aliases=["准时完工率"]), "alias", user="direct")
    term = term_post(p, "publish", selector(draft), "alias-pub", user="direct")["base"]
    doc = read(p, term["asset_id"])
    assert doc["contents"][0]["content"]["target_kind"] == "METRIC"
    link, = [e for e in doc["relations"] if e["position"] == "name_source"]
    assert link["target"]["asset_id"] == metric["asset_id"]
    target, = [row for row in doc["contents"] if row["reference"] == link["target"]]
    assert target["content"]["window"]["dimensions"][0]["label"] == "园区"
    assert not p.reads
