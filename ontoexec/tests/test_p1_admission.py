"""A published B2 reference cannot select an unrelated handler."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from app import asset_resolver, capabilities_ext, d1, d2
from app.errors import DeError
from app.fg_context import authorization


ASSET = "a" * 32
DIGEST = "b" * 64


@pytest.fixture
def resolve(monkeypatch):
    resolver = asset_resolver.A4AssetResolver("http://a4.invalid")
    body = {
        "level": "EXECUTION_CONTEXT",
        "asset": {"asset_id": ASSET, "kind": "B2_METRIC", "status": "EFFECTIVE",
                  "professional_ref": {"object_id": "demo-so1002-metric"},
                  "version": {"professional_version": "1", "activation_revision": 4}},
        "professional": {"definition_digest": DIGEST},
    }
    monkeypatch.setattr(resolver, "_context", lambda *args: body)
    monkeypatch.setattr(asset_resolver, "configured", lambda: resolver)
    token = authorization.set(object())
    try:
        yield resolver, body
    finally:
        authorization.reset(token)


def request():
    return {"capability_type": "BASIC_METRIC", "target": {"asset_id": ASSET}, "payload": {}}


def test_readable_but_unbound(resolve):
    resolver, body = resolve
    body["asset"]["professional_ref"]["object_id"] = "no-handler"
    item, _ = resolver.context(object(), ASSET, "EXECUTION_CONTEXT")
    with pytest.raises(DeError, match="处理器"):
        d1._c_asset(request(), {})
    assert item["execution_readiness"] == "NOT_READY"


def test_registry_without_implementation(resolve, monkeypatch):
    resolver, _ = resolve
    monkeypatch.setitem(capabilities_ext.B2_METRIC_HANDLERS, "demo-so1002-metric", "not-installed")
    item, _ = resolver.context(object(), ASSET, "EXECUTION_CONTEXT")
    assert item["execution_readiness"] == "NOT_READY"
    with pytest.raises(DeError):
        d1._c_asset(request(), {})


@pytest.mark.parametrize("field,value", [
    ("object_id", "metric-shortage-qty"), ("definition_digest", "invalid"),
])
def test_invalid_professional_evidence(resolve, field, value):
    _, body = resolve
    body["professional"][field] = value
    with pytest.raises(DeError):
        d1._c_asset(request(), {})


@pytest.mark.parametrize("mode", ["rules", "integrated"])
def test_dispatch_rejects_changed_payload_before_adapter(resolve, monkeypatch, mode):
    monkeypatch.setenv("DE_FG_DOWNSTREAM", mode)
    env, ctx = request(), {}
    d1._c_asset(env, ctx)
    env["payload"]["metric_ref"] = "metric.inventory.available"
    monkeypatch.setattr(d2.METRIC, "compute", lambda *a: pytest.fail("unexpected dispatch"))
    with pytest.raises(DeError):
        d2.dispatch({"envelope": env, "asset": ctx["asset"], "limit": 10})


def test_bound_target_cannot_be_replaced(resolve):
    env = request()
    ctx = {}
    d1._c_asset(env, ctx)
    assert ctx["asset"]["handler_ref"] == "metric.demo.so1002-chip-gap"
    env["payload"]["metric_ref"] = "metric.inventory.available"
    with pytest.raises(DeError):
        d1._c_asset(env, {})
    env["target"]["asset_version"] = "2"
    with pytest.raises(DeError):
        d1._c_version(env, ctx)


def test_b2_reference_matches_definition_digest(resolve):
    resolver, _ = resolve
    ref = {"id": ASSET, "version": "1", "contract_revision": DIGEST}
    assert resolver.validate_asset_reference(object(), ref) == "VALID"
    ref["contract_revision"] = "c" * 64
    assert resolver.validate_asset_reference(object(), ref) == "VERSION_INCOMPATIBLE"


@pytest.mark.parametrize(("field", "value"), [
    ("status", "INACTIVE"), ("status", "PENDING"), ("kind", "B2_TERM"),
    ("version", {"professional_version": "1"}),
])
def test_only_effective_exact_executable_assets(resolve, field, value):
    _, body = resolve
    body["asset"][field] = value
    with pytest.raises(DeError):
        d1._c_asset(request(), {})


def test_legacy_binding_mismatch(monkeypatch):
    monkeypatch.setattr(asset_resolver, "configured", lambda: None)
    monkeypatch.setattr(d1, "_assets", lambda: {ASSET: {
        "kind": "B2_RULE", "object_id": "demo-so1002-rule", "status": "EFFECTIVE",
        "version": "1", "digest": DIGEST, "handler_ref": "rule.demo.so1002-review",
    }})
    env = request()
    env.update(capability_type="BASIC_RULE", payload={"rule_ref": "rule.moq.min_batch"})
    with pytest.raises(DeError):
        d1._c_asset(env, {})


def test_legacy_knowledge_cannot_be_used_as_metric(monkeypatch):
    monkeypatch.setattr(asset_resolver, "configured", lambda: None)
    monkeypatch.setattr(d1, "_assets", lambda: {ASSET: {
        "kind": "B2_TERM", "status": "EFFECTIVE", "version": "1",
    }})
    with pytest.raises(DeError):
        d1._c_asset(request(), {})


def test_candidate_match_is_exact_and_never_dispatches():
    from app.b2_binding import Candidate, Support

    now = datetime.now(UTC)
    candidate = Candidate("BASIC_METRIC", "demo-so1002-metric", "1", DIGEST,
                          "amount-v1", "amount-by-project", ("project@2",))
    proof = Support(candidate, "metric.demo.so1002-chip-gap", "v1", now + timedelta(minutes=1))
    assert proof.matches(candidate, now)
    for changed in (replace(candidate, digest="c" * 64), replace(candidate, version="2"),
                    replace(candidate, dependencies=("project@3",)), replace(candidate, inputs="units"),
                    replace(candidate, output="count"), replace(candidate, capability="BASIC_RULE")):
        assert not proof.matches(changed, now)
    assert not proof.matches(candidate, proof.expires_at)
    assert not replace(proof, handler="other").matches(candidate, now)
