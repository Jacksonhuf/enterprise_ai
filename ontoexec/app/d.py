"""D 门面：D1 → D2 → D3，产出契约化的结果。"""
from __future__ import annotations

import time
import json
from datetime import datetime, timezone
from typing import Any

from . import contracts, d1, d2, d3, formal_execution, step_results, store
from .errors import DeError
from .fg_json_store import loads_json


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def handle(env: dict[str, Any], *, step=None) -> tuple[dict[str, Any], int]:
    """返回 (result, http_status)，并为本次任务的模块日志绑定 trace。"""
    from .module_trace import current_trace_id, record, timed, trace_scope

    task_id = (env or {}).get("task_id") or ""
    with trace_scope(current_trace_id() or task_id or None):
        clock = timed()
        result, status = _handle(env, step=step)
        record("D", "task_execution", call_id=task_id or None,
               execution_id=result.get("execution_id"), result=result["status"],
               input={"capability": result.get("meta", {}).get("capability_type")},
               output={"http_status": status}, duration_ms=clock.elapsed_ms)
        return result, status


def _handle(env: dict[str, Any], *, step=None) -> tuple[dict[str, Any], int]:
    """返回 (result, http_status)。"""
    task_id = (env or {}).get("task_id") or ""
    started = time.perf_counter()

    # F/G integration must authorize before replay, including after revocation.
    from .fg_context import authorization
    resolved = None
    if authorization.get() is not None or step is not None:
        try:
            resolved = d1.validate(env)
            if step is not None:
                resolved["method"] = step_results.prepare(resolved, step)
                if (time.perf_counter() - started) * 1000 > resolved["timeout_ms"]:
                    raise DeError("EXECUTION_TIMEOUT", "前序证据复核超时", stage="D1")
        except DeError as e:
            # 受信路径的前置校验同样要按契约返回失败，而不是把异常抛给调用方
            return _failed(env, e, int((time.perf_counter() - started) * 1000),
                           persist=not store.get_task(task_id)), _http_status(e)

    # 幂等：同 task_id 直接回放；但内容不同必须报冲突，不能静默丢弃新请求
    if task_id:
        prev = store.get_task(task_id)
        if prev and prev.get("result"):
            try:
                prev_env = loads_json(prev.get("envelope") or "{}")
            except Exception:  # noqa: BLE001
                prev_env = {}
            prior_step = prev_env.pop("_method_selection", None)
            if prior_step != step or _fingerprint(prev_env) != _fingerprint(env):
                err = DeError("IDEMPOTENCY_CONFLICT",
                              "同一 task_id 上次请求内容不同；换 task_id 重提或先查上次结果",
                              stage="D1",
                              detail={"task_id": task_id, "hint": "GET /d/v1/tasks/{task_id}"})
                # 冲突不覆盖已存任务，否则会把原结果冲掉、重放也会失真
                return _failed(env, err, int((time.perf_counter() - started) * 1000),
                               persist=False), 409
            from .c2_inproc import is_collection
            if env.get("capability_type") == "RELATIONAL_SEMANTIC_QUERY" and is_collection(env.get("payload")):
                err = DeError("VERSION_INCOMPATIBLE", "集合查询必须重新核权，请使用新的任务号")
                return _failed(env, err, 0, persist=False), 409
            # C1 must reauthorize facts; a stored result may also be from demo mode.
            if env.get("capability_type") != "GRAPH_QUERY":
                result = loads_json(prev["result"])
                try:
                    if step is not None:
                        step_results.replay(resolved, result)
                    elif resolved:
                        formal_execution.replay(resolved, result)
                    elif (prev_env.get("principal_context") or {}).get("application_id"):
                        raise DeError("AUTHORIZATION_DENIED", "重放需要当前委托身份")
                except DeError as e:
                    return _failed(env, e, 0, persist=False), _http_status(e)
                return result, 200

    try:
        resolved = resolved or d1.validate(env)
    except DeError as e:
        return _failed(env, e, int((time.perf_counter() - started) * 1000)), _http_status(e)

    try:
        validated_at = time.perf_counter()
        outcome = d2.dispatch(resolved)
        if outcome.get("steps"):
            outcome["steps"][0]["validation_ms"] = int((validated_at - started) * 1000)
        if step is not None:
            step_results.require(resolved["method"] == step_results.prepare(resolved, step))
            outcome["steps"][0]["reviewed"]["method"] = resolved["method"]["trace"]
        if (step is not None or resolved["asset"].get("reviewed_task") or resolved["asset"].get("from_a4")):
            if (time.perf_counter() - started) * 1000 > resolved["timeout_ms"]:
                raise DeError("EXECUTION_TIMEOUT", "正式任务与证据核验超时", stage="D2")
    except DeError as e:
        return _failed(env, e, int((time.perf_counter() - started) * 1000), resolved=resolved), _http_status(e)
    except Exception:  # 兜底
        err = DeError("INTERNAL_ERROR", "未预期执行异常", stage="D2")
        return _failed(env, err, int((time.perf_counter() - started) * 1000)), 500

    duration = int((time.perf_counter() - started) * 1000)
    ref = d3.record(resolved, outcome, task_id)
    result = {
        "task_id": task_id,
        "execution_id": ref["execution_id"],
        "status": outcome["status"],
        "data": outcome["data"],
        "error": None,
        "meta": {
            "capability_type": env["capability_type"],
            "capability_version": d2.VERSIONS.get(env["capability_type"], "1.0.0"),
            "asset_id": resolved["asset"]["id"],
            "asset_version": resolved["asset"]["version"],
            "duration_ms": duration,
            "degraded": bool(outcome.get("degraded")),
            "plan_step_key": ((env.get("correlation_context") or {}).get("plan_step_key")
                              if isinstance(env.get("correlation_context"), dict) else None),
        },
        "evidence_ref": ref["evidence_id"],
    }
    contracts.result(result)  # 出参自检：不合契约宁可报错
    store.save_execution({"execution_id": ref["execution_id"], "task_id": task_id,
                          "capability_type": env["capability_type"],
                          "capability_version": result["meta"]["capability_version"],
                          "status": outcome["status"], "duration_ms": duration,
                          "created_at": _now()})
    stored = env if step is None else dict(env, _method_selection=step)
    store.save_task(task_id, stored, outcome["status"], ref["execution_id"], _now(), None, result)
    d3.audit({"event": "d.executed", "task_id": task_id,
              "execution_id": ref["execution_id"], "status": outcome["status"],
              "capability_type": env["capability_type"], "at": _now()})
    return result, 200


