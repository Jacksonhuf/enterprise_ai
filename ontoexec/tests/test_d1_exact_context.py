"""D1 保留受信 A4 EXECUTION_CONTEXT 的精确引用（#391 报告指出的缺口）。"""
from __future__ import annotations

from app import asset_resolver, d1
from app.fg_context import authorization

ASSET = "a" * 32
DIGEST = "b" * 64
CONFIG_DIGEST = "c" * 64


class FakeA4:
    def context(self, auth, asset_id, level):
        return {
            "asset_id": asset_id,
            "resolved_version": "1.2.0",
            "professional_content": {
                "asset_name": "供应链资产",
                "package_digest": DIGEST,
                "activation_revision": 7,
            },
            "execution": {
                "config_ref": {
                    "key": {"asset_id": asset_id, "mapping_id": "mapping-abc"},
                    "revision": 3,
                    "digest": CONFIG_DIGEST,
                },
                "version_compatibility": {"proof_ref": "proof-1"},
            },
            "execution_readiness": "READY",
        }, "1.2.0"


def test_d1_keeps_exact_mapping_config_and_proof(monkeypatch):
    monkeypatch.setattr(asset_resolver, "configured", lambda: FakeA4())
    token = authorization.set(object())
    try:
        ctx = {}
        env = {"target": {"asset_id": ASSET}, "capability_type": "BASIC_RULE",
               "payload": {}, "correlation_context": {}, "principal_context": {}}
        d1._c_asset(env, ctx)
    finally:
        authorization.reset(token)

    asset = ctx["asset"]
    assert asset["digest"] == DIGEST
    assert asset["activation_revision"] == 7
    assert asset["mapping_id"] == "mapping-abc"
    assert asset["config_ref"]["revision"] == 3
    assert asset["runtime_config_version"] == "3"
    assert asset["compatibility_proof"] == "proof-1"


def test_d1_uses_a4_compatibility_reference(monkeypatch):
    class ReferenceA4(FakeA4):
        def context(self, auth, asset_id, level):
            item, version = super().context(auth, asset_id, level)
            item["execution"].pop("version_compatibility", None)
            item["execution"]["references"] = {
                "compatibility_ref": "preprod-c2-compat.abcd",
            }
            return item, version

    monkeypatch.setattr(asset_resolver, "configured", lambda: ReferenceA4())
    token = authorization.set(object())
    try:
        ctx = {}
        env = {"target": {"asset_id": ASSET}, "capability_type": "BASIC_RULE",
               "payload": {}, "correlation_context": {}, "principal_context": {}}
        d1._c_asset(env, ctx)
    finally:
        authorization.reset(token)
    assert ctx["asset"]["compatibility_proof"] == "preprod-c2-compat.abcd"


def test_d1_without_trusted_context_fails_closed(monkeypatch):
    monkeypatch.setattr(asset_resolver, "configured", lambda: FakeA4())
    try:
        d1._c_asset({"target": {"asset_id": ASSET}, "capability_type": "BASIC_RULE",
                     "payload": {}}, {})
    except Exception as exc:  # noqa: BLE001
        assert getattr(exc, "code", "") == "ASSET_UNAVAILABLE"
    else:
        raise AssertionError("缺少受信上下文时必须拒绝")

def test_d1_selects_mapping_by_payload_hint(monkeypatch):
    class MultiA4(FakeA4):
        def context(self, auth, asset_id, level):
            item, version = super().context(auth, asset_id, level)
            item["execution"]["candidates"] = [
                {"mapping_id": "mapping-a", "config_ref": {"key": {"asset_id": asset_id, "mapping_id": "mapping-a"}, "revision": 1}},
                {"mapping_id": "mapping-b", "config_ref": {"key": {"asset_id": asset_id, "mapping_id": "mapping-b"}, "revision": 2}},
            ]
            return item, version
    monkeypatch.setattr(asset_resolver, "configured", lambda: MultiA4())
    token = authorization.set(object())
    try:
        ctx = {}
        env = {"target": {"asset_id": ASSET}, "capability_type": "BASIC_RULE",
               "payload": {"mapping_id": "mapping-b"}, "correlation_context": {}, "principal_context": {}}
        d1._c_asset(env, ctx)
    finally:
        authorization.reset(token)
    assert ctx["asset"]["mapping_id"] == "mapping-b"
    assert ctx["asset"]["config_ref"]["revision"] == 2


def test_d1_ambiguous_candidates_fail_closed(monkeypatch):
    class MultiA4(FakeA4):
        def context(self, auth, asset_id, level):
            item, version = super().context(auth, asset_id, level)
            item["execution"]["candidates"] = [
                {"mapping_id": "mapping-a"}, {"mapping_id": "mapping-b"},
            ]
            return item, version
    monkeypatch.setattr(asset_resolver, "configured", lambda: MultiA4())
    token = authorization.set(object())
    try:
        d1._c_asset({"target": {"asset_id": ASSET}, "capability_type": "BASIC_RULE", "payload": {}}, {})
    except Exception as exc:  # noqa: BLE001
        assert getattr(exc, "code", "") == "ASSET_UNAVAILABLE"
    else:
        raise AssertionError("候选不唯一时必须拒绝")
    finally:
        authorization.reset(token)
