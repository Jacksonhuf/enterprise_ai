"""Isolated A4/B2 professional read and bounded C2 projection through D1/D2/D3."""

from dataclasses import replace
from importlib.util import find_spec
from types import SimpleNamespace
from unittest import SkipTest
from uuid import uuid4

import pytest

from app import asset_resolver, c2_inproc, d, d3, resolver, store
from app.fg_context import authorization

# Both unittest discovery (D alone) and pytest (joint suite) import this fixture.
if find_spec("cognitive_platform") is None:
    raise SkipTest("Cross-module tests require the ABC source path")

from backend.tests.contract.test_p52_metric_publication import (
    api, metrics, post, published, selector, storage, supply,
)
from backend.tests.contract.test_d1_projection import project, runtime
from backend.tests.unit.test_be10_c2_runtime import EVIDENCE, KEY, S1
from cognitive_platform.domains.a_assets.a4_model import ContextLevel


@pytest.fixture
def host(monkeypatch, tmp_path):
    monkeypatch.setattr(store, "PLATFORM_DB", tmp_path / "execution.db")
    monkeypatch.setattr(d3, "audit", lambda *_: None)
    store.init()
    monkeypatch.setenv("DE_FG_DOWNSTREAM", "integrated")
    monkeypatch.setenv("DE_C2_MODE", "inproc")
    monkeypatch.setattr(resolver, "g1", lambda: SimpleNamespace(decide=lambda *args: {"decision": "ALLOW"}))

    def run(port, reader, token, cap, target, payload, *, step=None, task_id=None):
        monkeypatch.setattr(asset_resolver, "configured", lambda: reader)
        c2_inproc.configure(port)
        trace = authorization.set(token)
        proof = c2_inproc.evidence_var.set(token)
        try:
            return d.handle(dict(task_id=task_id or uuid4().hex, capability_type=cap, target=target, payload=payload,
                                 principal_context=dict(user_id="alice", application_id="workbench"),
                                 correlation_context=dict(request_id=task_id or uuid4().hex)), step=step)
        finally:
            c2_inproc.reset()
            c2_inproc.evidence_var.reset(proof)
            authorization.reset(trace)

    return run


def test_published_metric_consumed_from_authorized_context(published, host):
    p = published
    doc = post(p, "save", p.form, "metric")
    base = post(p, "publish", selector(doc), "activate")["base"]
    calls = []

    class Reader(asset_resolver.A4AssetResolver):
        def _context(self, evidence, uid, level):
            calls.append((uid, level))
            return p.providers.a4.get_context(evidence, uid, level=ContextLevel(level))

    def read(token, request):
        assert token == "m:alice" and request.metric.digest == base["digest"]
        return SimpleNamespace(value="75.00", evidence_ref="isolated-c2")

    port = replace(p.providers, c2_result=read)
    target = dict(asset_id=base["asset_id"], asset_version=str(base["revision"]))
    result, status = host(port, Reader("http://unused.invalid"), "m:alice", "BASIC_METRIC", target,
                          {"parameters": {}})
    assert status == 200, result
    assert result["data"]["value"] == "75.00"
    assert (base["asset_id"], "EXECUTION_CONTEXT") in calls
    p.authority.live = False
    assert host(port, Reader("http://unused.invalid"), "m:alice", "BASIC_METRIC", target,
                {"parameters": {}})[1] != 200


def test_exact_config_and_linked_columns(project, runtime, host):
    status = runtime.service.get_runtime_status(EVIDENCE, KEY)
    ref = status.ref.model_dump()
    deps = status.dependencies
    item = dict(professional_content=dict(package_digest=deps.model_digest,
                                          activation_revision=deps.lifecycle_revision),
                execution_readiness="READY", execution=dict(config_ref=ref))
    reader = SimpleNamespace(context=lambda *args: (item, deps.model_version))
    ports = SimpleNamespace(c2_query=runtime.service, c2_status=runtime.service.get_runtime_status)

    def query(config):
        intent = dict(object_item="urn:test:Order",
                      select=[dict(name="flag", path=["flag"]), dict(name="other", path=["related", "flag"])],
                      filters=[dict(property="flag", operator="eq", value=True)])
        return host(ports, reader, EVIDENCE, "RELATIONAL_SEMANTIC_QUERY", dict(asset_id=KEY.asset_id),
                    dict(query_ir=dict(config=config, query=intent, call_id="go-1")))

    result, code = query(ref)
    assert code == 200, result
    assert result["data"]["rows"] == [dict(subject=S1, flag="true", other="false")]
    record = store.get_evidence(result["evidence_ref"])
    assert len(record["c2"]["reads"]) == 3 and record["mapping_revision"] == deps.mapping_revision
    assert query(dict(ref, revision=999))[1] == 409


def test_http_projection_matches_internal_shape(project, runtime, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from cognitive_platform.c2_http import mount_c2_http
    from app import adapters_http

    app = FastAPI()
    providers = SimpleNamespace(c2_query=runtime.service, c2_status=runtime.service.get_runtime_status)
    mount_c2_http(app, providers, SimpleNamespace(a4_evidence=lambda _: EVIDENCE))
    status = runtime.service.get_runtime_status(EVIDENCE, KEY)
    ctx = dict(limit=1, asset=dict(config_ref=status.ref.model_dump(), from_a4=True), call_id="abc:1")
    payload = dict(query_ir=dict(object_item="order",
                                 select=[dict(name="owner", path=["related"]), dict(name="flag", path=["flag"])]))
    with TestClient(app) as client:
        monkeypatch.setattr(adapters_http.httpx, "post", lambda url, **kw: client.post(
            "/c2/v1/semantic-query", json=kw["json"]))
        out = adapters_http.HttpC2Adapter("http://unused.invalid").execute(payload, ctx)
        assert out["c2"]["has_more"] and len(out["rows"]) == 1
        assert out["rows"][0]["subject"] == S1 and len(out["c2"]["reads"]) == 3
