"""证据比对（D3/G2 对账的 D/E 侧接口）。"""
from __future__ import annotations

from app import api, d3

ASSET = "a" * 32


def _record(data):
    resolved = {
        "envelope": {"capability_type": "BASIC_RULE", "payload": {},
                     "correlation_context": {}, "principal_context": {"user_id": "u1"}},
        "asset": {"id": ASSET, "version": "1.2.0", "digest": "b" * 64,
                  "mapping_id": "m1", "runtime_config_version": "3",
                  "compatibility_proof": "p1", "activation_revision": 7},
        "asset_kind": "B1", "obligations": [],
        "policy_id": "pol-1",
    }
    out = d3.record(resolved, {"execution_id": "exe", "data": data, "steps": []}, "tsk-1")
    return out["evidence_id"]


def test_same_identity_and_data_matches():
    a, b = _record({"v": 1}), _record({"v": 1})
    out = api.compare_evidence(a, other=b)
    assert out["matches"] is True


def test_different_result_is_reported():
    a, b = _record({"v": 1}), _record({"v": 2})
    out = api.compare_evidence(a, other=b)
    assert out["matches"] is False
    assert any(d["field"] == "result_digest" for d in out["differences"])
