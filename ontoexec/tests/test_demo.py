"""Demo Agent 验收：NL → 两条路径 → 回答 + 证据。

用 ASGITransport 把 Demo 对 D 的 HTTP 调用打到进程内的 DE app，不需要起服务。
python tests/test_demo.py
"""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402

PASS = 0
FAILS: list[str] = []


class _Resp:
    def __init__(self, r):
        self._r = r
        self.status_code = r.status_code

    def json(self):
        return self._r.json()


class _LocalDE:
    """把 demo 的出站 HTTP 就地打给进程内的 DE app。"""

    def __init__(self, app):
        self.tc = TestClient(app)

    def __enter__(self):
        self.tc.__enter__()
        return self

    def __exit__(self, *args):
        return self.tc.__exit__(*args)

    def post(self, path, json=None, **kw):
        return _Resp(self.tc.post(path, json=json))

    def get(self, path, **kw):
        return _Resp(self.tc.get(path))


def chk(cond: bool, msg: str) -> None:
    global PASS
    if cond:
        PASS += 1
    else:
        FAILS.append(msg)


def main() -> int:
    with tempfile.TemporaryDirectory(
        prefix="ontoexec-demo-",
        ignore_cleanup_errors=True,
    ) as temporary:
        data_dir = Path(temporary)
        shutil.copytree(ROOT / "data" / "raw", data_dir / "raw")
        upstream_dir = data_dir / "upstream_src"
        upstream_dir.mkdir()
        shutil.copy2(
            ROOT / "data" / "upstream_src" / "create-database.sql",
            upstream_dir / "create-database.sql",
        )
        os.environ.update({
            "DE_DATA_DIR": str(data_dir),
            "DE_UPSTREAM_DIR": str(upstream_dir),
            "DE_FG_DOWNSTREAM": "rules",
            "DE_LLM_ENV_FILE": str(data_dir / "missing.env"),
        })

        from app import bootstrap  # noqa: E402
        from app.api import app as de_app  # noqa: E402
        from demo import app as demo_app  # noqa: E402

        bootstrap.ensure()
        # 把 demo 的出站 HTTP 打到进程内的 DE；禁用可能读取本机真实密钥的兜底。
        demo_app.LLM_KEY = ""
        demo_app._load_env = lambda: None
        with _LocalDE(de_app) as local_de, TestClient(demo_app.app) as c:
            demo_app.client = local_de

            r = c.post("/demo/v1/ask", json={"question": "订单 SO1001 能不能按期交付？"}).json()
            chk(r["path"] == "E", f"交付类应走路径二，实际 {r['path']}")
            chk(r["understood"]["order_id"] == "SO1001", "订单号未识别")
            chk("无法按期交付" in r["text"], f"回答不对：{r['text']}")
            chk(len(r["execution_ids"]) == 4, "应产生 4 次 D 执行")

            r2 = c.post("/demo/v1/ask", json={"question": "FG_A100 还有多少可用？"}).json()
            chk(r2["path"] == "D", "库存类应走路径一")
            chk("20" in r2["text"], f"可用量不对：{r2['text']}")
            chk(bool(r2["evidence"]), "缺证据")

            r3 = c.post("/demo/v1/ask", json={"question": "SO1003 现在什么状态？"}).json()
            chk("InProgress" in r3["text"], f"状态回答不对：{r3['text']}")

            r4 = c.post("/demo/v1/ask", json={"question": "贴片的作业指导怎么写？"}).json()
            chk(r4["path"] == "D", "文档类应走路径一")
            chk("作业指导" in r4["text"], f"文档回答不对：{r4['text']}")

            r5 = c.post("/demo/v1/ask", json={"question": "你好呀"}).json()
            chk(r5["path"] is None, "无法识别的问句应给出引导")
            chk("试试" in r5["text"], "应给出示例问题")

            r6 = c.post("/demo/v1/ask", json={"question": "订单 SO9999 能不能按期交付？"}).json()
            chk(r6["result"]["status"] in ("FAILED", "EMPTY") or "失败" in r6["text"] or "没有" in r6["text"],
                f"不存在的订单应给出正确反馈：{r6['text'][:60]}")

            r7 = c.post(
                "/demo/v1/ask",
                json={"question": "SO1001 和 SO1002 哪个更急？"},
            ).json()
            chk(r7["path"] == "PLAN", f"订单比较应走多步计划：{r7}")
            chk("SO1001 更急" in r7["text"], f"订单紧急度比较错误：{r7['text']}")
            chk(len(r7["evidence_refs"]) == 2, "订单比较应保留两份证据")
            chk(len(r7["execution_ids"]) == 2, "订单比较应保留两个执行号")

            r8 = c.post(
                "/demo/v1/ask",
                json={"question": "SO1002 需求增加到350，缺哪些料？"},
            ).json()
            chk(r8["path"] == "PLAN", f"物料缺口应走订单查询+场景服务：{r8}")
            chk("COMP_CHIP_X1" in r8["text"], f"缺口物料未展示：{r8['text']}")
            chk(len(r8["evidence_refs"]) >= 2, "物料缺口应保留多份执行证据")

            r9 = c.post(
                "/demo/v1/ask",
                json={"question": "这周有几单有风险？"},
            ).json()
            chk(r9["path"] == "PLAN", f"本周风险应走多步计划：{r9}")
            chk("2026-04-02" in r9["text"], f"风险统计应使用数据时点：{r9['text']}")
            chk("有 0 单" in r9["text"], f"本周风险计数错误：{r9['text']}")
            chk(len(r9["evidence_refs"]) == 2, "本周风险应保留订单与工单两份证据")

            r10 = c.post(
                "/demo/v1/ask",
                json={"question": "哪个工作中心最堵？"},
            ).json()
            chk(r10["path"] == "PLAN", f"工作中心负荷应走多步计划：{r10}")
            chk("测试线-01 最堵" in r10["text"], f"工作中心排序错误：{r10['text']}")
            chk(
                all(
                    name in r10["text"]
                    for name in ("组装线-01", "测试线-01", "包装线-01", "手工替代线")
                ),
                f"工作中心排序没有覆盖全量：{r10['text']}",
            )
            ranking = (r10.get("result") or {}).get("data", {}).get("ranking") or []
            chk(len(ranking) == 5, "工作中心排序应包含全部 5 个工作中心")
            chk(ranking[0]["work_center_id"] == "WC_TEST_01", "测试线应为最高负荷")
            chk(
                abs(float(ranking[0]["load_days"]) - 0.97) < 0.01,
                f"测试线负荷折合工作日错误：{ranking[0]}",
            )
            chk(len(r10["evidence_refs"]) == 3, "工作中心排序应保留三类查询证据")
            chk(len(r10["execution_ids"]) == 3, "工作中心排序应保留三个执行号")

            r11 = c.post(
                "/demo/v1/ask",
                json={"question": "为什么 A100 还能走替代路线？"},
            ).json()
            chk(r11["path"] == "PLAN", f"替代路线归因应走多步计划：{r11}")
            chk("COMP_CHIP_X1_ALT" in r11["text"], f"替代料未展示：{r11['text']}")
            chk("180" in r11["text"], f"替代料可用量未展示：{r11['text']}")
            chk("已批准" in r11["text"], f"替代批准依据未展示：{r11['text']}")
            chk(len(r11["evidence_refs"]) == 3, "替代路线归因应保留 BOM、规则和库存证据")
            chk(len(r11["execution_ids"]) == 3, "替代路线归因应保留三个执行号")

            r12 = c.post(
                "/demo/v1/ask",
                json={"question": "标准、加班、替代哪个划算？"},
            ).json()
            chk(r12["path"] == "PLAN", f"成本比较应走多步计划：{r12}")
            chk("不能给出" in r12["text"], f"缺成本数据时不应编造结论：{r12['text']}")
            chk(
                "overtime_cost_rate" in r12["text"],
                f"应明确指出加班费率缺失：{r12['text']}",
            )
            chk("没有单价" in r12["text"], f"应明确指出替代料成本缺失：{r12['text']}")
            comparison = (r12.get("result") or {}).get("data") or {}
            chk(comparison.get("comparison_available") is False, "成本不可比较时必须显式标记")
            chk(len(comparison.get("options") or []) == 3, "应显式列出三种方案")
            chk(len(r12["evidence_refs"]) == 3, "成本检查应保留加班、规则和库存证据")
            chk(len(r12["execution_ids"]) == 3, "成本检查应保留三个执行号")

            r13 = c.post(
                "/demo/v1/ask",
                json={"question": "齐套为什么是 7 号不是 6 号？"},
            ).json()
            chk(r13["path"] == "E", f"齐套日期归因应复用场景服务：{r13}")
            chk("2026-04-07" in r13["text"], f"齐套日期未展示：{r13['text']}")
            chk("COMP_CHIP_X1" in r13["text"], f"齐套缺口物料未展示：{r13['text']}")
            kitting = (r13.get("result") or {}).get("data") or {}
            chk(
                (kitting.get("gaps_basis") or {}).get("earliest_arrival") == "2026-04-07",
                "齐套依据应包含最晚到货日",
            )
            chk(len(r13["evidence_refs"]) >= 2, "齐套日期归因应保留多份场景证据")
            chk(len(r13["execution_ids"]) >= 2, "齐套日期归因应保留多个执行号")

            r14 = c.post(
                "/demo/v1/ask",
                json={"question": "为什么推荐加班，不推荐替代？"},
            ).json()
            chk("不能确认" in r14["text"], f"缺成本依据时不应推荐加班：{r14['text']}")
            chk("overtime_cost_rate" in r14["text"], f"应指出加班费率缺失：{r14['text']}")
            chk("不能代替成本差额" not in r14["text"], "推荐题不应误用差额文案")

            r15 = c.post(
                "/demo/v1/ask",
                json={"question": "加班和替代这两种差多少钱？"},
            ).json()
            chk("不能计算" in r15["text"], f"缺成本依据时不应编造差额：{r15['text']}")
            chk("成本差额" in r15["text"], f"应明确缺少成本差额：{r15['text']}")
            chk("库存数量不能代替成本差额" in r15["text"], "差额题必须区分数量与金额")
            for result in (r14, r15):
                chk(result["path"] == "PLAN", f"成本决策应走多步计划：{result}")
                chk(
                    (result.get("result") or {}).get("data", {}).get("comparison_available")
                    is False,
                    "成本决策不可比较时必须显式标记",
                )
                chk(len(result["evidence_refs"]) == 3, "成本决策应保留三份证据")
                chk(len(result["execution_ids"]) == 3, "成本决策应保留三个执行号")

            for result in (
                r,
                r2,
                r3,
                r4,
                r5,
                r6,
                r7,
                r8,
                r9,
                r10,
                r11,
                r12,
                r13,
                r14,
                r15,
            ):
                chk(bool((result.get("text") or "").strip()), "演示回答不能为空")
                error = (result.get("result") or {}).get("error") or {}
                chk(
                    result.get("result", {}).get("status") != "FAILED"
                    or bool(str(error.get("message") or "").strip()),
                    "受控失败必须带非空可解释消息",
                )

    print(f"PASS {PASS} 项")
    if FAILS:
        print(f"FAIL {len(FAILS)} 项：")
        for f in FAILS:
            print("  -", f)
        return 1
    print("ALL GREEN")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
