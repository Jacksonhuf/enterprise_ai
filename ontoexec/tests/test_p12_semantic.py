"""Set query receipts through the existing D execution and C2 HTTP adapters."""
from types import SimpleNamespace

import pytest

from app import adapters_http, store
from app.errors import DeError
from app.fg_execution_response import project_direct_execution

from test_d1_abc import host
from backend.tests.contract.test_p12_sets import EVIDENCE, factory, iri, repairs, runtime, scenario
from cognitive_platform.c2_http import mount_c2_http


def providers(rt):
    return SimpleNamespace(c2_query=rt.service, c2_status=rt.service.get_runtime_status)


def context_reader(rt):
    ref, deps = rt.active.ref, rt.active.dependencies
    item = dict(professional_content=dict(package_digest=deps.model_digest,
                                          activation_revision=deps.lifecycle_revision),
                execution_readiness="READY", execution=dict(config_ref=ref.model_dump()))
    return SimpleNamespace(context=lambda *args: (item, deps.model_version))


def execute(rt, host, query, **options):
    ref = rt.active.ref
    payload = dict(query_ir=dict(config=ref.model_dump(), query=dict(query_version=2, **query), call_id="fg"))
    return host(providers(rt), context_reader(rt), EVIDENCE, "RELATIONAL_SEMANTIC_QUERY", dict(asset_id=ref.key.asset_id),
                payload, **options)


def test_factory_d1_to_d3_pagination_and_evidence(factory, host):
    intent = dict(factory.detail, limit=1)
    result, code = execute(factory, host, intent, task_id="set-first")
    assert code == 200, result
    assert result["status"] == "PARTIAL"
    page = project_direct_execution(result)["result"]["c2"]["page"]
    record = store.get_evidence(result["evidence_ref"])
    assert record["c2"]["page"] == page and len(record["c2"]["reads"]) == 4
    assert page["grain"] == "PATH" and page["total"] == 2
    assert result["data"]["rows"] == [dict(subject=iri("A"), related_1=iri("X"), product="P-1")]
    assert execute(factory, host, intent, task_id="set-first")[1] != 200
    other, code = execute(factory, host, dict(intent, cursor=page["next_cursor"]))
    assert code == 200 and other["status"] == "SUCCESS", other
    assert other["data"]["rows"][0]["subject"] == iri("C")
    factory.batch = "next"
    changed, code = execute(factory, host, dict(intent, cursor=page["next_cursor"]))
    assert code == 409 and changed["error"]["code"] == "VERSION_INCOMPATIBLE"
    factory.coverage = None
    missing, code = execute(factory, host, dict(object_item="Factory", where=dict(
        factory.product, op="NOT_EXISTS", name=None)))
    assert code == 409 and missing["error"]["code"] == "VERSION_INCOMPATIBLE"


