"""D/E graph bridge wire contract and authorization failures."""
from contextlib import contextmanager
from copy import deepcopy
from dataclasses import dataclass
import json

import httpx
import pytest

from app import d, d1, d2, d3, e, resolver
from app import c1_graph_http as bridge
from app.errors import DeError
from app.fg_context import authorization


ASSET = "a" * 32
ROOT = "urn:test:node:FG_A100"
ALT = "urn:test:node:ALT_A101"
PREDICATE = "urn:test:approved-substitute"
SELECTOR = dict(start=ROOT, predicate=PREDICATE, direction="OUT", depth=1)
FACTS = {
    "key": dict(source_id="graph", source_revision=1, resource_id="neo", revision=2,
                mapping_id="a5-graph", mapping_revision=3, generation=1),
    "proof": "b" * 64,
    "observed_at": "2026-12-19T08:00:00+00:00",
    "complete": True,
    "kind": "FACTS",
    "nodes": [dict(iri=ROOT, label="Material", key="FG_A100", properties={}),
              dict(iri=ALT, label="Material", key="ALT_A101", properties={"unit": "kg"})],
    "edges": [dict(iri="urn:test:edge:1", start=ROOT, end=ALT, predicate=PREDICATE)],
}


@dataclass
class Auth:
    headers = {"Authorization": "Bearer signed-app", "X-Delegation-Token": "signed-user",
               "X-Request-ID": "trusted_request", "Cookie": "not-forwarded"}


@pytest.fixture
def configured(monkeypatch):
    monkeypatch.setenv("DE_GRAPH_MODE", "http")
    monkeypatch.setenv("DE_GRAPH_URL", "http://abc.test:9000")
    monkeypatch.setenv("DE_FG_DOWNSTREAM", "integrated")
    current = authorization.set(Auth())
    try:
        yield
    finally:
        authorization.reset(current)


def resolved(payload=None, **overrides):
    return dict({"envelope": {"capability_type": "GRAPH_QUERY", "task_id": "graph-task",
                              "target": {"asset_id": ASSET},
                              "payload": SELECTOR if payload is None else payload},
                 "limit": 2, "timeout_ms": 5000, "asset": {"id": ASSET, "version": "1.0.0"}},
                **overrides)


def transport(monkeypatch, handler):
    # Exercise real httpx request serialization and streaming against a trusted fake ABC route.
    @contextmanager
    def stream(method, url, *, json, headers, timeout, follow_redirects, trust_env):
        assert not follow_redirects and not trust_env and timeout == 5
        with httpx.Client(transport=httpx.MockTransport(handler), trust_env=trust_env) as client:
            with client.stream(method, url, json=json, headers=headers, timeout=timeout) as response:
                yield response

    monkeypatch.setattr(bridge.httpx, "stream", stream)


def reply(payload=FACTS, status=200):
    class ByteStream(httpx.SyncByteStream):
        def __iter__(self):
            yield json.dumps(payload).encode("utf-8")

    return httpx.Response(status, stream=ByteStream())


@pytest.mark.parametrize(('mode', 'typed', 'code'), [
    ('http', True, None), ('http', False, 'INVALID_REQUEST'),
    ('mock', False, None), ('mock', True, 'INVALID_REQUEST'),
    ('off', True, 'CAPABILITY_UNAVAILABLE'),
])
def test_d1_graph_requires_the_configured_selector(monkeypatch, mode, typed, code):
    monkeypatch.setenv('DE_GRAPH_MODE', mode)
    payload = SELECTOR if typed else dict(start={'entity': 'Material', 'id': 'FG_A100'},
                                         relations=['substitute'], depth=1)
    envelope = dict(resolved(payload)['envelope'], correlation_context={'request_id': 'graph-task'},
                    principal_context={'user_id': 'u1', 'tenant_id': '42', 'client_type': 'AGENT'})
    if code is None:
        d1._c_envelope(envelope, {})
    else:
        with pytest.raises(DeError) as error:
            d1._c_envelope(envelope, {})
        assert error.value.code == code
        assert error.value.stage == 'D1'


def test_graph_wire_receipt_and_complete_result(configured, monkeypatch):
    def handler(request):
        assert request.method == "POST"
        assert str(request.url) == "http://abc.test:9000/c1/v1/graph-query"
        assert json.loads(request.content) == dict(SELECTOR, asset_id=ASSET)
        assert request.headers["Authorization"] == "Bearer signed-app"
        assert request.headers["X-Delegation-Token"] == "signed-user"
        assert request.headers["X-Request-ID"] == "trusted_request"
        assert "cookie" not in request.headers
        return reply()

    transport(monkeypatch, handler)
    call = resolved()
    outcome = d2.dispatch(call)
    assert outcome["status"] == "SUCCESS"  # complete even when node count equals the limit
    assert outcome["data"]["c1_graph"] == FACTS
    assert outcome["data"]["rows"][1]["properties"]["unit"] == "kg"
    upstream = d3._upstream_block(call["envelope"], outcome)
    assert upstream["source"] == "GOVERNED_C1_GRAPH"
    assert upstream["receipt"]["proof"] == FACTS["proof"]
    assert e._as_scope({"rows": FACTS["nodes"][:1], "c1_graph": FACTS})["c1_graph"] == FACTS


