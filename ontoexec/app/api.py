"""HTTP 接口：D 与 E。"""
from __future__ import annotations

from contextlib import asynccontextmanager
from typing import Any

import os
from pathlib import Path

from fastapi import Body, FastAPI, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse

from . import bootstrap, d3, e, resolver, store
from .adapters import MetricAdapter, RuleAdapter, MockAuthAdapter
from .config import boolean_env, startup_bootstrap_enabled
from .d import handle
from .errors import DeError
from .fg_support import validate_finite_json_numbers
from . import scenario as scn

def _validate_json_body(body: dict[str, Any]) -> None:
    try:
        validate_finite_json_numbers(body)
    except DeError as err:
        raise HTTPException(status_code=400, detail={"error": err.to_dict()})


def _boolean_switch(name: str) -> bool:
    try:
        return boolean_env(name)
    except ValueError:
        return False


def _startup() -> None:
    d3.evidence_retain_days()
    boolean_env("DE_ADMIN")
    boolean_env("DE_DEV")
    resolver.validate_config()
    if startup_bootstrap_enabled():
        bootstrap.ensure()
    elif store.database_status() != "AVAILABLE":
        raise RuntimeError(
            "Platform schema is not initialized; run `python -m app.init_db` explicitly"
        )


@asynccontextmanager
async def lifespan(_: FastAPI):
    _startup()
    yield


app = FastAPI(title="OntoExec", version="0.1.0", lifespan=lifespan)


@app.get("/upstream/v1/status")
def upstream_status() -> dict[str, Any]:
    """联调视图：上游 A/B/C 给了什么，我们用了什么。"""
    from . import upstream
    st = upstream.status()
    if not st.get("available"):
        return st
    selected_db = upstream.UPSTREAM_DB if scn.use_upstream() else scn.CSV_DB
    st["root"] = "configured"
    st["db"] = selected_db.name
    st["mapping"] = {
        "source": scn.source(),
        "entities": sorted((scn.UP_ENTITY_TABLE if scn.use_upstream()
                            else scn.CSV_ENTITY_TABLE).keys()),
        "db": selected_db.name,
    }
    return st


@app.get("/upstream/v1/ontology")
def upstream_ontology() -> dict[str, Any]:
    """B1 本体：类 → 属性（含源字段）。"""
    from . import upstream
    return upstream.ontology()


@app.get("/upstream/v1/relations")
def upstream_relations() -> dict[str, Any]:
    from . import upstream
    return upstream.relations()


@app.get("/upstream/v1/tables/{name}")
def upstream_table(
    name: str,
    limit: int = Query(default=20, ge=1, le=200),
) -> dict[str, Any]:
    from . import upstream
    return upstream.table_detail(name, limit)


DOCS_DIR = Path(os.getenv(
    "DE_DOCS_DIR",
    r"D:\XXY\AI大模型\TOB多智能体\方案材料\架构方案20261109\DE模块设计_20261115"))
DOC_FILES = {
    "manual": "19_手册_20261121.html",
    "api-manual": "19_手册_20261121.html",
}


@app.get("/manual", response_class=HTMLResponse)
@app.get("/api-manual", response_class=HTMLResponse)
def manual(request: Request) -> str:
    """把 docs 目录里的手册直接挂在服务上，会上点开就能看。"""
    name = request.url.path.strip("/").split("/")[-1]
    p = DOCS_DIR / DOC_FILES.get(name, "")
    if p.exists():
        return p.read_text(encoding="utf-8")
    return ("<h1>手册未生成</h1><p>请先生成 docs 目录下的 "
            f"<code>{DOC_FILES.get(name, '')}</code></p>")


# ---------------------------------------------------------------- 内置 Mock（同进程，单端口）
# F/G 联调时可以直接打这几个地址，不需要再起独立进程。
@app.post("/mock/c2/v1/semantic-query")
def mock_c2(payload: dict[str, Any] = Body(...)) -> Any:
    _validate_json_body(payload)
    """Mock C2：把下游语义查询模拟成 HTTP 服务（同进程）。"""
    from join.mock_c2.app import semantic_query
    return semantic_query(payload)


@app.post("/mock/g/v1/decide")
def mock_g1(payload: dict[str, Any] = Body(...)) -> Any:
    _validate_json_body(payload)
    """Mock G1：把上游授权决策模拟成 HTTP 服务（同进程）。"""
    from join.mock_g1.app import decide
    return decide(payload)


@app.get("/mock/g/v1/users")
def mock_g1_users() -> Any:
    from join.mock_g1.app import users
    return users()


@app.post("/mock/d/v1/tasks")
def mock_d_task(payload: dict[str, Any] = Body(...)) -> Any:
    _validate_json_body(payload)
    """Mock D：给 F/G 一个假执行服务，payload.mock_case 指定返回状态。"""
    from join.mock_d.app import task
    return task(payload)


@app.get("/mock/d/v1/evidence/{evidence_id}")
def mock_d_evidence(evidence_id: str) -> Any:
    from join.mock_d.app import evidence
    return evidence(evidence_id)


@app.get("/mock/d/e/v1/services")
def mock_d_services() -> Any:
    from join.mock_d.app import services
    return services()


