"""Mock C2：实现 U-06 语义查询接口。

用途：
  1. SHJ 可以拿它对照自己的 C2 实现
  2. 我们可以把 DE_C2_MODE=http 指过来，验证 Adapter 是否够用

启动：uvicorn join.mock_c2.app:app --port 8041
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from fastapi import Body, FastAPI  # noqa: E402
from fastapi.responses import HTMLResponse, JSONResponse  # noqa: E402

from app.adapters import MockC2Adapter  # noqa: E402
from app.errors import DeError  # noqa: E402

app = FastAPI(title="Mock C2", version="0.1.0")

HOME = """<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8"><title>Mock C2</title>
<style>
body{margin:0;background:#0b1220;color:#e8eef7;font:14px/1.8 "PingFang SC","Microsoft YaHei",sans-serif}
.w{max-width:760px;margin:0 auto;padding:52px 28px}
h2{margin:0 0 6px;font-size:24px} .sub{color:#7d90a8;font-size:13px;margin-bottom:26px}
a{color:#8fd4e8} code{color:#7ee7c7}
pre{background:#111c2c;border:1px solid #1e3049;border-radius:10px;padding:14px;
 overflow-x:auto;font-size:12.5px;color:#b9c8db;font-family:Consolas,monospace}
.row{background:#111c2c;border:1px solid #1e3049;border-radius:10px;padding:10px 15px;margin-bottom:8px}
</style></head><body><div class="w">
<h2>Mock C2</h2>
<div class="sub">实现 U-06 关系型语义查询 · 给 SHJ 对照自己的 C2</div>
<div class="row"><a href="/healthz">/healthz</a> —— 健康检查</div>
<div class="row"><a href="/docs">/docs</a> —— 接口文档</div>
<pre>POST /c2/v1/semantic-query
{
  "query_ir": {
    "entity_type": "CustomerOrder",
    "filters": [{"property": "orderId", "operator": "eq", "value": "SO1001"}]
  },
  "limit": 10
}</pre>
</div></body></html>"""


@app.get("/", response_class=HTMLResponse)
def home() -> str:
    return HOME


@app.get("/healthz")
def healthz() -> dict:
    return {"ok": True, "service": "mock-c2", "contract": "U-06 v0.1"}


@app.post("/c2/v1/semantic-query")
def semantic_query(body: dict = Body(...)) -> object:
    t0 = time.perf_counter()
    try:
        out = MockC2Adapter().execute(body, {"limit": body.get("limit", 100)})
    except DeError as e:
        return JSONResponse(status_code=400, content={
            "status": "FAILED", "rows": [], "row_count": 0, "columns": [],
            "error": e.to_dict(),
            "meta": {"duration_ms": int((time.perf_counter() - t0) * 1000)},
        })
    return {
        "status": "SUCCESS",
        "rows": out["rows"],
        "columns": out["columns"],
        "row_count": out["row_count"],
        "meta": {
            "mapping_version": "map_supplychain_v3",
            "duration_ms": out["duration_ms"],
            "generated": {"sparql_digest": out["raw_ref"]},
        },
    }
