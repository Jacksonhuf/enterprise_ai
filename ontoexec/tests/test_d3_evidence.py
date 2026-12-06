"""D3 证据保留受信执行引用。"""
from __future__ import annotations

from app import d3, store

ASSET = "a" * 32


def test_evidence_carries_mapping_and_proof():
    resolved = {
        "envelope": {"capability_type": "BASIC_RULE", "payload": {},
                     "correlation_context": {}, "principal_context": {"user_id": "u1"}},
        "asset": {"id": ASSET, "version": "1.2.0", "digest": "b" * 64,
                  "mapping_id": "m1", "runtime_config_version": "3",
                  "compatibility_proof": "proof-1", "activation_revision": 7},
        "asset_kind": "B1",
        "obligations": [],
    }
    out = d3.record(resolved, {"execution_id": "exe_x", "data": {"v": 1}, "steps": []}, "tsk_x")
    ev = store.get_evidence(out["evidence_id"])
    assert ev["asset"]["mapping_id"] == "m1"
    assert ev["asset"]["activation_revision"] == 7
    assert ev["mapping_id"] == "m1"
    assert ev["config_ref"] == "3"
    assert ev["compatibility_proof"] == "proof-1"
