"""D1 校验与解析。

对外两个口子：
  validate(env)   → 通过返回 resolved，失败抛 DeError（执行路径用）
  diagnose(env)   → 永远返回逐项检查清单（控制台/联调用，能看清每一步过没过）
"""
from __future__ import annotations

from copy import deepcopy
from typing import Any, Callable

from . import b2_execution, contracts, metric_facts
from . import resolver
from .b2_binding import check_handler
from .config import DATA_DIR
from .errors import DeError
from .fg_json_store import read_json

CAPABILITY_TYPES = {
    "RELATIONAL_SEMANTIC_QUERY", "GRAPH_QUERY", "DOCUMENT_RETRIEVAL",
    "BASIC_METRIC", "BASIC_RULE",
}
MAX_LIMIT = 1000
MAX_TIMEOUT = 30000


def _assets() -> dict[str, Any]:
    p = DATA_DIR / "assets.json"
    if not p.exists():
        return {}
    return read_json(p)


# ---------------------------------------------------------------- 单项检查
FORBIDDEN_KEYS = ("sql", "cypher", "sparql", "script")


def _c_envelope(env: dict, ctx: dict) -> str:
    from . import asset_resolver

    payload = env.get("payload")
    if isinstance(payload, dict):
        bad = [k for k in FORBIDDEN_KEYS if k in payload]
        if bad:
            raise DeError(
                "INVALID_REQUEST",
                f"payload 不允许包含 {', '.join(bad)}：只接受结构化查询意图，"
                f"不接受直接下发 SQL / SPARQL / Cypher / 脚本",
                detail={"field": "payload", "forbidden": bad,
                        "allowed": sorted(payload.keys())},
            )
    if (isinstance(payload, dict) and env.get("capability_type") == "BASIC_RULE"
            and b2_execution.handler("BASIC_RULE", payload) and asset_resolver.configured() is not None):
        # The external RulePayload contains only inputs. Resolve the internal adapter on the server.
        contracts.envelope({**env, "payload": dict(payload, rule_ref=b2_execution.RULE)})
    else:
        contracts.envelope(env)
    if env["capability_type"] == "GRAPH_QUERY":
        mode = resolver.graph_mode()
        if mode == "off":
            raise DeError("CAPABILITY_UNAVAILABLE", "Graph traversal is disabled", stage="D1")
        if mode == "http":
            from .c1_graph_http import GraphSelector

            try:
                GraphSelector.parse(payload)
            except DeError as error:
                raise DeError(error.code, str(error), stage="D1") from error
        elif not isinstance(payload["start"], dict):
            raise DeError("INVALID_REQUEST", "Mock graph requires a fixture selector", stage="D1")
    return "六字段齐全，类型正确"


def _c_capability(env: dict, ctx: dict) -> str:
    cap = env["capability_type"]
    if cap not in CAPABILITY_TYPES:
        raise DeError("CAPABILITY_UNAVAILABLE", f"未启用的能力类型：{cap}",
                      detail={"known": sorted(CAPABILITY_TYPES)})
    return f"{cap} 已启用"



def _pick_mapping(execution: dict, env: dict) -> dict | None:
    """从受信上下文给出的候选中确定唯一 Mapping；歧义/缺失一律拒绝。"""
    candidates = execution.get("candidates") or execution.get("mappings") or []
    if not isinstance(candidates, list) or not candidates:
        return None
    if len(candidates) == 1 and isinstance(candidates[0], dict):
        return candidates[0]
    payload = env.get("payload") or {}
    hints = {
        "mapping_id": payload.get("mapping_id") or (env.get("target") or {}).get("mapping_id"),
        "iri": payload.get("iri") or (env.get("target") or {}).get("iri"),
        "semantic_kind": payload.get("semantic_kind") or (env.get("target") or {}).get("semantic_kind"),
    }
    matches = []
    for cand in candidates:
        if not isinstance(cand, dict):
            continue
        if any(hints.values()) and all(not value or cand.get(k) == value for k, value in hints.items()):
            matches.append(cand)
    if len(matches) == 1:
        return matches[0]
    raise DeError(
        "ASSET_UNAVAILABLE",
        "受信执行上下文提供了多个候选 Mapping，无法唯一确定",
        detail={"candidates": len(candidates), "matched": len(matches)},
    )