@pytest.mark.parametrize("payload", [
    dict(SELECTOR, cypher="backend query"), dict(SELECTOR, asset_id=ASSET),
    dict(SELECTOR, depth=True), dict(SELECTOR, depth=9), dict(SELECTOR, direction="out"),
    dict(SELECTOR, start={"entity": "Material", "id": "FG_A100"}),
    dict(SELECTOR, predicate="not an iri"),
])
def test_invalid_payload_never_calls_c1(configured, monkeypatch, payload):
    transport(monkeypatch, lambda request: pytest.fail("invalid request reached C1"))
    with pytest.raises(DeError) as err:
        d2.dispatch(resolved(payload))
    assert err.value.code == "INVALID_REQUEST"


def test_missing_delegation_and_row_obligation_fail_closed(configured, monkeypatch):
    transport(monkeypatch, lambda request: pytest.fail("unauthorized request reached C1"))
    with pytest.raises(DeError, match="row obligations") as err:
        d2.dispatch(resolved(obligations=[{"type": "ROW_FILTER", "scope": {"plantId": ["P1"]}}]))
    assert err.value.code == "AUTHORIZATION_DENIED"
    authorization.set(None)
    with pytest.raises(DeError, match="trusted delegation") as err:
        d2.dispatch(resolved())
    assert err.value.code == "AUTHORIZATION_DENIED"


@pytest.mark.parametrize("status,code", [
    (302, "EXECUTION_ERROR"), (403, "AUTHORIZATION_DENIED"), (404, "CAPABILITY_UNAVAILABLE"),
    (429, "RESOURCE_LIMIT_EXCEEDED"), (502, "EXECUTION_ERROR"), (504, "EXECUTION_TIMEOUT"),
])
def test_upstream_error_is_sanitized(configured, monkeypatch, status, code):
    transport(monkeypatch, lambda _: reply({"secret": "internal-details"}, status))
    with pytest.raises(DeError) as err:
        d2.dispatch(resolved())
    assert err.value.code == code
    assert "internal-details" not in str(err.value)


@pytest.mark.parametrize("field,bad", [
    ("complete", False), ("key", {}), ("edges", []), ("kind", "STRUCTURE"),
    ("proof", "bad"), ("observed_at", "2026-12-19"),
])
def test_malformed_or_incomplete_facts_are_rejected(configured, monkeypatch, field, bad):
    facts = deepcopy(FACTS)
    facts[field] = bad
    transport(monkeypatch, lambda _: reply(facts))
    with pytest.raises(DeError) as err:
        d2.dispatch(resolved())
    assert err.value.code == "EXECUTION_ERROR"


def test_bounded_graph_must_not_be_truncated(configured, monkeypatch):
    transport(monkeypatch, lambda _: reply())
    with pytest.raises(DeError) as err:
        d2.dispatch(resolved(limit=1))
    assert err.value.code == "RESOURCE_LIMIT_EXCEEDED"


def test_default_off_and_missing_http_config_fail_closed(monkeypatch):
    monkeypatch.delenv("DE_GRAPH_MODE", raising=False)
    with pytest.raises(DeError) as err:
        resolver.graph()
    assert err.value.code == "CAPABILITY_UNAVAILABLE"
    monkeypatch.setenv("DE_GRAPH_MODE", "mock")
    assert resolver.graph().adapter_id == "graph"
    monkeypatch.setenv("DE_GRAPH_MODE", "http")
    monkeypatch.delenv("DE_GRAPH_URL", raising=False)
    with pytest.raises(RuntimeError, match="DE_GRAPH_URL"):
        resolver.validate_config()


def test_d_does_not_replay_stored_graph_result(configured, monkeypatch):
    call = resolved()
    env = call["envelope"]
    monkeypatch.setattr(d.d1, "validate", lambda _: call)
    monkeypatch.setattr(d.store, "get_task", lambda _: {
        "envelope": json.dumps(env), "result": '{"status":"SUCCESS","data":"demo"}',
    })
    monkeypatch.setattr(d, "_failed", lambda _, err, *args, **kwargs: {"error": err.code})
    transport(monkeypatch, lambda _: reply(status=403))
    result, status = d._handle(env)
    assert status == 403 and result == {"error": "AUTHORIZATION_DENIED"}
