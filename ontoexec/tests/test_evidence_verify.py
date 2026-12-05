"""证据摘要校验（防篡改/防错记）。"""
from __future__ import annotations

import json
import uuid

from app import api, d, store


def _run() -> dict:
    env = {
        "task_id": f"tsk_verify_{uuid.uuid4().hex[:10]}",
        "capability_type": "BASIC_RULE",
        "target": {"asset_id": "asset:supplychain.finished_item"},
        "payload": {"rule_ref": "rule.moq.min_batch", "inputs": {"qty": 120, "min_batch": 100}},
        "correlation_context": {"request_id": "req_verify"},
        "principal_context": {"user_id": "u_manager", "roles": ["manager"]},
    }
    result, status = d.handle(env)
    assert status == 200 and result["status"] == "SUCCESS"
    return result


def test_verify_matches_for_fresh_evidence():
    result = _run()
    out = api.verify_evidence(result["evidence_ref"])
    assert out["matches"] is True
    assert out["recomputed_digest"] == out["result_digest"]
    assert out["execution_id"] == result["execution_id"]


def test_verify_detects_tampered_digest():
    result = _run()
    evidence_id = result["evidence_ref"]
    with store.transaction() as c:
        row = c.execute("SELECT payload FROM de_evidence WHERE evidence_id=?", (evidence_id,)).fetchone()
        original = row["payload"]
        payload = json.loads(original) if isinstance(original, str) else dict(original)
        payload["result_digest"] = "sha256:" + "0" * 64
        c.execute("UPDATE de_evidence SET payload=? WHERE evidence_id=?",
                  (json.dumps(payload, ensure_ascii=False), evidence_id))
    try:
        out = api.verify_evidence(evidence_id)
        assert out["matches"] is False
        assert out["recomputed_digest"] != out["result_digest"]
    finally:
        with store.transaction() as c:
            c.execute("UPDATE de_evidence SET payload=? WHERE evidence_id=?", (original, evidence_id))
