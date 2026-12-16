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


def test_evidence_carries_mapping_revision_and_receipts():
    resolved = {
        "envelope": {"capability_type": "BASIC_RULE", "payload": {},
                     "correlation_context": {}, "principal_context": {"user_id": "u1"}},
        "asset": {"id": ASSET, "version": "1.2.0", "mapping_id": "m1",
                  "mapping_version": "m1", "runtime_config_version": "3",
                  "compatibility_proof": "proof-1", "activation_revision": 7},
        "asset_kind": "B1",
        "obligations": [],
    }
    receipts = [
        {"call_id": "c1", "mapping_revision": 2, "scope_ref": "scope-1"},
        {"call_id": "c2", "mapping_revision": 2, "scope_ref": "scope-1"},
    ]
    out = d3.record(resolved, {
        "execution_id": "exe_x", "data": {"detail": {"c2_receipts": receipts}},
        "steps": [],
    }, "tsk_x")
    ev = store.get_evidence(out["evidence_id"])
    assert ev["mapping_version"] == "2"
    assert ev["mapping_revision"] == 2
    assert ev["scope_ref"] == "scope-1"
    assert ev["c2"] == receipts


def test_evidence_carries_fg_correlation():
    correlation = {
        "request_id": "req-1",
        "application_id": "app-1",
        "execution_namespace": "svc-1",
        "application_release_id": "release-1",
        "turn_id": "turn-1",
        "assistant_message_id": "message-1",
        "tool_call_id": "tool-1",
        "plan_step_key": "step-1",
    }
    resolved = {
        "envelope": {
            "capability_type": "BASIC_RULE", "payload": {},
            "correlation_context": correlation,
            "principal_context": {"user_id": "u1"},
        },
        "asset": {"id": ASSET, "version": "1.2.0", "digest": "b" * 64,
                  "mapping_id": "m1", "runtime_config_version": "3",
                  "compatibility_proof": "proof-1", "activation_revision": 7},
        "asset_kind": "B1",
        "obligations": [],
    }
    out = d3.record(resolved, {"execution_id": "exe_x", "data": {"v": 1}, "steps": []}, "tsk_x")
    ev = store.get_evidence(out["evidence_id"])
    assert ev["correlation"] == correlation