@app.post("/demo/v1/ask/stream")
def demo_ask_stream(payload: dict[str, Any] = Body(...)) -> Any:
    """对话流式演示：先发步骤，再分段发文本，最后发完整结果。"""
    import json as _json

    from fastapi.responses import StreamingResponse

    from .llm_chat import LLMConfigError, ask_llm

    question = (payload or {}).get("question") or ""
    user = (payload or {}).get("user") or "u_manager"

    def sse(event: str, data: dict[str, Any]) -> str:
        return f"event: {event}\ndata: {_json.dumps(data, ensure_ascii=False)}\n\n"

    def gen():
        try:
            out = ask_llm(question, user=user)
        except LLMConfigError:
            from demo.app import ask
            out = ask(payload)
        result = out.get("result") or {}
        yield sse("meta", {"path": out.get("path"), "llm": out.get("llm")})
        for step in result.get("steps") or []:
            yield sse("step", {"id": step.get("id"), "status": step.get("status"),
                               "capability": step.get("capability")})
        try:
            from . import store as _store
            out["turn_id"] = _store.save_chat_turn(question, out)
        except Exception:
            out["turn_id"] = None
        text = str(out.get("text") or "")
        for i in range(0, len(text), 24):
            yield sse("token", {"text": text[i:i + 24]})
        yield sse("done", out)

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.post("/demo/v1/a4-probe")
def demo_a4_probe(payload: dict[str, Any] = Body(...)) -> Any:
    """模拟 F/G 直连 A/B/C A4（仅本地联调）。"""
    import os
    import httpx

    base = os.getenv("DE_A4_URL", "").rstrip("/")
    token = os.getenv("DE_A4_SIM_SERVICE_TOKEN", "")
    delegation = os.getenv("DE_A4_SIM_DELEGATION", "")
    if not base or not token or not delegation:
        raise DeError("CAPABILITY_UNAVAILABLE", "A4 联调未配置：需要 DE_A4_URL / DE_A4_SIM_*")
    headers = {"Authorization": f"Bearer {token}", "X-Delegation-Token": delegation}
    action = str((payload or {}).get("action") or "discover")
    asset_id = str((payload or {}).get("asset_id") or "ee2895d1e2b74bf4920d5dcb83389992")
    level = str((payload or {}).get("level") or "EXECUTION_CONTEXT")
    try:
        if action == "discover":
            r = httpx.get(f"{base}/api/a4/assets", headers=headers, timeout=20)
        elif action == "bundle":
            ids = (payload or {}).get("asset_ids") or [asset_id]
            r = httpx.post(f"{base}/api/a4/context-bundle",
                           json={"references": [{"asset_id": x} for x in ids], "view": "CONSUMER",
                                 "level": level, "depth": 1,
                                 "budget": {"response_bytes": 32768, "seconds": 10}},
                           headers=headers, timeout=20)
        else:
            r = httpx.get(f"{base}/api/a4/assets/{asset_id}/context",
                          params={"level": level}, headers=headers, timeout=20)
        body = r.json() if "json" in (r.headers.get("content-type") or "") else {"text": r.text[:4000]}
        return {"status": r.status_code, "action": action, "body": body}
    except httpx.HTTPError as exc:
        raise DeError("CAPABILITY_UNAVAILABLE", f"A4 不可达：{type(exc).__name__}")


@app.post("/demo/v1/e2e")
def demo_e2e(payload: dict[str, Any] = Body(...)) -> Any:
    """模拟 F/G 触发一次 D/E 真实执行（A4 + C2 + 证据）。"""
    from . import d, store
    from .adapters import MockAuthAdapter
    from .fg_context import authorization
    import os
    import uuid

    class SimAuth:
        headers = {"Authorization": f"Bearer {os.getenv('DE_A4_SIM_SERVICE_TOKEN', '')}",
                   "X-Delegation-Token": os.getenv("DE_A4_SIM_DELEGATION", "")}

        def decide(self, principal, resource, action, context):
            return MockAuthAdapter().decide(principal, resource, action, context)

    # 本地联调端点：临时切到真实模式，调用结束恢复，避免影响 8033 的 mock 对话。
    keys = ("DE_A4_MODE", "DE_A4_URL", "DE_C2_MODE", "DE_C2_URL",
            "DE_FG_DOWNSTREAM", "DE_A4_TIMEOUT_SECONDS")
    saved = {key: os.environ.get(key) for key in keys}
    os.environ.update({
        "DE_A4_MODE": "abc",
        "DE_A4_URL": os.getenv("DE_A4_URL") or "http://127.0.0.1:18082",
        "DE_C2_MODE": "http",
        "DE_C2_URL": os.getenv("DE_C2_URL") or "http://127.0.0.1:18082",
        "DE_FG_DOWNSTREAM": "integrated",
        "DE_A4_TIMEOUT_SECONDS": "30",
    })
    token = authorization.set(SimAuth())
    try:
        env = {
            "task_id": str((payload or {}).get("task_id") or f"tsk_console_e2e_{uuid.uuid4().hex[:8]}"),
            "capability_type": str((payload or {}).get("capability_type") or "RELATIONAL_SEMANTIC_QUERY"),
            "target": {"asset_id": str((payload or {}).get("asset_id") or "ee2895d1e2b74bf4920d5dcb83389992")},
            "payload": {"query_ir": {"query": {"object_item": "customer-order", "operation": "COUNT"}}},
            "execution_options": {"timeout_ms": 30000},
            "correlation_context": {"request_id": "req_console_e2e"},
            "principal_context": {"user_id": "u_manager", "tenant_id": "3",
                                  "application_id": "app_fg", "roles": ["manager"]},
        }
        out, status = d.handle(env)
        evidence = store.get_evidence(out.get("evidence_ref")) if out.get("evidence_ref") else None
        return {"http_status": status, "result": out, "evidence": evidence}
    finally:
        authorization.reset(token)
        for key, value in saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