def _c_asset(env: dict, ctx: dict) -> str:
    from . import asset_resolver
    from .fg_context import authorization, planning_service_step

    asset_id = env["target"]["asset_id"]
    a4_resolver = asset_resolver.configured()
    from . import c2_inproc
    if (a4_resolver is None and authorization.get() is not None
            and c2_inproc.configured() is not None and c2_inproc.evidence_var.get() is not None):
        raise DeError("CAPABILITY_UNAVAILABLE", "正式执行缺少 A4，不允许使用演示资产")

    # 正式模式（DE_A4_MODE=abc）：每次执行都从 A4 读 EXECUTION_CONTEXT，
    # 不允许用本地 assets.json 静默兜底（否则正式环境会拿演示资产出结论）。
    if a4_resolver is not None:
        auth = authorization.get()
        if auth is None:
            raise DeError("ASSET_UNAVAILABLE",
                          "A4 模式缺少受信请求上下文，拒绝使用本地资产兜底",
                          detail={"asset_id": asset_id, "mode": "abc"})
        item, version = a4_resolver.context(auth, asset_id, "EXECUTION_CONTEXT")
        asset_meta = item.get("asset") or {}
        asset_kind = str(asset_meta.get("kind") or "")
        if asset_kind in ("B2_METRIC", "B2_RULE"):
            expected = "BASIC_METRIC" if asset_kind == "B2_METRIC" else "BASIC_RULE"
            if env["capability_type"] != expected:
                raise DeError("CAPABILITY_UNAVAILABLE",
                              "B2 资产与能力类型不匹配",
                              detail={"asset_kind": asset_kind,
                                      "capability_type": env["capability_type"]})
            professional = item.get("professional_content") or item.get("professional") or {}
            reference = asset_meta.get("professional_ref") or {}
            object_id = reference.get("object_id") or professional.get("object_id")
            facts = expected == "BASIC_METRIC" and env["payload"].get("metric_ref") == metric_facts.HANDLER
            reviewed = b2_execution.handler(expected, env["payload"])
            port = "metric_workbench" if expected == "BASIC_METRIC" else "rule_workbench"
            if not (reviewed or facts) and getattr(c2_inproc.configured(), port, None):
                raise DeError("INVALID_REQUEST", "正式提供方不接受客户端指定处理器")
            handler = reviewed or (metric_facts.HANDLER if facts else check_handler(env, object_id))
            digest = professional.get("definition_digest") or asset_meta.get("digest")
            revision = asset_meta.get("lifecycle_revision", professional.get("activation_revision"))
            if (not isinstance(digest, str) or not asset_resolver.DIGEST.fullmatch(digest)
                    or type(revision) is not int or revision < 1 or asset_meta.get("status") != "EFFECTIVE"):
                raise DeError("ASSET_UNAVAILABLE", "B2 专业版本或生效证据无效",
                              detail={"asset_id": asset_id, "object_id": object_id})
            asset = {
                "id": asset_id,
                "version": version,
                "status": asset_meta["status"],
                "kind": asset_kind,
                "name": professional.get("title") or professional.get("name"),
                "digest": digest,
                "activation_revision": revision,
                "professional_ref": reference or None,
                "b2_object_id": object_id,
                "handler_ref": handler,
                "execution_readiness": item.get("execution_readiness") or "PROFESSIONAL_ONLY",
            }
            if reviewed:
                task = b2_execution.resolve(asset, env)
                asset.update(reviewed_task=b2_execution._pin(env, task), execution_readiness="READY")
            if facts:
                if env["target"].get("asset_version") != version or not str(version).isdecimal():
                    raise DeError("VERSION_INCOMPATIBLE", "明细计算要求精确专业版本")
                task = metric_facts.resolve(asset, env["payload"], env["task_id"])
                asset.update(fact_review=task["review_ref"], fact_request=task["request"].request_digest,
                             execution_readiness="READY")
            ctx["asset"] = asset
            return f"{asset_id}@{version} B2 专业资产已核验"
        if asset_kind == "B2_TERM" or asset_kind.startswith("B3"):
            raise DeError("CAPABILITY_UNAVAILABLE", "目标不是可执行资产", stage="D1")
        is_b1_action = asset_kind in ("B1", "B1_MODEL") and env["capability_type"] not in (
            "RELATIONAL_SEMANTIC_QUERY", "GRAPH_QUERY")
        if is_b1_action and not (env["capability_type"] == "BASIC_RULE"
                                 and planning_service_step.get() == (asset_id, env["payload"].get("rule_ref"))):
            raise DeError("CAPABILITY_UNAVAILABLE", "语义模型目标与执行能力不匹配")
        if item.get("execution_readiness") != "READY":
            raise DeError(
                "ASSET_UNAVAILABLE",
                "A4 资产尚未提供可执行的正式配置",
                detail={"asset_id": asset_id,
                        "execution_readiness": item.get("execution_readiness")},
            )
        professional = item.get("professional_content") or item.get("professional") or {}
        execution = item.get("execution") or {}
        references = execution.get("references") or {}
        chosen = _pick_mapping(execution, env)
        if chosen is not None:
            execution = {**execution, "config_ref": chosen.get("config_ref") or execution.get("config_ref")}
        config_ref = references.get("config_ref") or execution.get("config_ref") or {}
        config_key = config_ref.get("key") or {}
        if is_b1_action and (config_key.get("asset_id") != asset_id
                             or config_key.get("mapping_id") != "abc-val-replenishment"):
            raise DeError("CAPABILITY_UNAVAILABLE", "补货服务未绑定正式映射")
        asset = {
            "id": asset_id,
            "version": version,
            "status": "EFFECTIVE",
            "kind": "B1",
            "name": professional.get("asset_name"),
            # 保留受信 A4 的精确引用，不在 D1 重建/写死 B1 快照
            "digest": professional.get("package_digest") or asset_meta.get("digest") or item.get("digest"),
            "activation_revision": professional.get("activation_revision"),
            "mapping_id": (chosen or {}).get("mapping_id") or config_key.get("mapping_id"),
            "mapping_version": (chosen or {}).get("mapping_id") or config_key.get("mapping_id"),
            "config_ref": config_ref or None,
            "runtime_config_version": (str(config_ref.get("revision"))
                                       if config_ref.get("revision") is not None else None),
            "compatibility_proof": (references.get("compatibility_ref")
                                     or (execution.get("version_compatibility") or {}).get("proof_ref")),
            # G1 提供正式 scope_ref 时原样保留；没有就不编造
            "scope_ref": execution.get("scope_ref") or item.get("scope_ref"),
            "execution_refs": execution or None,
            "from_a4": True,
            "execution_readiness": "READY",
        }
    else:
        assets = _assets()
        asset = assets.get(asset_id)
        if not asset:
            raise DeError("ASSET_UNAVAILABLE", f"资产不存在：{asset_id}",
                          detail={"asset_id": asset_id, "known": sorted(assets)})
        asset = dict(asset)
        asset_kind = str(asset.get("kind") or "")
        if asset_kind == "B2_TERM" or asset_kind.startswith("B3"):
            raise DeError("CAPABILITY_UNAVAILABLE", "目标不是可执行资产", stage="D1")
        if asset_kind in ("B2_METRIC", "B2_RULE"):
            expected = "BASIC_METRIC" if asset_kind == "B2_METRIC" else "BASIC_RULE"
            if env["capability_type"] != expected:
                raise DeError("CAPABILITY_UNAVAILABLE",
                              "B2 资产与能力类型不匹配",
                              detail={"asset_kind": asset_kind,
                                      "capability_type": env["capability_type"]})
            object_id = asset.get("b2_object_id") or asset.get("object_id")
            handler = check_handler(env, object_id, asset.get("handler_ref"))
            digest = asset.get("digest")
            if not isinstance(digest, str) or not asset_resolver.DIGEST.fullmatch(digest) or not asset.get("version"):
                raise DeError("ASSET_UNAVAILABLE", "B2 专业定义摘要或版本无效",
                              detail={"asset_id": asset_id, "object_id": object_id})
            asset.update({
                "id": asset_id,
                "b2_object_id": object_id,
                "handler_ref": handler,
                "execution_readiness": asset.get("execution_readiness") or "READY",
            })

    if asset.get("status") != "EFFECTIVE":
        raise DeError("ASSET_UNAVAILABLE", f"资产状态为 {asset.get('status')}",
                      detail={"asset_id": asset_id, "asset_status": asset.get("status")})
    ctx["asset"] = asset
    return f"{asset_id}@{asset['version']} 生效中"


