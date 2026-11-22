"""场景用例集：SC-001 … SC-024，对应 03_场景验证方案。

python tests/test_scenarios.py
每条用例同时校验四件事（缺一不算过）：
  1. status 正确
  2. 值正确
  3. 证据完整（steps 非空、含版本三元组）
  4. 规则命中可查（规则类）
"""
from __future__ import annotations

import json
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402

from app import bootstrap  # noqa: E402
from app.api import app  # noqa: E402

CASES = json.loads((Path(__file__).parent / "sc_cases.json").read_text(encoding="utf-8"))
client = TestClient(app)

PASS = 0
FAILS: list[str] = []


def chk(cond: bool, cid: str, msg: str) -> None:
    global PASS
    if cond:
        PASS += 1
    else:
        FAILS.append(f"{cid} {msg}")


def _eq(actual, expected) -> bool:
    """数值容差：上游库里是 REAL，JSON 里可能是 180.0 或 "180.0"。"""
    if actual == expected:
        return True
    try:
        return abs(float(actual) - float(expected)) < 1e-9
    except (TypeError, ValueError):
        return False


def dig(obj, path: str):
    cur = obj
    for part in path.split("."):
        if isinstance(cur, list):
            cur = cur[int(part)]
        elif isinstance(cur, dict):
            cur = cur.get(part)
        else:
            return None
        if cur is None:
            return None
    return cur


def envelope(case: dict, task_id: str) -> dict:
    return {
        "task_id": task_id,
        "capability_type": case["capability_type"],
        "target": {"asset_id": case["asset"]},
        "payload": case["payload"],
        "execution_options": {"limit": 50, "timeout_ms": 5000},
        "correlation_context": {"request_id": f"req_{case['id']}"},
        "principal_context": {"user_id": "u_manager", "roles": ["manager"],
                              "application_id": "sc-suite"},
    }


def run_case(case: dict) -> None:
    cid = case["id"]
    exp = case["expect"]
    tid = f"tsk_{cid.lower()}_{uuid.uuid4().hex[:6]}"
    r = client.post("/d/v1/tasks", json=envelope(case, tid))
    body = r.json()

    chk(body.get("status") == exp["status"], cid,
        f"status 期望 {exp['status']} 实际 {body.get('status')} err={body.get('error')}")
    if exp["status"] == "FAILED":
        chk((body.get("error") or {}).get("code") == exp.get("error_code"), cid,
            f"错误码期望 {exp.get('error_code')} 实际 {(body.get('error') or {}).get('code')}")
        return

    data = body.get("data") or {}
    if "data_value" in exp:
        chk(data.get("value") == exp["data_value"], cid,
            f"value 期望 {exp['data_value']} 实际 {data.get('value')}")
    if "data_path" in exp:
        actual = dig(data, exp["data_path"])
        chk(_eq(actual, exp["equals"]), cid,
            f"{exp['data_path']} 期望 {exp['equals']} 实际 {actual}")
    if "min_rows" in exp:
        n = data.get("row_count", 0)
        chk(n >= exp["min_rows"], cid, f"row_count 期望 ≥{exp['min_rows']} 实际 {n}")
    if "rows_field" in exp:
        rf = exp["rows_field"]
        rows = data.get("rows") or []
        chk(bool(rows) and all(_eq(dig(r, rf["path"]), rf["equals"]) for r in rows), cid,
            f"rows.{rf['path']} 应全为 {rf['equals']}")

    # 证据完整性
    ev = client.get(f"/d/v1/evidence/{body['evidence_ref']}").json()
    chk(bool(ev.get("steps")), cid, "证据缺 steps")
    chk(bool(ev.get("asset", {}).get("version")), cid, "证据缺资产版本")
    chk(bool(ev.get("mapping_version")), cid, "证据缺 mapping_version")
    chk(str(ev.get("result_digest", "")).startswith("sha256:"), cid, "证据缺 digest")
    if case["capability_type"] in ("BASIC_RULE", "BASIC_METRIC"):
        chk(bool(ev.get("rules_applied")), cid, "规则/指标证据缺 rules_applied")

    # 幂等
    if exp.get("idempotent"):
        again = client.post("/d/v1/tasks", json=envelope(case, tid)).json()
        chk(again["execution_id"] == body["execution_id"], cid, "幂等失效：execution_id 不一致")


def main() -> int:
    bootstrap.ensure()
    for case in CASES:
        try:
            run_case(case)
        except Exception as e:  # noqa: BLE001
            FAILS.append(f"{case['id']} 抛异常: {e}")

    total = len(CASES)
    print(f"用例 {total} 条 · 断言 PASS {PASS} 项")
    if FAILS:
        print(f"FAIL {len(FAILS)} 项：")
        for f in FAILS:
            print("  -", f)
        return 1
    print("ALL GREEN")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