def _fingerprint(env: dict[str, Any]) -> str:
    """比较"是不是同一个请求"，忽略 task_id/时间戳这类每次都会变的字段。"""
    import hashlib
    body = {k: v for k, v in (env or {}).items()
            if k not in ("task_id", "correlation_context")}
    return hashlib.sha256(json.dumps(body, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


def _failed(env: dict[str, Any], err: DeError, duration: int,
            resolved: dict[str, Any] | None = None,
            persist: bool = True) -> dict[str, Any]:
    task_id = (env or {}).get("task_id") or ""
    ref = d3.record(
        resolved or {"envelope": env, "asset": {"id": "unknown", "version": "unknown"},
                     "asset_kind": "B1", "obligations": []},
        {"data": None, "steps": [], "rules_applied": [], "status": "FAILED"},
        task_id,
    )
    result = {
        "task_id": task_id,
        "execution_id": ref["execution_id"],
        "status": "FAILED",
        "data": None,
        "error": err.to_dict(),
        "meta": {
            "capability_type": (env or {}).get("capability_type", "UNKNOWN"),
            "capability_version": "1.0.0",
            "asset_id": ((env or {}).get("target") or {}).get("asset_id", "unknown"),
            "duration_ms": duration,
            "degraded": False,
        },
        "evidence_ref": ref["evidence_id"],
    }
    contracts.result(result)
    if persist and task_id:
        store.save_task(task_id, env, "FAILED", ref["execution_id"], _now(), err.code, result)
    if persist:
        d3.audit({"event": "d.failed", "task_id": task_id, "code": err.code, "at": _now()})
    return result


def _http_status(err: DeError) -> int:
    return {
        "REFERENCE_NOT_READY": 409,
        "INVALID_REQUEST": 400,
        "AUTHORIZATION_DENIED": 403,
        "ASSET_UNAVAILABLE": 404,
        "VERSION_INCOMPATIBLE": 409,
        "CAPABILITY_UNAVAILABLE": 422,
        "RESOURCE_LIMIT_EXCEEDED": 429,
        "EXECUTION_TIMEOUT": 504,
        "EXECUTION_ERROR": 502,
        "INTERNAL_ERROR": 500,
    }.get(err.code, 500)
