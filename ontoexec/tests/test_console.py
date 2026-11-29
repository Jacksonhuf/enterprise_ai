"""控制台与可核查性验收：校验清单 / 重放 / 原始数据核对。

python tests/test_console.py
"""
from __future__ import annotations

import os
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402

from app import bootstrap  # noqa: E402
from app.api import app  # noqa: E402

client = TestClient(app)
PASS = 0
FAILS: list[str] = []


def chk(cond: bool, msg: str) -> None:
    global PASS
    if cond:
        PASS += 1
    else:
        FAILS.append(msg)


def env(**kw) -> dict:
    base = {
        "task_id": f"tsk_console_{uuid.uuid4().hex[:8]}",
        "capability_type": "BASIC_RULE",
        "target": {"asset_id": "asset:supplychain.customer_order"},
        "payload": {"rule_ref": "rule.atp.can_commit",
                    "inputs": {"qty": 180, "available": 20,
                               "earliest": "2026-04-10", "requested_date": "2026-04-10"}},
        "execution_options": {"limit": 20, "timeout_ms": 5000},
        "correlation_context": {"request_id": "req_c"},
        "principal_context": {"user_id": "u_manager", "roles": ["manager"]},
    }
    base.update(kw)
    return base


def t_console_page() -> None:
    r = client.get("/console")
    chk(r.status_code == 200, "控制台页面打不开")
    chk("先检查一遍" in r.text and "数据核对" in r.text, "控制台缺关键区块")
    chk("没有找到符合条件的记录" in r.text, "控制台缺EMPTY业务文案")
    chk("结果不完整" in r.text, "控制台缺PARTIAL业务文案")
    chk("数据时点" in r.text, "控制台缺数据时点")
    chk("拆成多步查询后对比汇总" in r.text, "控制台缺PLAN业务文案")


def t_validate_ok() -> None:
    d = client.post("/d/v1/validate", json=env()).json()
    chk(d["ok"] is True, f"合规信封应通过：{d}")
    names = [c["name"] for c in d["checks"]]
    chk(len(names) == 6, f"应有 6 项检查，实际 {len(names)}：{names}")
    chk(all(c["ok"] for c in d["checks"]), "全部检查应通过")
    chk(any("查的对象是否存在" in n for n in names), "缺资产检查项")
    chk(any("有没有权限查" in n for n in names), "缺授权检查项")


def t_validate_fail() -> None:
    d = client.post("/d/v1/validate", json=env(task_id="short")).json()
    chk(d["ok"] is False, "短 task_id 应被判失败")
    first = d["checks"][0]
    chk(first["ok"] is False and "task_id" in first["detail"], f"应指出 task_id 问题：{first}")


def t_validate_asset() -> None:
    d = client.post("/d/v1/validate", json=env(
        target={"asset_id": "asset:supplychain.revoked_example"})).json()
    chk(d["ok"] is False, "撤销资产应失败")
    bad = [c for c in d["checks"] if not c["ok"]]
    chk(any(c.get("error", {}).get("code") == "ASSET_UNAVAILABLE" for c in bad),
        f"应返回 ASSET_UNAVAILABLE：{bad}")


def t_replay() -> None:
    e = env()
    first = client.post("/d/v1/tasks", json=e).json()
    chk(first["status"] == "SUCCESS", "首次执行应成功")
    r = client.post(f"/d/v1/tasks/{e['task_id']}/replay", json={}).json()
    chk(r["match"] is True, f"重放摘要应一致：{r['original_digest']} vs {r['replay_digest']}")
    chk(r["replay_execution"] != r["original_execution"], "重放应产生新的 execution_id")
    chk(r["replay_status"] == first["status"], "重放状态应与原执行一致")


def t_replay_missing() -> None:
    r = client.post("/d/v1/tasks/tsk_not_exists_xxx/replay", json={})
    chk(r.status_code == 404, "不存在的任务重放应 404")


def t_raw_gate() -> None:
    os.environ.pop("DE_DEV", None)
    r = client.get("/dev/raw", params={"entity": "CustomerOrder"})
    chk(r.status_code == 403, f"默认应关闭原始数据接口，实际 {r.status_code}")

    os.environ["DE_DEV"] = "1"
    try:
        r2 = client.get("/dev/raw", params={"entity": "CustomerOrder", "limit": 2})
        chk(r2.status_code == 200, "DE_DEV=1 时应可访问")
        d = r2.json()
        chk(d["row_count"] == 2, "应返回 2 行")
        chk("order_id" in d["rows"][0], "应返回物理列名 order_id")
        bad = client.get("/dev/raw", params={"entity": "NoSuch"})
        chk(bad.status_code == 400, "未知实体应 400")
    finally:
        os.environ.pop("DE_DEV", None)


def t_evidence_readable() -> None:
    e = env()
    task = client.post("/d/v1/tasks", json=e).json()
    ev = client.get(f"/d/v1/evidence/{task['evidence_ref']}").json()
    for k in ("evidence_id", "execution_id", "asset", "mapping_version",
              "runtime_config_version", "principal", "steps", "result_digest"):
        chk(k in ev, f"证据缺字段 {k}")
    chk(ev["principal"]["user_id"].endswith("***"), "主体未脱敏")


if __name__ == "__main__":
    bootstrap.ensure()
    for fn in (t_console_page, t_validate_ok, t_validate_fail, t_validate_asset,
               t_replay, t_replay_missing, t_raw_gate, t_evidence_readable):
        try:
            fn()
        except Exception as e:  # noqa: BLE001
            FAILS.append(f"{fn.__name__} 抛异常: {e}")

    print(f"PASS {PASS} 项")
    if FAILS:
        print(f"FAIL {len(FAILS)} 项：")
        for f in FAILS:
            print("  -", f)
        sys.exit(1)
    print("ALL GREEN")