@pytest.fixture
def http_read(monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    def read(rt, query, change=None):
        app = FastAPI()
        mount_c2_http(app, providers(rt), SimpleNamespace(a4_evidence=lambda _: EVIDENCE))
        deps = rt.active.dependencies
        asset = dict(from_a4=True, config_ref=rt.active.ref.model_dump(), digest=deps.model_digest,
                     activation_revision=deps.lifecycle_revision, version=deps.model_version)
        ctx = dict(limit=2, asset=asset, call_id="test-call")
        with TestClient(app) as client:
            def post(url, **kwargs):
                response = client.post("/c2/v1/semantic-query", json=kwargs["json"])
                if change:
                    data = response.json()
                    change(data)
                    return adapters_http.httpx.Response(200, json=data)
                return response

            monkeypatch.setattr(adapters_http.httpx, "post", post)
            payload = dict(query_ir=dict(config=asset["config_ref"], call_id="fg", query=dict(query_version=2, **query)))
            return adapters_http.HttpC2Adapter("http://unused.invalid").execute(payload, ctx)

    return read


def test_factory_http_and_internal_receipts_agree(factory, http_read, host):
    query = dict(factory.intent, limit=1)
    result = http_read(factory, query)
    direct, code = execute(factory, host, query)
    assert code == 200
    assert result["c2"]["page"] == direct["data"]["c2"]["page"]
    assert result["rows"] == direct["data"]["rows"]
    cursor = result["c2"]["page"]["next_cursor"]
    assert http_read(factory, dict(query, cursor=cursor))["rows"][0]["subject"] == iri("C")
    assert http_read(factory, dict(factory.intent, operation="COUNT"))["rows"] == [dict(count="2")]
    for change in (lambda d: d["meta"].pop("page"), lambda d: d["meta"]["page"].update(total=0),
                   lambda d: d["rows"][0].update(extra="unexpected"),
                   lambda d: d["meta"]["reads"][0].pop("query_digest"),
                   lambda d: d["meta"]["model"].update(version="v9"),
                   lambda d: d["meta"]["page"].update(query_digest="0" * 64)):
        with pytest.raises(DeError):
            http_read(factory, query, change)
    factory.coverage = None
    with pytest.raises(DeError) as err:
        http_read(factory, dict(object_item="Factory", where=dict(factory.product, name=None, op="NOT_EXISTS")))
    assert err.value.detail["reason"] == "COVERAGE_REQUIRED"


def test_repair_cross_transport_continuation(repairs, host, http_read):
    first = http_read(repairs, repairs.detail)
    assert first["row_count"] == 2 and first["c2"]["has_more"]
    page = first["c2"]["page"]
    assert page["grain"] == "PATH" and page["total"] == 4
    rest, code = execute(repairs, host, dict(repairs.detail, cursor=page["next_cursor"], limit=2))
    assert code == 200 and rest["status"] == "SUCCESS", rest
    assert first["rows"] + rest["data"]["rows"] == repairs.run(**repairs.detail)["rows"]
    assert len(store.get_evidence(rest["evidence_ref"])["c2"]["reads"]) == 5


def test_f_host_sample_uses_existing_envelope_and_new_key_per_page(factory, host, monkeypatch, tmp_path):
    from fastapi.testclient import TestClient
    from app import asset_resolver, c2_inproc, fg_api, fg_idempotency, resolver
    from test_fg_direct_execution_contract import BODY, HEADERS, _callback

    monkeypatch.setenv("COGNARA_SERVICE_TOKEN", HEADERS["Authorization"].split()[1])
    monkeypatch.setenv("DE_FG_URL", "http://callback.invalid")
    monkeypatch.setattr(fg_idempotency, "DATA_DIR", tmp_path)
    monkeypatch.setattr(fg_api, "flush_event_outbox", lambda *_: None)
    monkeypatch.setattr(fg_api, "deliver_staged_completion_events", lambda *_: None)
    monkeypatch.setattr(fg_api.httpx, "post", _callback([]))
    monkeypatch.setattr(asset_resolver, "configured", lambda: context_reader(factory))
    ref = factory.active.ref
    query = dict(factory.intent, query_version=2, limit=1)
    body = dict(BODY, target=dict(asset_id=ref.key.asset_id), capability_type="RELATIONAL_SEMANTIC_QUERY",
                payload=dict(query_ir=dict(config=ref.model_dump(), query=query, call_id="sample")))
    c2_inproc.configure(providers(factory), evidence_for=lambda auth:
                        EVIDENCE if auth.native_principal()["user_id"] == "u1" else None)
    try:
        with TestClient(fg_api.app) as client:
            def submit(key):
                return client.post("/internal/v1/executions", json=body,
                                   headers={**HEADERS, "Idempotency-Key": key})

            first = submit("factory-1")
            assert first.status_code == 200, first.text
            data = first.json()
            assert data["status"] == "PARTIAL" and data["result"]["rows"][0]["subject"] == iri("A")
            assert submit("factory-1").status_code == 409
            query["cursor"] = data["result"]["c2"]["page"]["next_cursor"]
            second = submit("factory-2")
            assert second.status_code == 200 and second.json()["result"]["rows"][0]["subject"] == iri("C")
            monkeypatch.setattr(resolver, "g1", lambda: SimpleNamespace(decide=lambda *_: dict(
                decision="ALLOW", obligations=[dict(type="unhandled")])))
            assert submit("factory-3").status_code == 403
            assert len(factory.queries) == 10
    finally:
        c2_inproc.reset()


@pytest.mark.parametrize(("fixture", "sample", "total", "expected"), [
    ("factory", 0, 2, ["A", "C"]),
    ("repairs", 1, 4, ["North", "North", "North", "West"]),
])
def test_handoff_queries_use_published_schema_and_round_trip(request, fixture, sample, total, expected, http_read):
    import json
    from pathlib import Path
    import re
    from jsonschema import Draft202012Validator

    root = Path(__file__).resolve().parents[2]
    document = (root / "ontoexec/docs/workbench-v0.14/P1-semantic-query.md").read_text(encoding="utf-8")
    schema = root / "modules/ontologymodel/contracts/c2.semantic-query.v2.schema.json"
    validator = Draft202012Validator(json.loads(schema.read_text(encoding="utf-8")))
    query = json.loads(re.findall(r"```json\s*([\s\S]*?)```", document)[sample])
    validator.validate(query)
    assert query.pop("query_version") == 2
    rt = request.getfixturevalue(fixture)
    first = http_read(rt, query)
    assert first["c2"]["page"]["total"] == total
    last = http_read(rt, dict(query, cursor=first["c2"]["page"]["next_cursor"]))
    assert not last["c2"]["has_more"]
    assert [r["subject"] for r in first["rows"] + last["rows"]] == list(map(iri, expected))
