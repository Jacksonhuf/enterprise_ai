"""Demo Agent 验收：NL → 两条路径 → 回答 + 证据。

用 ASGITransport 把 Demo 对 D 的 HTTP 调用打到进程内的 DE app，不需要起服务。
python tests/test_demo.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import httpx  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import bootstrap  # noqa: E402
from app.api import app as de_app  # noqa: E402
from demo import app as demo_app  # noqa: E402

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

    def __init__(self):
        self.tc = TestClient(de_app)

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
    bootstrap.ensure()
    # 把 demo 的出站 HTTP 打到进程内的 DE
    demo_app.client = _LocalDE()
    c = TestClient(demo_app.app)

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
