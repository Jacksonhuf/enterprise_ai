"""Mock D：给 HFJ 的 F 侧对接用。

返回严格符合 C-02 的结果（四种状态都能触发），并带一份可查的证据。
启动：uvicorn app:app --port 8043
"""
from __future__ import annotations

import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from fastapi import Body, FastAPI, Query  # noqa: E402
from fastapi.responses import HTMLResponse, JSONResponse  # noqa: E402

app = FastAPI(title="Mock D", version="0.1.0")

_EVIDENCE: dict[str, dict] = {}


def _result(status: str, data, error, cap: str = "RELATIONAL_SEMANTIC_QUERY") -> dict:
    eid = f"exe_{uuid.uuid4().hex[:12]}"
    evd = f"evd_{uuid.uuid4().hex[:12]}"
    _EVIDENCE[evd] = {
        "evidence_id": evd, "execution_id": eid,
        "capability": {"type": cap, "version": "1.0.0"},
        "steps": [{"step": 1, "adapter": "mock", "rows": (data or {}).get("row_count", 0), "ok": True}],
        "rules_applied": [], "result_digest": "sha256:mock",
    }
    return {
        "task_id": "", "execution_id": eid, "status": status, "data": data, "error": error,
        "meta": {"capability_type": cap, "capability_version": "1.0.0",
                 "asset_id": "asset:mock", "asset_version": "1.0.0",
                 "duration_ms": 12, "degraded": False},
        "evidence_ref": evd,
    }


@app.get("/healthz")
def healthz() -> dict:
    return {"ok": True, "service": "mock-d", "contract": "C-02 v0.1"}


@app.get("/", response_class=HTMLResponse)
def home() -> str:
    """入口页：给下游一个能点开的说明，避免访问根路径看到 404。"""
    return """<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<title>Mock D</title><style>
body{margin:0;background:#0b1220;color:#e8eef7;font:14px/1.7 "PingFang SC","Microsoft YaHei",sans-serif}
.w{max-width:760px;margin:0 auto;padding:48px 26px}
h1{font-size:24px;margin:0 0 6px}.sub{color:#7d90a8;font-size:13px;margin-bottom:26px}
h2{font-size:14px;color:#8fd4e8;margin:22px 0 8px}
a{color:#7ee7c7;text-decoration:none}code{background:#12243a;border-radius:4px;padding:1px 6px;font-size:12.5px}
.row{background:#111c2c;border:1px solid #1e3049;border-radius:9px;padding:10px 14px;margin-bottom:7px;
 display:flex;gap:12px;align-items:baseline}
.m{font:600 11px/1 monospace;color:#5aa9e6;width:44px}
.u{flex:1;font-family:Consolas,monospace;font-size:12.5px;color:#b9c8db}
.t{font-size:11px;padding:2px 8px;border-radius:20px;background:#16324a;color:#8fd4e8}
.tip{background:#111c2c;border-left:3px solid #2a6b5c;border-radius:0 9px 9px 0;padding:11px 15px;
 color:#9fc3b5;font-size:12.5px;margin-top:18px}
</style></head><body><div class="w">
<h1>Mock D</h1>
<div class="sub">给 F/G 联调用的假执行服务 · 不需要真实下游 · 状态可指定</div>
<h2>接口</h2>
<a class="row" href="/healthz"><span class="m">GET</span><span class="u">/healthz</span><span class="t">健康检查</span></a>
<div class="row"><span class="m">POST</span><span class="u">/d/v1/tasks</span><span class="t">提交任务</span></div>
<div class="row"><span class="m">GET</span><span class="u">/d/v1/evidence/{id}</span><span class="t">取证据</span></div>
<a class="row" href="/e/v1/services"><span class="m">GET</span><span class="u">/e/v1/services</span><span class="t">服务目录</span></a>
<h2>怎么指定返回什么状态</h2>
<div class="tip">在 <code>payload</code> 里加 <code>"mock_case"</code>：
<code>success</code>（默认）/ <code>empty</code> / <code>partial</code> / <code>failed</code> / <code>denied</code>。
F 端可以据此把四种状态都画出来，不用等真服务。</div>
</div></body></html>"""


@app.post("/d/v1/tasks")
def task(env: dict = Body(...)) -> object:
    tid = env.get("task_id", "")
    marker = (env.get("payload") or {}).get("mock_case", "success")

    if marker == "empty":
        r = _result("EMPTY", {"rows": [], "row_count": 0, "columns": []}, None)
    elif marker == "failed":
        r = _result("FAILED", None, {"code": "ASSET_UNAVAILABLE", "stage": "D1",
                                     "message": "mock 资产不可用", "retryable": False})
        r["task_id"] = tid
        return JSONResponse(status_code=404, content=r)
    elif marker == "denied":
        r = _result("FAILED", None, {"code": "AUTHORIZATION_DENIED", "stage": "D1",
                                     "message": "mock 无权限", "retryable": False})
        r["task_id"] = tid
        return JSONResponse(status_code=403, content=r)
    else:
        r = _result("SUCCESS", {"rows": [{"orderId": "SO1001", "quantity": 180}],
                                "row_count": 1, "columns": ["orderId", "quantity"]}, None)
    r["task_id"] = tid
    return r


@app.get("/d/v1/evidence/{evidence_id}")
def evidence(evidence_id: str) -> object:
    ev = _EVIDENCE.get(evidence_id)
    if not ev:
        return JSONResponse(status_code=404, content={"error": {"code": "INVALID_REQUEST",
                                                                "message": "证据不存在"}})
    return ev


@app.get("/e/v1/services")
def services(principal: str | None = Query(default=None)) -> dict:
    return {"services": [{"service_id": "svc.delivery.commit-check", "version": "1.0.0",
                          "kind": "SCENARIO", "purpose": "判断订单能否按期交付（mock）",
                          "status": "PUBLISHED"}]}