def _c_version(env: dict, ctx: dict) -> str:
    asset = ctx["asset"]
    want = env["target"].get("asset_version")
    if want and want != asset.get("version"):
        raise DeError("VERSION_INCOMPATIBLE",
                      f"请求版本 {want} 与当前有效版本 {asset.get('version')} 不兼容",
                      detail={"requested": want, "effective": asset.get("version")})
    return f"版本兼容（{asset.get('version')}）"


def _c_auth(env: dict, ctx: dict) -> str:
    correlation = env.get("correlation_context") or {}
    decision = resolver.g1().decide(
        env.get("principal_context") or {},
        {"type": "asset", "id": env["target"]["asset_id"]},
        "EXECUTE",
        {
            "task_id": env["task_id"],
            "capability_type": env["capability_type"],
            "request_id": (
                correlation.get("request_id")
                if isinstance(correlation, dict)
                else None
            ),
        },
    )
    ctx["decision"] = decision
    if decision.get("decision") != "ALLOW":
        raise DeError("AUTHORIZATION_DENIED", decision.get("reason", "拒绝"),
                      detail={"policy_id": decision.get("policy_id")})
    obs = decision.get("obligations") or []
    return f"ALLOW，携带 {len(obs)} 条 obligations"


def _c_limit(env: dict, ctx: dict) -> str:
    opts = env.get("execution_options") or {}
    limit = opts.get("limit", 100)
    from .fg_context import authorization, planning_service_step

    # Keep the v0.3 wire request and the stored idempotency envelope unchanged.
    direct_b2 = (env.get("capability_type") in ("BASIC_METRIC", "BASIC_RULE")
                 and authorization.get() is not None and planning_service_step.get() is None)
    timeout = opts.get("timeout_ms", MAX_TIMEOUT if direct_b2 else 5000)
    if type(limit) is not int or type(timeout) is not int:
        raise DeError("INVALID_REQUEST", "limit 和 timeout_ms 必须为整数",
                      detail={"limit": limit, "timeout_ms": timeout})
    if limit < 1 or limit > MAX_LIMIT:
        raise DeError("RESOURCE_LIMIT_EXCEEDED", f"limit 超过上限 {MAX_LIMIT}",
                      detail={"limit": limit})
    if timeout < 100 or timeout > MAX_TIMEOUT:
        raise DeError("RESOURCE_LIMIT_EXCEEDED", f"timeout_ms 超过上限 {MAX_TIMEOUT}",
                      detail={"timeout_ms": timeout})
    ctx["timeout_ms"] = timeout
    return f"limit={limit}, timeout={timeout}ms，均在约束内"