@app.post("/demo/v1/b2-check")
def demo_b2_check(payload: dict[str, Any] = Body(...)) -> Any:
    """Console 演示夹具：用 demo-so1002-* 走 D1/D2/D3（不连 F/G）。"""
    import hashlib
    import os
    import uuid

    from . import asset_resolver, d, store
    from .fg_context import authorization

    capability = str((payload or {}).get("capability") or "BASIC_METRIC")
    metric = capability == "BASIC_METRIC"
    object_id = "demo-so1002-metric" if metric else "demo-so1002-rule"
    kind = "B2_METRIC" if metric else "B2_RULE"
    asset_id = hashlib.md5(object_id.encode()).hexdigest()

    class DemoResolver:
        def context(self, auth, requested, level):
            return {
                "asset": {
                    "kind": kind, "status": "EFFECTIVE",
                    "professional_ref": {"object_id": object_id},
                    "lifecycle_revision": 1,
                },
                "professional_content": {
                    "title": "物料缺口数量" if metric else "有缺料时复核承诺日",
                    "definition_digest": "a" * 64 if metric else "b" * 64,
                },
                "execution_readiness": "NOT_READY",
            }, "1"

    class SimAuth:
        headers = {}

        def decide(self, principal, resource, action, context):
            return {"decision": "ALLOW", "policy_id": "console-b2-demo", "obligations": []}

    saved = {key: os.environ.get(key) for key in ("DE_FG_DOWNSTREAM",)}
    os.environ["DE_FG_DOWNSTREAM"] = "integrated"
    original = asset_resolver.configured
    asset_resolver.configured = lambda: DemoResolver()
    token = authorization.set(SimAuth())
    try:
        env = {
            "task_id": "tsk_b2_console_" + uuid.uuid4().hex[:8],
            "capability_type": capability,
            "target": {"asset_id": asset_id},
            "payload": ({"metric_ref": "metric.demo.so1002-chip-gap",
                         "order_id": "SO1002", "target_quantity": 350,
                         "item_id": "COMP_CHIP_X1"}
                        if metric else {"rule_ref": "rule.demo.so1002-review",
                                        "inputs": {"gap": 276.6}}),
            "correlation_context": {"request_id": "console-b2"},
            "principal_context": {"user_id": "u_manager", "roles": ["manager"]},
        }
        out, status = d.handle(env)
        evidence = store.get_evidence(out.get("evidence_ref")) if out.get("evidence_ref") else None
        return {"http_status": status, "result": out, "evidence": evidence}
    finally:
        authorization.reset(token)
        asset_resolver.configured = original
        for key, value in saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


@app.post("/demo/v1/ask")
def demo_ask(payload: dict[str, Any] = Body(...)) -> Any:
    _validate_json_body(payload)
    """对话演示：默认走真 LLM；没配密钥时回退到确定性映射。"""
    from .llm_chat import LLMConfigError, ask_llm
    question = (payload or {}).get("question") or ""
    try:
        out = ask_llm(question, user=(payload or {}).get("user") or "u_manager",
                      context_hint=(payload or {}).get("context_hint") or "")
    except LLMConfigError as err:
        from demo.app import ask
        out = ask(payload)
        out["fallback"] = f"LLM 未启用：{err}"
    try:
        from . import store
        out["turn_id"] = store.save_chat_turn(question, out)
    except Exception:
        out["turn_id"] = None
    return out


@app.get("/demo/v1/history")
def chat_history(limit: int = 20) -> dict[str, Any]:
    from . import store
    items = store.list_chat_turns(limit)
    return {"count": len(items), "items": items}


@app.get("/demo/v1/history/{turn_id}")
def chat_history_detail(turn_id: str) -> dict[str, Any]:
    from . import store
    item = store.get_chat_turn(turn_id)
    if item is None:
        raise DeError("ASSET_UNAVAILABLE", "对话不存在")
    return item


@app.get("/demo", response_class=HTMLResponse)
def demo_page() -> Any:
    from demo.app import home
    return home()


@app.get("/console", response_class=HTMLResponse)
def console() -> str:
    """验收台：校验逐项 / 执行步骤 / 证据全文 / 原始数据核对 / 重放比对。"""
    from .console import page
    return page()


@app.get("/", response_class=HTMLResponse)
def home() -> str:
    """入口页：所有可用地址在这里列全，避免直接访问根路径看到 404。"""
    mode = resolver.mode()
    return f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<title>OntoExec</title><style>
