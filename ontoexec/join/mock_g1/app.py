"""Mock G1：实现授权决策接口，返回 obligations。

用途：
  1. HFJ 可以拿它对 F 的登录态与角色映射
  2. 我们 DE_G1_MODE=http 指过来，验证 obligations 下推链路

启动：uvicorn join.mock_g1.app:app --port 8042
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from fastapi import Body, FastAPI  # noqa: E402
from fastapi.responses import HTMLResponse  # noqa: E402

from app.adapters import MockAuthAdapter  # noqa: E402

app = FastAPI(title="Mock G1", version="0.1.0")

HOME = """<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8"><title>Mock G1</title>
<style>
body{margin:0;background:#0b1220;color:#e8eef7;font:14px/1.8 "PingFang SC","Microsoft YaHei",sans-serif}
.w{max-width:760px;margin:0 auto;padding:52px 28px}
h2{margin:0 0 6px;font-size:24px} .sub{color:#7d90a8;font-size:13px;margin-bottom:26px}
a{color:#8fd4e8} code{color:#7ee7c7}
pre{background:#111c2c;border:1px solid #1e3049;border-radius:10px;padding:14px;
 overflow-x:auto;font-size:12.5px;color:#b9c8db;font-family:Consolas,monospace}
.row{background:#111c2c;border:1px solid #1e3049;border-radius:10px;padding:10px 15px;margin-bottom:8px}
</style></head><body><div class="w">
<h2>Mock G1</h2>
<div class="sub">实现 U-07 授权决策 · 返回 obligations（行级数据范围）</div>
<div class="row"><a href="/healthz">/healthz</a> —— 健康检查</div>
<div class="row"><a href="/g/v1/users">/g/v1/users</a> —— 当前策略里的用户与角色</div>
<div class="row"><a href="/docs">/docs</a> —— 接口文档</div>
<pre>POST /g/v1/decide
{
  "principal": {"user_id": "u_warehouse", "roles": ["warehouse"]},
  "resource": {"type": "asset", "id": "asset:supplychain.inventory"},
  "action": "EXECUTE"
}
→ {"decision": "ALLOW", "obligations": [
     {"type": "ROW_FILTER", "scope": {"plantId": ["PLANT1"]}}]}</pre>
</div></body></html>"""


@app.get("/", response_class=HTMLResponse)
def home() -> str:
    return HOME


@app.get("/healthz")
def healthz() -> dict:
    return {"ok": True, "service": "mock-g1", "contract": "U-07 v0.1"}


@app.post("/g/v1/decide")
def decide(body: dict = Body(...)) -> dict:
    return MockAuthAdapter().decide(
        body.get("principal") or {},
        body.get("resource") or {},
        body.get("action", "EXECUTE"),
        body.get("context") or {},
    )


@app.get("/g/v1/users")
def users() -> dict:
    """调试用：看当前策略里有哪些用户/角色。"""
    import json

    from app.config import DATA_DIR
    p = DATA_DIR / "roles.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