CHECKS: list[tuple[str, Callable[[dict, dict], str]]] = [
    ("① 信封结构", _c_envelope),
    ("② 能力类型", _c_capability),
    ("③ 资产有效性", _c_asset),
    ("④ 版本兼容", _c_version),
    ("⑤ 授权与数据范围", _c_auth),
    ("⑥ 执行约束", _c_limit),
]


def diagnose(env: dict) -> dict[str, Any]:
    """逐项检查，不提前中断——控制台要看到每一格。"""
    checks: list[dict[str, Any]] = []
    ctx: dict[str, Any] = {}
    for name, fn in CHECKS:
        try:
            detail = fn(env, ctx)
            checks.append({"name": name, "ok": True, "detail": detail})
        except DeError as e:
            checks.append({"name": name, "ok": False, "detail": e.message,
                           "error": e.to_dict()})
            # 后续检查依赖 ctx，缺了就跳过
            checks.append({"name": "（后续检查）", "ok": False,
                           "detail": "前置检查未通过，已跳过", "skipped": True})
            return {"ok": False, "checks": checks, "resolved": None}
    return {"ok": True, "checks": checks, "resolved": _resolved(env, ctx)}


def _resolved(env: dict, ctx: dict) -> dict[str, Any]:
    opts = env.get("execution_options") or {}
    asset = ctx["asset"]
    decision = ctx.get("decision") or {}
    return {
        "envelope": env,
        "asset": asset,
        "asset_kind": env["target"].get("asset_kind") or asset.get("kind", "B1"),
        "obligations": decision.get("obligations") or [],
        "policy_id": decision.get("policy_id"),
        "limit": int(opts.get("limit", 100)),
        "timeout_ms": ctx["timeout_ms"],
    }


