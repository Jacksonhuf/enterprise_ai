"""D 门面：D1 → D2 → D3，产出契约化的结果。"""
from __future__ import annotations

import time
from datetime import datetime, timezone
from typing import Any

from . import contracts, d1, d2, d3, store
from .errors import DeError
from .fg_json_store import loads_json


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def handle(env: dict[str, Any]) -> tuple[dict[str, Any], int]:
    """返回 (result, http_status)。"""
    task_id = (env or {}).get("task_id") or ""
    started = time.perf_counter()

    # F/G integration must authorize before replay, including after revocation.
    from .fg_context import authorization
    if authorization.get() is not None:
        d1.validate(env)

    # 幂等：同 task_id 直接回放
    if task_id:
        prev = store.get_task(task_id)
        if prev and prev.get("result"):
            return loads_json(prev["result"]), 200

    try:
        resolved = d1.validate(env)
    except DeError as e:
        return _failed(env, e, int((time.perf_counter() - started) * 1000)), _http_status(e)

    try:
        outcome = d2.dispatch(resolved)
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
        },
        "evidence_ref": ref["evidence_id"],
    }
    contracts.result(result)  # 出参自检：不合契约宁可报错
    store.save_execution({"execution_id": ref["execution_id"], "task_id": task_id,
                          "capability_type": env["capability_type"],
                          "capability_version": result["meta"]["capability_version"],
                          "status": outcome["status"], "duration_ms": duration,
                          "created_at": _now()})
    store.save_task(task_id, env, outcome["status"], ref["execution_id"], _now(), None, result)
    d3.audit({"event": "d.executed", "task_id": task_id,
              "execution_id": ref["execution_id"], "status": outcome["status"],
              "capability_type": env["capability_type"], "at": _now()})
    return result, 200


def _failed(env: dict[str, Any], err: DeError, duration: int,
            resolved: dict[str, Any] | None = None) -> dict[str, Any]:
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
    if task_id:
        store.save_task(task_id, env, "FAILED", ref["execution_id"], _now(), err.code, result)
    d3.audit({"event": "d.failed", "task_id": task_id, "code": err.code, "at": _now()})
    return result


def _http_status(err: DeError) -> int:
    return {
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
