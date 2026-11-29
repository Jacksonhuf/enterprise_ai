"""对话演示的真 LLM 版：LLM 只做「理解问题」和「把结果讲成人话」，算数全交给 D/E。

与 demo.app.ask 的区别：
  * demo.app 是确定性映射（关键词 → 预设路径），用于稳定演示
  * 本模块用真 LLM 解析意图，能处理没预置过的问法

密钥读取顺序：
  1) 环境变量 DEEPSEEK_API_KEY
  2) DE_LLM_ENV_FILE 指向的文件（默认 ontoexec/.env）
  3) 都没有 → 抛 LLMConfigError，由 API 回退到确定性演示
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any

import httpx

from . import e as e_mod
from .errors import DeError
from .fg_json_store import loads_json

LLM_BASE = os.getenv("DE_LLM_BASE", "https://api.deepseek.com")
LLM_MODEL = os.getenv("DE_LLM_MODEL", "deepseek-flash")
ENV_FILE = Path(os.getenv("DE_LLM_ENV_FILE", str(Path(__file__).resolve().parent.parent / ".env")))
MAX_LLM_RESPONSE_BYTES = 1024 * 1024
MAX_LLM_ENV_BYTES = 1024 * 1024
MAX_LLM_KEY_LENGTH = 512

# F 侧集成知识：指标/规则入参（D/E 目录里没有，见 ISSUE-007 / #244）
METRIC_ARGS = {
    "metric.inventory.available": ["item", "plant"],
    "metric.wc.daily_capacity": ["workCenter"],
    "metric.wc.overtime_cost": ["workCenter", "hours"],
    "metric.order.earliest_completion": ["order"],
    "metric.supplier.lead_time": ["supplier"],
    "metric.supplier.delivery_score": ["supplier"],
    "metric.order.priority_downgrade_cost": ["order", "delayDays"],
    "metric.operation.duration": ["order"],
}
# 口语 → 系统编码（正式应走 A4/B1 术语解析）
GLOSSARY = {
    "芯片": "COMP_CHIP_X1", "核心芯片": "COMP_CHIP_X1",
    "主板": "COMP_BOARD_A", "结构件": "COMP_CASE_A", "机壳": "COMP_CASE_A",
    "测试套件": "COMP_TESTKIT", "面板": "COMP_PANEL_C",
    "替代芯片": "COMP_CHIP_X1_ALT", "替换料": "COMP_CHIP_X1_ALT", "替代料": "COMP_CHIP_X1_ALT",
    "a100": "FG_A100", "网关": "FG_A100", "智能网关": "FG_A100",
    "b200": "FG_B200", "控制器": "FG_B200",
    "c300": "FG_C300", "d400": "FG_D400",
    "smt-01": "WC_SMT_01", "smt01": "WC_SMT_01", "组装": "WC_ASM_01",
    "测试线": "WC_TEST_01", "包装": "WC_PACK_01", "手工": "WC_MANUAL_01",
}

SYSTEM_INTENT = """你是制造企业供应链 ATP 助手的前端解析器。把用户的一句话转成调用后端所需的结构化任务。

只输出 JSON，不要解释、不要 Markdown。二选一：
{"kind":"SERVICE","service_id":"...","version":"1.0.0","input":{...},"plan":"一句中文说明"}
{"kind":"TASK","capability_type":"...","asset_id":"...","payload":{...},"plan":"一句中文说明"}

规则：
1) 服务输入参数名必须来自目录里该服务的 inputs，一个字符都不能改；没给的参数不要传（不要空串）。
2) 指标用 metrics[].args 的参数名，规则用 rules[].args，不要自造 item_name / metric_refs。
3) 数字只在用户明确给出时才填；没给就留空，不要猜。
4) 选服务：加急插单→rush-insert；数量提高→qty-increase(new_qty)；物料延迟→material-delay；产能爆满→capacity-bottleneck；只问能不能交→commit-check。
5) 用户说"这单/那单"时，看上下文里的订单号；没有就留空，让调用方去解析。
6) payload 形状必须照下面，不要自创（尤其 BASIC_METRIC 必须有 metric_ref）：
   BASIC_METRIC  → {"metric_ref":"metric.inventory.available","item":"FG_A100","plant":"PLANT1"}
   BASIC_RULE    → {"rule_ref":"rule.moq.min_batch","inputs":{"qty":120,"min_batch":100}}
   RELATIONAL_SEMANTIC_QUERY → {"entity_type":"CustomerOrder","filters":[{"property":"orderId","operator":"eq","value":"SO1001"}]}
   GRAPH_QUERY   → {"start":{"entity":"CustomerOrder","id":"SO1001"},"relations":["triggers"],"depth":2}
   DOCUMENT_RETRIEVAL → {"query":"贴片工艺","top_k":3}
   指标入参只允许 metrics[].args 里列出的名字；不要写成 metrics 数组或 metric 字段。