def validate(env: dict[str, Any]) -> dict[str, Any]:
    """先判能力是否受支持，再走契约校验；避免被 schema 先拦成 INVALID_REQUEST。"""
    cap = (env or {}).get("capability_type")
    if cap and cap not in CAPABILITY_TYPES:
        raise DeError("CAPABILITY_UNAVAILABLE", f"能力不支持：{cap}", stage="D1",
                      detail={"field": "capability_type", "value": cap,
                              "allowed": sorted(CAPABILITY_TYPES)})

    d = diagnose(env)
    if d["ok"]:
        return d["resolved"]
    # 抛出第一个真正的失败项
    for c in d["checks"]:
        if not c["ok"] and not c.get("skipped"):
            err = c.get("error") or {}
            raise DeError(err.get("code", "INVALID_REQUEST"), err.get("message", c["detail"]),
                          stage=err.get("stage", "D1"), detail=err.get("detail") or {})
    raise DeError("INVALID_REQUEST", "校验未通过", stage="D1")


def apply_obligations(payload: dict[str, Any], obligations: list[dict[str, Any]]
                      ) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """把 G1 的行级约束合并进查询条件——不是只在门口拦一下。

    返回 (payload, skipped)。实体没有该属性时记入 skipped，进证据可查。
    """
    if not obligations:
        return payload, []
    from . import scenario

    out = deepcopy(payload)
    ir = dict(out.get("query_ir") or out)
    entity = ir.get("entity_type") or ir.get("entity")
    cols = scenario.columns_of(entity) if entity else {}
    filters = list(ir.get("filters") or [])
    skipped: list[dict[str, Any]] = []

    for ob in obligations:
        if not isinstance(ob, dict) or ob.get("type") != "ROW_FILTER":
            raise DeError(
                "AUTHORIZATION_DENIED",
                "G1 obligation cannot be applied at the data layer",
                detail={"reason": "unsupported_obligation"},
            )
        scope = ob.get("scope")
        if not isinstance(scope, dict) or not scope:
            raise DeError(
                "AUTHORIZATION_DENIED",
                "G1 obligation cannot be applied at the data layer",
                detail={"reason": "invalid_scope"},
            )
        for prop, allowed in scope.items():
            if not isinstance(allowed, list):
                raise DeError(
                    "AUTHORIZATION_DENIED",
                    "G1 obligation cannot be applied at the data layer",
                    detail={"reason": "invalid_scope_values"},
                )
            if not allowed:
                raise DeError(
                    "AUTHORIZATION_DENIED",
                    "G1 obligation cannot be applied at the data layer",
                    detail={"reason": "empty_scope_values"},
                )
            if prop not in cols:
                raise DeError(
                    "AUTHORIZATION_DENIED",
                    "G1 obligation cannot be applied at the data layer",
                    detail={"reason": "unsupported_property"},
                )
            existing_filters = [
                current for current in filters
                if current.get("property") == prop
            ]
            if not existing_filters:
                filters.append({"property": prop, "operator": "in", "value": allowed})
                continue
            for existing in existing_filters:
                if existing.get("operator") == "in":
                    narrowed = [
                        v for v in existing.get("value", [])
                        if v in allowed
                    ]
                    if not narrowed:
                        raise DeError(
                            "AUTHORIZATION_DENIED",
                            "G1 obligation cannot be applied at the data layer",
                            detail={"reason": "empty_filter_intersection"},
                        )
                    existing["value"] = narrowed
                elif existing.get("operator") == "eq":
                    if existing.get("value") not in allowed:
                        raise DeError(
                            "AUTHORIZATION_DENIED",
                            "G1 obligation cannot be applied at the data layer",
                            detail={"reason": "empty_filter_intersection"},
                        )
                else:
                    raise DeError(
                        "AUTHORIZATION_DENIED",
                        "G1 obligation cannot be applied at the data layer",
                        detail={"reason": "unsupported_filter_operator"},
                    )

    ir["filters"] = filters
    if "query_ir" in out:
        out["query_ir"] = ir
    else:
        out = ir
    return out, skipped