body{{margin:0;background:#0b1220;color:#e8eef7;font:14px/1.75 "PingFang SC","Microsoft YaHei",sans-serif}}
.w{{max-width:860px;margin:0 auto;padding:56px 28px}}
h1{{font-size:26px;margin:0 0 6px}} .sub{{color:#7d90a8;font-size:13px;margin-bottom:30px}}
h2{{font-size:15px;margin:28px 0 10px;color:#8fd4e8}}
a{{color:#7ee7c7;text-decoration:none}} a:hover{{text-decoration:underline}}
.row{{display:flex;gap:14px;align-items:baseline;background:#111c2c;border:1px solid #1e3049;
 border-radius:10px;padding:11px 16px;margin-bottom:8px}}
.row .m{{font:600 11px/1 monospace;color:#5aa9e6;width:46px}}
.row .u{{flex:1;font-family:Consolas,monospace;font-size:12.5px;color:#b9c8db}}
.tag{{font-size:11px;padding:2px 8px;border-radius:20px;background:#16324a;color:#8fd4e8}}
</style></head><body><div class="w">
<h1>OntoExec</h1>
<div class="sub">D 通用受控执行 + E 固定认知服务 · 契约 v0.1 ·
适配器 c2={mode['c2']} / g1={mode['g1']}</div>

<h2>先看这两个</h2>
<a class="row" href="/console"><span class="m">GET</span><span class="u">/console</span><span class="tag">验收台（主要入口）</span></a>
<a class="row" href="/manual"><span class="m">GET</span><span class="u">/manual</span><span class="tag">手册：能力 / 架构 / 联调</span></a>
<a class="row" href="/demo"><span class="m">GET</span><span class="u">/demo</span><span class="tag">对话演示（模拟 F）</span></a>
<a class="row" href="/docs"><span class="m">GET</span><span class="u">/docs</span><span class="tag">OpenAPI，可点着调</span></a>
<a class="row" href="/healthz"><span class="m">GET</span><span class="u">/healthz</span><span class="tag">健康检查 + 适配器模式</span></a>

<h2>D 执行</h2>
<a class="row" href="/d/v1/capabilities"><span class="m">GET</span><span class="u">/d/v1/capabilities</span><span class="tag">五类能力</span></a>
<a class="row" href="/d/v1/metrics"><span class="m">GET</span><span class="u">/d/v1/metrics</span><span class="tag">指标目录</span></a>
<a class="row" href="/d/v1/rules"><span class="m">GET</span><span class="u">/d/v1/rules</span><span class="tag">规则目录</span></a>
<a class="row" href="/d/v1/assets"><span class="m">GET</span><span class="u">/d/v1/assets</span><span class="tag">资产清单</span></a>
<a class="row" href="/d/v1/errors"><span class="m">GET</span><span class="u">/d/v1/errors</span><span class="tag">八类错误码</span></a>
<div class="row"><span class="m">POST</span><span class="u">/d/v1/tasks</span><span class="tag">提交任务（去 /docs 里调）</span></div>

<h2>E 服务</h2>
<a class="row" href="/e/v1/services"><span class="m">GET</span><span class="u">/e/v1/services</span><span class="tag">服务目录</span></a>
<a class="row" href="/e/v1/releases"><span class="m">GET</span><span class="u">/e/v1/releases</span><span class="tag">发布矩阵</span></a>
<a class="row" href="/e/v1/services/svc.delivery.commit-check/versions/1.0.0/graph"><span class="m">GET</span><span class="u">/e/v1/services/{{id}}/versions/{{v}}/graph</span><span class="tag">依赖图</span></a>
<a class="row" href="/e/v1/impact?asset_id=asset:supplychain.customer_order"><span class="m">GET</span><span class="u">/e/v1/impact?asset_id=…</span><span class="tag">影响分析</span></a>

<h2>其他端口</h2>
<div class="row"><span class="m">8034</span><span class="u"><a href="http://127.0.0.1:8034/">Demo Agent</a> —— 外部客户端，演示两条路径</span></div>
<div class="row"><span class="m">8041</span><span class="u"><a href="http://127.0.0.1:8041/">Mock C2</a> —— 给 SHJ 对照</span></div>
<div class="row"><span class="m">8042</span><span class="u"><a href="http://127.0.0.1:8042/">Mock G1</a> —— 给 HFJ 对照</span></div>
<div class="row"><span class="m">8043</span><span class="u">Mock D —— 给 HFJ 开发前端（未启动时需手动起）</span></div>
</div></body></html>"""


@app.get("/healthz")
def healthz() -> dict[str, Any]:
    services = store.list_services()
    return {"ok": True, "service": "ontoexec", "contracts": "v0.1",
            "services": len(services), "entities": sorted(scn.UP_ENTITY_TABLE if scn.use_upstream() else scn.CSV_ENTITY_TABLE),
            "capabilities": ["RELATIONAL_SEMANTIC_QUERY", "GRAPH_QUERY",
                             "DOCUMENT_RETRIEVAL", "BASIC_METRIC", "BASIC_RULE"],
            "metrics": sorted(MetricAdapter.METRICS),
            "rules": sorted(RuleAdapter.RULES),
            "adapters": resolver.mode()}


PAYLOAD_SCHEMAS = {
    "RELATIONAL_SEMANTIC_QUERY": {
        "type": "object", "required": ["entity_type"],
        "properties": {
            "entity_type": {"type": "string"},
            "filters": {"type": "array", "items": {"type": "object",
                "required": ["property", "operator", "value"],
                "properties": {"property": {"type": "string"},
                               "operator": {"enum": ["eq", "ne", "gt", "gte", "lt", "lte", "in"]},
                               "value": {}}}},
            "select": {"type": "array", "items": {"type": "string"}},
        },
        "additionalProperties": True,
    },
    "BASIC_METRIC": {
        "type": "object", "required": ["metric_ref"],
        "properties": {"metric_ref": {"type": "string"}},
        "additionalProperties": True,
    },
    "BASIC_RULE": {
        "type": "object", "required": ["rule_ref", "inputs"],
        "properties": {"rule_ref": {"type": "string"}, "inputs": {"type": "object"}},
        "additionalProperties": True,
    },
    "GRAPH_QUERY": {
        "type": "object", "required": ["start"],
        "properties": {"start": {"type": "object",
                          "required": ["entity", "id"],
                          "properties": {"entity": {"type": "string"}, "id": {"type": "string"}}},
                       "relations": {"type": "array", "items": {"type": "string"}},
                       "depth": {"type": "integer", "minimum": 1, "maximum": 4}},
        "additionalProperties": True,
    },
    "DOCUMENT_RETRIEVAL": {
        "type": "object", "required": ["query"],
        "properties": {"query": {"type": "string"}, "top_k": {"type": "integer", "minimum": 1}},
        "additionalProperties": True,
    },
}


@app.get("/d/v1/capabilities")
def d_capabilities() -> dict[str, Any]:
    return {"capabilities": [
        {"type": t, "version": "1.0.0", "status": "ENABLED",
         "handler": t.lower(), "payload_schema": PAYLOAD_SCHEMAS[t]}
        for t in ("RELATIONAL_SEMANTIC_QUERY", "GRAPH_QUERY",
                  "DOCUMENT_RETRIEVAL", "BASIC_METRIC", "BASIC_RULE")
    ]}


@app.get("/d/v1/metrics")
def d_metrics() -> dict[str, Any]:
    from .capabilities_ext import EXT_METRICS
    base = [
        {"ref": "metric.inventory.available", "formula": "onHand + inTransit − reserved",
         "source": "B2.2 / CALC-004", "label": "库存可用数量"},
        {"ref": "metric.wc.daily_capacity", "formula": "standardCapacity × efficiency",
         "source": "B2.2 / CALC-001", "label": "工作中心日可用产能"},
        {"ref": "metric.order.earliest_completion", "formula": "max(wo.forecastEnd)",
         "source": "B2.2 / CALC-003", "label": "生产工单最早完工"},
    ]
    ext = [{"ref": ref, "formula": m["formula"], "source": f"B2.2 / {m['calc']}",
            "label": m["label"], "args": m["args"]} for ref, m in EXT_METRICS.items()]
    return {"metrics": base + ext, "enabled": sorted(MetricAdapter.METRICS)}


@app.get("/d/v1/rules")
def d_rules() -> dict[str, Any]:
    from .capabilities_ext import EXT_RULES
    base = [
        {"ref": "rule.atp.can_commit", "source": "B2.3 / RULE-003",
         "inputs": ["qty", "available", "earliest", "requested_date"],
         "semantics": "true=可承诺", "label": "能否按期承诺"},
        {"ref": "rule.moq.min_batch", "source": "B2.3 / RULE-009",
         "inputs": ["qty", "min_batch"], "semantics": "true=满足最小批量",
         "label": "最小起订量限制"},
        {"ref": "rule.capacity.overload", "source": "B2.3 / RULE-001",
         "inputs": ["load", "capacity"], "semantics": "true=超负荷（注意方向与其他规则相反）",
         "label": "产能超负荷"},
    ]
    ext = [{"ref": ref, "source": m["source"], "inputs": m["inputs"],
            "semantics": m["semantics"], "label": m["label"]} for ref, m in EXT_RULES.items()]
    return {"rules": base + ext, "enabled": sorted(RuleAdapter.RULES)}


@app.get("/d/v1/assets")
def d_assets() -> dict[str, Any]:
    from .config import DATA_DIR
    from .fg_json_store import read_json

    p = DATA_DIR / "assets.json"
    data = read_json(p) if p.exists() else {}
    return {"assets": list(data.values())}


@app.get("/health")
def health() -> dict[str, Any]:
    """轻量存活探针。"""
    return {"status": "ok"}


@app.get("/health/diagnostics")
def health_diagnostics() -> dict[str, Any]:
    """联调用：把当前模式、资产来源、Mock 是否被允许一次说清。"""
    import os as _os

    from . import asset_resolver, c2_inproc, e as e_mod, resolver

    c2_mode = _os.getenv("DE_C2_MODE", "mock").strip().lower()
    a4_mode = _os.getenv("DE_A4_MODE", "legacy").strip().lower()
    try:
        assets = __import__("json").loads((__import__("pathlib").Path(
            __import__("app.config", fromlist=["DATA_DIR"]).DATA_DIR) / "assets.json").read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        assets = {}
    a4_name, a4_error = None, None
    try:
        resolver_obj = asset_resolver.configured()
        a4_name = type(resolver_obj).__name__ if resolver_obj is not None else None
    except Exception as exc:  # noqa: BLE001 配置不全也要能出诊断
        a4_error = f"{type(exc).__name__}: {exc}"
    return {
        "modes": {"c2": c2_mode, "g1": _os.getenv("DE_G1_MODE", "mock").strip().lower(),
                  "a4": a4_mode},
        "c2_mock_allowed": c2_mode == "mock",
        "c2_inproc_configured": c2_inproc.configured() is not None,
        "a4_resolver": a4_name,
        "a4_config_error": a4_error,
        "asset_source": "A4_EXECUTION_CONTEXT" if a4_mode == "abc" else "local assets.json",
        "local_assets": len(assets),
        "services": len(store.list_services() or []),
        "evidence_retain_days": _os.getenv("DE_EVIDENCE_RETAIN_DAYS", "30"),
    }


@app.get("/d/v1/errors")
def d_errors() -> dict[str, Any]:
    from .errors import CODES
    return {"errors": [{"code": c, "message": m, "retryable": r}
                       for c, (m, r) in CODES.items()]}


@app.get("/d/v1/tasks")
def tasks_by_plan_step(plan_step_key: str = "", limit: int = 50) -> dict[str, Any]:
    """按 plan_step_key 列出任务，供恢复/续跑判断。"""
    if not plan_step_key or len(plan_step_key) > 128:
        raise DeError("INVALID_REQUEST", "plan_step_key 必填且不超过 128 字符")
    items = store.list_tasks_by_plan_step(plan_step_key, limit)
    return {"plan_step_key": plan_step_key, "count": len(items), "items": items}


@app.get("/d/v1/tasks/{task_id}")
def d_task_status(task_id: str) -> dict[str, Any]:
    t = store.get_task(task_id)
    if not t:
        raise HTTPException(status_code=404, detail={"error": {"code": "INVALID_REQUEST",
                                                              "message": "任务不存在"}})
    return {"task_id": t["task_id"], "status": t["status"],
            "execution_id": t["execution_id"], "created_at": t["created_at"]}


CHECK_PLAIN = {"信封结构": "请求是否完整", "能力类型": "这项查询是否支持",
               "资产有效性": "查的对象是否存在", "版本兼容": "口径版本是否匹配",
               "授权与数据范围": "有没有权限查", "执行约束": "数量与时限是否合理"}
ASSET_LABEL = {"customer_order": "客户订单", "inventory": "库存", "production_order": "生产工单",
               "work_center": "工作中心", "document": "文档资料", "finished_item": "成品"}


def _plain_check(text: str) -> str:
    """把诊断文字里的技术词换成人话（页面给业务看，不出现能力名/资产 ID/obligations）。"""
    import re as _re
    t = str(text or "")
    for k, v in CHECK_PLAIN.items():
        t = t.replace(k, v)
    for cap, zh in (("RELATIONAL_SEMANTIC_QUERY", "查业务数据"), ("BASIC_METRIC", "算一个数"),
                    ("BASIC_RULE", "按规则判断"), ("GRAPH_QUERY", "顺着关系查"),
                    ("DOCUMENT_RETRIEVAL", "查资料")):
        t = t.replace(cap + " 已启用", zh + "可用").replace(cap, zh)
    t = _re.sub(r"asset:[\w\.]+@([\w\.]+) 生效中", r"查的对象有效（版本 \1）", t)
    t = _re.sub(r"asset:[\w\.]*\.?([\w]+)",
                lambda m: "查的对象", t)
    t = _re.sub(r"ALLOW，携带 (\d+) 条 obligations", r"允许查询（\1 项附加约束）", t)
    t = _re.sub(r"limit=(\d+), timeout=(\d+)ms", r"一次最多 \1 条、最长等 \2 毫秒", t)
    t = t.replace("，均在约束内", "，都在允许范围内")
    t = t.replace("六字段齐全、类型正确", "必填项齐全、格式正确")
    t = t.replace("六字段齐全，类型正确", "必填项齐全、格式正确")
    return t


@app.post("/d/v1/validate")
def d_validate(envelope: dict[str, Any] = Body(...)) -> dict[str, Any]:
    _validate_json_body(envelope)
    """逐项校验，不执行。控制台用它显示"每一步过没过"。"""
    from . import d1
    out = d1.diagnose(envelope)
    for c in out.get("checks") or []:
        c["name"] = _plain_check(c.get("name"))
        c["detail"] = _plain_check(c.get("detail"))
    return out


@app.post("/d/v1/tasks/{task_id}/replay")
def d_replay(task_id: str) -> dict[str, Any]:
    """重放：用同一信封再跑一次，比对结果摘要，验证可复现。"""
    import uuid as _uuid

    from .fg_json_store import loads_json

    t = store.get_task(task_id)
    if not t or not t.get("envelope"):
        raise HTTPException(status_code=404, detail={"error": {
            "code": "INVALID_REQUEST", "message": "任务不存在或无可重放的信封"}})
    env = loads_json(t["envelope"])
    env["task_id"] = f"tsk_replay_{_uuid.uuid4().hex}"
    result, code = handle(env)

    def _digest(ref: str | None) -> str | None:
        if not ref:
            return None
        ev = store.get_evidence(ref)
        return (ev or {}).get("result_digest")

    original = loads_json(t["result"]) if t.get("result") else None
    old_d = _digest(original.get("evidence_ref") if original else None)
    new_d = _digest(result.get("evidence_ref"))
    return {
        "original_task_id": task_id,
        "replay_task_id": env["task_id"],
        "original_execution": original.get("execution_id") if original else None,
        "replay_execution": result.get("execution_id"),
        "original_digest": old_d, "replay_digest": new_d,
        "match": bool(old_d) and old_d == new_d,
        "original_status": original.get("status") if original else None,
        "replay_status": result.get("status"),
        "replay_result": result,
    }


@app.get("/dev/raw")
def dev_raw(entity: str = Query(...), limit: int = Query(default=20)) -> dict[str, Any]:
    """开发期数据核对：直接看库里原始行，用来跟接口结果比对。

    默认关闭，DE_DEV=1 时可用。**这不是产品接口**，联调结束后应移除。
    """
    if not _boolean_switch("DE_DEV"):
        raise HTTPException(status_code=403, detail={"error": {
            "code": "AUTHORIZATION_DENIED", "message": "开发核对接口未启用（设置 DE_DEV=1）"}})
    if not 1 <= limit <= 200:
        raise HTTPException(status_code=400, detail={"error": {
            "code": "INVALID_REQUEST", "message": "limit 必须为 1 至 200"}})
    from . import scenario
    try:
        table = scenario.table_of(entity)
    except Exception:
        raise HTTPException(status_code=400, detail={"error": {
            "code": "INVALID_REQUEST", "message": f"未知实体 {entity}"}})
    with scenario.transaction() as c:
        rows = [dict(r) for r in c.execute(
            f"SELECT * FROM {table} LIMIT ?", (min(limit, 200),)).fetchall()]
    return {"entity": entity, "table": table, "row_count": len(rows), "rows": rows,
            "note": "原始物理列名，未做本体映射"}


def _require_admin_access() -> None:
    if not _boolean_switch("DE_ADMIN"):
        raise HTTPException(status_code=403, detail={"error": {
            "code": "AUTHORIZATION_DENIED",
            "message": "服务管理写操作默认关闭（设置 DE_ADMIN=1）",
        }})


@app.post("/d/v1/tasks")
def d_task(envelope: dict[str, Any] = Body(...)) -> Any:
    _validate_json_body(envelope)
    result, _ = handle(envelope)
    if result["status"] == "FAILED":
        return JSONResponse(status_code=_status(result["error"]["code"]), content=result)
    return result


@app.get("/d/v1/decisions")
def list_decisions(limit: int = 20, plan_step_key: str | None = None,
                   tenant: str | None = None) -> dict[str, Any]:
    """历史决策（P2），可按计划步骤/租户过滤。"""
    from . import decisions

    items = decisions.list_decisions(limit, plan_step_key=plan_step_key, tenant=tenant)
    return {"count": len(items), "items": items}


@app.get("/d/v1/decisions/verify-chain")
def verify_decision_chain(limit: int = 200) -> dict[str, Any]:
    from . import decisions

    return decisions.verify_chain(limit)


@app.get("/d/v1/decisions/{decision_id}/compare")
def compare_decisions(decision_id: str, other: str) -> dict[str, Any]:
    from . import decisions

    out = decisions.compare_decisions(decision_id, other)
    if out is None:
        raise DeError("ASSET_UNAVAILABLE", "决策不存在")
    return out


@app.get("/d/v1/decisions/{decision_id}")
def get_decision(decision_id: str) -> dict[str, Any]:
    """单条决策 + 图谱快照，可用于回放。"""
    from . import decisions

    out = decisions.get_decision(decision_id)
    if out is None:
        raise DeError("ASSET_UNAVAILABLE", "决策不存在", detail={"decision_id": decision_id})
    return out


@app.post("/d/v1/graph")
def graph_export(payload: dict[str, Any]) -> dict[str, Any]:
    """把证据（可选组合结果）导出为业务图谱。"""
    from . import contracts, graph_export as exporter

    ids = payload.get("evidence_ids") or []
    if not isinstance(ids, list) or not all(isinstance(x, str) for x in ids):
        raise DeError("INVALID_REQUEST", "evidence_ids 必须是字符串数组")
    plan_step_key = payload.get("plan_step_key")
    if plan_step_key:
        if not isinstance(plan_step_key, str) or len(plan_step_key) > 128:
            raise DeError("INVALID_REQUEST", "plan_step_key 不合法")
        ids = [item["evidence_id"] for item in store.list_evidence_by_plan_step(plan_step_key, 200)]
    data = payload.get("data") if isinstance(payload.get("data"), dict) else None
    title = payload.get("title") if isinstance(payload.get("title"), str) else None
    graph = exporter.export(ids, data=data, title=title)
    contracts.validate("business_graph.schema.json", graph, stage="D3")
    return graph


@app.get("/d/v1/evidence/{evidence_id}/graph")
def evidence_graph(evidence_id: str) -> dict[str, Any]:
    """单份证据所属任务的业务图谱。"""
    from . import graph_export as exporter

    ev = store.get_evidence(evidence_id)
    if ev is None:
        raise DeError("ASSET_UNAVAILABLE", "证据不存在", detail={"evidence_id": evidence_id})
    ids = store.evidence_ids_for_task(ev.get("task_id") or "") or [evidence_id]
    return exporter.export(ids)


@app.get("/d/v1/evidence")
def evidence_by_plan_step(plan_step_key: str = "", limit: int = 50) -> dict[str, Any]:
    """按 plan_step_key 列证据，供 F/G 对账与 G2 审计。"""
    if not plan_step_key or len(plan_step_key) > 128:
        raise DeError("INVALID_REQUEST", "plan_step_key 必填且不超过 128 字符")
    items = store.list_evidence_by_plan_step(plan_step_key, limit)
    return {"plan_step_key": plan_step_key, "count": len(items), "items": items}


@app.get("/d/v1/evidence/{evidence_id}/compare")
def compare_evidence(evidence_id: str, other: str) -> dict[str, Any]:
    """比对两份证据的关键身份字段（供 D3/G2 对账；G2 尚未落地时也可自检）。"""
    a = store.get_evidence(evidence_id)
    b = store.get_evidence(other)
    if a is None or b is None:
        raise DeError("ASSET_UNAVAILABLE", "证据不存在",
                      detail={"missing": [x for x, v in ((evidence_id, a), (other, b)) if v is None]})

    def field(ev: dict[str, Any], path: tuple[str, ...]) -> Any:
        cur: Any = ev
        for key in path:
            if not isinstance(cur, dict):
                return None
            cur = cur.get(key)
        return cur

    fields = [("task_id",), ("asset", "id"), ("asset", "version"), ("asset", "digest"),
              ("mapping_id",), ("config_ref",), ("scope", "digest"), ("result_digest",)]
    diffs = []
    for path in fields:
        va, vb = field(a, path), field(b, path)
        if va != vb:
            diffs.append({"field": ".".join(path), "a": va, "b": vb})
    return {"matches": not diffs, "differences": diffs,
            "a": evidence_id, "b": other}


@app.get("/d/v1/evidence/{evidence_id}/verify")
def verify_evidence(evidence_id: str) -> dict[str, Any]:
    """校验证据摘要与结果是否一致。"""
    out = store.verify_evidence(evidence_id)
    if out is None:
        raise DeError("ASSET_UNAVAILABLE", "证据不存在", detail={"evidence_id": evidence_id})
    return out


@app.get("/d/v1/evidence/{evidence_id}")
def d_evidence(evidence_id: str) -> dict[str, Any]:
    ev = store.get_evidence(evidence_id)
    if not ev:
        raise HTTPException(status_code=404, detail={"error": {"code": "INVALID_REQUEST",
                                                              "message": "证据不存在"}})
    return ev


@app.post("/e/v1/services")
def e_define(defn: dict[str, Any] = Body(...)) -> dict[str, Any]:
    _require_admin_access()
    _validate_json_body(defn)
    try:
        return e.define(defn)
    except DeError as err:
        raise HTTPException(status_code=400, detail={"error": err.to_dict()})


@app.get("/e/v1/services")
def e_catalog() -> dict[str, Any]:
    return {"services": e.catalog()}


@app.get("/e/v1/services/{service_id}")
def e_detail(service_id: str, version: str | None = Query(default=None)) -> dict[str, Any]:
    try:
        return e.detail(service_id, version)
    except DeError as err:
        raise HTTPException(status_code=404, detail={"error": err.to_dict()})


@app.post("/e/v1/services/{service_id}/versions/{version}/publish")
def e_publish(service_id: str, version: str, body: dict[str, Any] = Body(default={})) -> dict[str, Any]:
    _require_admin_access()
    _validate_json_body(body)
    try:
        return e.publish(service_id, version, body.get("channel", "default"),
                         body.get("auth_policy"))
    except DeError as err:
        raise HTTPException(status_code=400, detail={"error": err.to_dict()})


@app.get("/e/v1/releases")
def e_releases() -> dict[str, Any]:
    return {"releases": e.releases()}


@app.post("/e/v1/services/{service_id}/versions/{version}/deprecate")
def e_deprecate(service_id: str, version: str) -> dict[str, Any]:
    _require_admin_access()
    if not store.get_service(service_id, version):
        raise HTTPException(status_code=404, detail={"error": {
            "code": "CAPABILITY_UNAVAILABLE", "message": "服务版本不存在"}})
    store.set_service_status(service_id, version, "DEPRECATED")
    return {"service_id": service_id, "version": version, "status": "DEPRECATED",
            "note": "已弃用但仍可调用；退役前需确认无活跃引用"}


@app.get("/e/v1/services/{service_id}/versions")
def e_versions(service_id: str) -> dict[str, Any]:
    try:
        return {"service_id": service_id, "versions": e.versions(service_id)}
    except DeError as err:
        raise HTTPException(status_code=404, detail={"error": err.to_dict()})


@app.get("/e/v1/services/{service_id}/versions/{version}/graph")
def e_graph(service_id: str, version: str) -> dict[str, Any]:
    try:
        return e.graph(service_id, version)
    except DeError as err:
        raise HTTPException(status_code=404, detail={"error": err.to_dict()})


@app.get("/e/v1/impact")
def e_impact(asset_id: str = Query(...)) -> dict[str, Any]:
    return e.impact(asset_id)


@app.post("/e/v1/services/{service_id}/versions/{version}/retire")
def e_retire(service_id: str, version: str, body: dict[str, Any] = Body(default={})) -> dict[str, Any]:
    _require_admin_access()
    _validate_json_body(body)
    try:
        return e.retire(service_id, version, bool(body.get("force")))
    except DeError as err:
        raise HTTPException(status_code=_status(err.code), detail={"error": err.to_dict()})


@app.post("/admin/evidence/purge")
def admin_purge(days: int | None = Query(default=None)) -> dict[str, Any]:
    _require_admin_access()
    if days is not None and not 0 <= days <= 3650:
        raise HTTPException(status_code=400, detail={"error": {
            "code": "INVALID_REQUEST",
            "message": "days 必须为 0 至 3650",
        }})
    return d3.purge(days)


@app.post("/e/v1/services/{service_id}/versions/{version}/invoke")
def e_invoke(service_id: str, version: str, body: dict[str, Any] = Body(...)) -> Any:
    _validate_json_body(body)
    try:
        out = e.invoke(service_id, version, body.get("input") or {},
                       channel=body.get("channel"),
                       principal=body.get("principal_context") or {},
                       correlation=body.get("correlation_context"))
        # PARTIAL 仍返回 200：有可用结果，只是不完整
        if out.get("status") == "FAILED":
            code = (out.get("error") or {}).get("code", "EXECUTION_ERROR")
            return JSONResponse(status_code=_status(code), content=out)
        return out
    except DeError as err:
        raise HTTPException(status_code=_status(err.code), detail={"error": err.to_dict()})


@app.post("/g/v1/decide")
def g_decide(body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    _validate_json_body(body)
    return MockAuthAdapter().decide(body.get("principal") or {},
                                    body.get("resource") or {},
                                    body.get("action", "EXECUTE"),
                                    body.get("context") or {})


def _status(code: str) -> int:
    return {"INVALID_REQUEST": 400, "AUTHORIZATION_DENIED": 403, "ASSET_UNAVAILABLE": 404,
            "VERSION_INCOMPATIBLE": 409, "CAPABILITY_UNAVAILABLE": 422,
            "RESOURCE_LIMIT_EXCEEDED": 429, "EXECUTION_ERROR": 502,
            "EXECUTION_TIMEOUT": 504,
            "INTERNAL_ERROR": 500}.get(code, 500)