"""

SYSTEM_TALK = """你是制造企业供应链业务助手，正在和业务同事对话。后端已经算完，你只负责用自然的话回答。

只输出 JSON：
{"reply":"给同事看的回答","brief":{"did":"做了什么","data":"用了哪些数据","basis":"依据是什么","conclusion":"结论是什么","check":"怎么复核"}}

reply 的要求：
1) 像同事回话，2~4 句，先直接给结论，再给关键数字；不要分点、不要编号、不要标题。
2) 只用后端给的数据，禁止自己算、补数、推测；不出现表名、字段名、SQL、JSON 键名、技术标识。
3) 有数字就带单位；要明确"能/不能/需补料/需延期/没有数据"。
4) 状态不是成功或数据为空时，直说没查到/没算出来，不要编。

brief 的要求：每个字段一句话，给旁边面板展示用；不要出现技术标识。
"""


class LLMConfigError(RuntimeError):
    pass


def _validated_key(value: str, source: str) -> str:
    key = value.strip()
    if (
        len(key) < 16
        or len(key) > MAX_LLM_KEY_LENGTH
        or any(char.isspace() or ord(char) < 32 for char in key)
    ):
        raise LLMConfigError(f"LLM 密钥配置无效：{source}")
    return key


def _env_file_key() -> str:
    if not ENV_FILE.exists():
        raise LLMConfigError("未配置 LLM 密钥")
    try:
        if ENV_FILE.stat().st_size > MAX_LLM_ENV_BYTES:
            raise LLMConfigError("LLM 环境文件过大")
        lines = ENV_FILE.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeError) as exc:
        raise LLMConfigError("LLM 环境文件不可读") from exc
    values = []
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("export "):
            stripped = stripped[7:].lstrip()
        name, separator, value = stripped.partition("=")
        if separator and name.strip() == "DEEPSEEK_API_KEY":
            value = value.strip()
            if (
                len(value) >= 2
                and value[0] == value[-1]
                and value[0] in ("'", '"')
            ):
                value = value[1:-1]
            values.append(_validated_key(value, "DEEPSEEK_API_KEY"))
    if not values:
        raise LLMConfigError("未配置 LLM 密钥")
    if len(set(values)) != 1:
        raise LLMConfigError("LLM 环境文件包含冲突密钥")
    return values[0]


def _key() -> str:
    k = os.getenv("DEEPSEEK_API_KEY")
    if k:
        return _validated_key(k, "DEEPSEEK_API_KEY")
    return _env_file_key()


def _chat(messages: list[dict[str, str]], *, json_mode: bool = False) -> str:
    body: dict[str, Any] = {"model": LLM_MODEL, "messages": messages, "temperature": 0.1}
    if json_mode:
        body["response_format"] = {"type": "json_object"}
    key = _key()
    for _ in range(3):
        try:
            r = httpx.post(f"{LLM_BASE}/chat/completions",
                           headers={"Authorization": f"Bearer {key}",
                                    "Content-Type": "application/json"},
                           json=body, timeout=90)
            r.raise_for_status()
            if len(r.content) > MAX_LLM_RESPONSE_BYTES:
                raise ValueError("LLM response is too large")
            content = r.json()["choices"][0]["message"]["content"]
            if not isinstance(content, str) or not content.strip():
                raise ValueError("LLM response content is invalid")
            return content
        except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError):
            continue
    raise LLMConfigError("LLM 调用失败，已回退确定性演示")


def _intent(raw: str) -> dict[str, Any]:
    try:
        intent = loads_json(raw)
    except ValueError as exc:
        raise LLMConfigError("LLM 返回的意图不是有效JSON") from exc
    if not isinstance(intent, dict):
        raise LLMConfigError("LLM 返回的意图必须是对象")
    kind = intent.get("kind")
    if kind == "SERVICE":
        if (
            not isinstance(intent.get("service_id"), str)
            or not intent["service_id"].strip()
            or (
                intent.get("version") is not None
                and (
                    not isinstance(intent["version"], str)
                    or not intent["version"].strip()
                )
            )
            or not isinstance(intent.get("input", intent.get("payload", {})), dict)
        ):
            raise LLMConfigError("LLM 返回的服务意图不完整")
    elif kind == "TASK":
        if (
            intent.get("capability_type") not in {
                "RELATIONAL_SEMANTIC_QUERY",
                "GRAPH_QUERY",
                "DOCUMENT_RETRIEVAL",
                "BASIC_METRIC",
                "BASIC_RULE",
            }
            or not isinstance(intent.get("asset_id"), str)
            or not intent["asset_id"].strip()
            or not isinstance(intent.get("payload"), dict)
        ):
            raise LLMConfigError("LLM 返回的执行意图不完整")
    else:
        raise LLMConfigError("LLM 返回了不支持的意图类型")
    return intent


def _catalog() -> dict[str, Any]:
    from . import store
    from .capabilities_ext import EXT_METRICS

    services = []
    for row in store.list_services() or []:
        sid = row.get("service_id") if isinstance(row, dict) else row[0]
        ver = row.get("version") if isinstance(row, dict) else row[1]
        rec = store.get_service_record(sid, ver)
        defn = rec[0] if rec else {}
        schema = (defn or {}).get("input_schema") or {}
        services.append({
            "service_id": sid, "version": ver,
            "purpose": ((defn or {}).get("purpose") or "")[:90],
            "inputs": sorted((schema.get("properties") or {}).keys()),
        })
    metrics = [{"ref": k, "args": v} for k, v in METRIC_ARGS.items()]
    metrics += [{"ref": m, "args": []} for m in sorted(EXT_METRICS)[:10]]
    return {
        "capabilities": ["RELATIONAL_SEMANTIC_QUERY", "BASIC_METRIC", "BASIC_RULE",
                         "GRAPH_QUERY", "DOCUMENT_RETRIEVAL"],
        "assets": ["asset:supplychain.customer_order", "asset:supplychain.inventory",
                   "asset:supplychain.production_order", "asset:supplychain.work_center",
                   "asset:supplychain.finished_item", "asset:supplychain.document"],
        "metrics": metrics,
        "services": services,
    }


def _resolve_terms(obj: Any) -> Any:
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if k in ("item", "item_id", "itemId", "item_name", "itemName", "material", "product") and isinstance(v, str):
                out[k] = GLOSSARY.get(v.strip().lower(), GLOSSARY.get(v.strip(), v))
            elif k in ("work_center", "workCenter") and isinstance(v, str):
                out[k] = GLOSSARY.get(v.strip().lower(), v)
            else:
                out[k] = _resolve_terms(v)
        return out
    if isinstance(obj, list):
        return [_resolve_terms(x) for x in obj]
    return obj


def _orders() -> list[dict[str, Any]]:
    from .adapters import MockC2Adapter
    try:
        return MockC2Adapter().execute({"entity_type": "CustomerOrder",
                                        "filters": []}, {})["rows"][:10]
    except Exception:  # noqa: BLE001
        return []


def _pick_order(question: str, hint: str) -> str:
    m = re.search(r"SO\d{4}", question)
    if m:
        return m.group(0)
    if "华东终端" in question or "VIP" in question:
        return "SO1001"
    if "SMT" in question or "产能" in question or "芯片" in question:
        return "SO1002"
    return hint or ""


def ask_llm(question: str, *, user: str = "u_manager", context_hint: str = "") -> dict[str, Any]:
    cat = _catalog()
    payload: dict[str, Any] = {"问题": question, "可用目录": cat}
    if context_hint:
        payload["上下文"] = context_hint
    raw = _chat([{"role": "system", "content": SYSTEM_INTENT},
                 {"role": "user", "content": json.dumps(payload, ensure_ascii=False)}],
                json_mode=True)
    intent = _intent(raw)

    inp = intent.get("input") or intent.get("payload") or {}
    # 修 LLM 常见错形状：metrics:[{ref,args}] / metric:"..." / 嵌套 args
    if isinstance(inp.get("metrics"), list) and inp["metrics"]:
        first = inp.pop("metrics")[0] or {}
        inp.setdefault("metric_ref", first.get("ref") or first.get("metric_ref"))
        for k, v in (first.get("args") or {}).items():
            inp.setdefault(k, v)
    if isinstance(inp.get("metric"), str):
        inp.setdefault("metric_ref", inp.pop("metric"))
    if isinstance(inp.get("args"), dict):
        for k, v in inp.pop("args").items():
            inp.setdefault(k, v)
    if intent.get("capability_type") == "BASIC_METRIC" and not inp.get("metric_ref"):
        inp["metric_ref"] = "metric.inventory.available"
    if isinstance(inp.get("args"), dict):
        inp.update(inp.pop("args"))
    inp = _resolve_terms(inp)
    # 部署只有一个厂：指标查库存时补默认厂区（F 侧已知配置）
    if str(inp.get("metric_ref", "")).startswith("metric.inventory.") and not inp.get("plant"):
        inp["plant"] = "PLANT1"

    # 实体解析：服务要 order_id 但用户没给
    svc_inputs = next((s["inputs"] for s in cat["services"]
                       if s["service_id"] == intent.get("service_id")), [])
    if intent.get("kind") == "SERVICE" and "order_id" in svc_inputs and not str(inp.get("order_id") or "").strip():
        oid = _pick_order(question, context_hint)
        if oid:
            inp["order_id"] = oid

    principal = {"user_id": user, "roles": ["manager"]}
    if intent.get("kind") == "SERVICE":
        sid, ver = intent["service_id"], intent.get("version", "1.0.0")
        try:
            out = e_mod.invoke(sid, ver, inp, principal=principal)
            status = out.get("status")
            evidence_refs = out.get("evidence_refs") or []
            execution_ids = out.get("execution_ids") or []
            data = out.get("data")
            steps = out.get("steps") or []
        except DeError as err:
            out = {"status": "FAILED", "error": err.to_dict(), "evidence_refs": []}
            status, evidence_refs, execution_ids, data, steps = "FAILED", [], [], None, []
        path = "E"
        service = {"service_id": sid, "version": ver}
    else:
        from . import d as d_mod
        import uuid
        env = {
            "task_id": f"llm_{uuid.uuid4().hex[:10]}",
            "capability_type": intent["capability_type"],
            "target": {"asset_id": intent["asset_id"]},
            "payload": inp,
            "correlation_context": {"request_id": "llm-chat"},
            "principal_context": principal,
        }
        result, http = d_mod.handle(env)
        out = result
        status = result.get("status")
        evidence_refs = [result.get("evidence_ref")] if result.get("evidence_ref") else []
        execution_ids = [result.get("execution_id")] if result.get("execution_id") else []
        data = result.get("data")
        steps = [{"id": "d1", "status": status}]
        path = "D"
        service = None

    evidence: dict[str, Any] = {}
    if evidence_refs:
        from . import store
        evidence = store.get_evidence(evidence_refs[0]) or {}

    # 内部口径说明不上桌（业务只需要结论）
    if isinstance(data, dict):
        data = {k: v for k, v in data.items() if k not in ("commitment_note", "commitment_error")}
    pack = {
        "用户问题": question,
        "解析出的意图": intent,
        "后端结果": {"status": status, "data": data,
                     "error": (out.get("error") or {}) if isinstance(out, dict) else None},
        "证据摘要": {
            "evidence_id": evidence.get("evidence_id"),
            "数据时点": (evidence.get("data_snapshot") or {}).get("as_of"),
            "命中规则": [r.get("id") for r in (evidence.get("rules_applied") or [])],
            "摘要": (evidence.get("result_digest") or "")[:20],
        },
    }
    raw_talk = _chat([{"role": "system", "content": SYSTEM_TALK},
                      {"role": "user", "content": json.dumps(pack, ensure_ascii=False)}], json_mode=True)
    try:
        talk = loads_json(raw_talk)
        text = (talk.get("reply") or "").strip()
        brief = talk.get("brief") or {}
    except Exception:  # noqa: BLE001
        text, brief = raw_talk.strip(), {}

    return {
        "text": text,
        "brief": brief,
        "path": path,
        "understood": {"intent": intent.get("plan") or intent.get("capability_type"),
                       "order_id": inp.get("order_id") or ""},
        "evidence_refs": evidence_refs,
        "execution_ids": execution_ids,
        "result": {"status": status, "steps": steps, "service": service, "data": data},
        "llm": {"model": LLM_MODEL, "intent": intent},
    }
