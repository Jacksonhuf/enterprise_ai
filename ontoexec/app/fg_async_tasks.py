"""R14 validation: async service-execution task queue with poll/cancel."""
from __future__ import annotations

import hashlib
import json
import os
import threading
from datetime import datetime, timezone
from typing import Any

from . import config
from .errors import DeError
from .fg_service_invoke import execute_service_execution

_STORE = "fg_async_tasks.json"
_lock = threading.Lock()


def async_tasks_enabled() -> bool:
    v = os.getenv("DE_FG_ASYNC_TASKS", "").strip().lower()
    return v in ("1", "true", "yes")


def recommended_poll_interval_ms() -> int:
    try:
        return max(50, int(os.getenv("DE_FG_ASYNC_POLL_MS", "200") or 200))
    except ValueError:
        return 200


def _path():
    return config.DATA_DIR / _STORE


def _load() -> dict[str, Any]:
    path = _path()
    if not path.is_file():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def _save(data: dict[str, Any]) -> None:
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    _path().write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def task_id_for_idempotency(idem: str) -> str:
    digest = hashlib.sha256(idem.encode("utf-8")).hexdigest()
    return "atask_" + digest[:24]


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def get_task(task_id: str) -> dict[str, Any] | None:
    return _load().get(task_id)


def enrich_lookup_from_task(body: dict[str, Any], task_id: str) -> dict[str, Any]:
    task = get_task(task_id)
    if not task or body.get("state") not in (None, "UNKNOWN"):
        return body
    body = dict(body)
    body["async_task_id"] = task_id
    body["async_task_state"] = task.get("state")
    state = task.get("state")
    if state == "SUCCEEDED" and task.get("result") is not None:
        body["state"] = "COMPLETED"
        body["service_result"] = task["result"]
        body["safe_to_resubmit_same_key"] = False
    elif state in ("PENDING", "RUNNING"):
        body["state"] = "IN_PROGRESS"
        body["message"] = "异步任务尚未完成，请轮询 async-tasks 或稍后 lookup"
        body["safe_to_resubmit_same_key"] = False
    elif state == "CANCELED":
        body["state"] = "CANCELED"
        body["message"] = "异步任务已取消"
    elif state == "FAILED":
        body["state"] = "FAILED"
        body["error"] = task.get("error")
        body["message"] = "异步任务执行失败"
    return body


def submit_service_task(auth, idem: str, body: dict[str, Any]) -> dict[str, Any]:
    if not async_tasks_enabled():
        raise DeError("CAPABILITY_UNAVAILABLE", "异步任务队列未启用（DE_FG_ASYNC_TASKS）")
    operation = (body.get("operation") or "SERVICE_EXECUTION").strip()
    if operation != "SERVICE_EXECUTION":
        raise DeError("INVALID_REQUEST", "当前仅支持 SERVICE_EXECUTION 异步任务")
    task_id = task_id_for_idempotency(idem)
    svc_id = "svc_" + idem[:24]
    with _lock:
        data = _load()
        existing = data.get(task_id)
        if existing:
            return public_task_view(existing)
        record = {
            "task_id": task_id,
            "operation": operation,
            "state": "PENDING",
            "idempotency_key": idem,
            "service_execution_id": svc_id,
            "result": None,
            "error": None,
            "recommended_poll_interval_ms": recommended_poll_interval_ms(),
            "created_at": _now(),
            "updated_at": _now(),
        }
        data[task_id] = record
        _save(data)
    threading.Thread(
        target=_run_service_task,
        args=(task_id, auth, idem, body),
        daemon=True,
        name=f"fg-async-{task_id}",
    ).start()
    return public_task_view(record)


def public_task_view(record: dict[str, Any]) -> dict[str, Any]:
    out = {
        "task_id": record["task_id"],
        "operation": record.get("operation"),
        "state": record.get("state"),
        "recommended_poll_interval_ms": record.get("recommended_poll_interval_ms", 200),
        "service_execution_id": record.get("service_execution_id", ""),
        "created_at": record.get("created_at"),
        "updated_at": record.get("updated_at"),
    }
    if record.get("state") == "SUCCEEDED" and record.get("result") is not None:
        out["result"] = record["result"]
    if record.get("state") == "FAILED" and record.get("error"):
        out["error"] = record["error"]
    return out


def _patch_task(task_id: str, **fields: Any) -> None:
    with _lock:
        data = _load()
        row = data.get(task_id)
        if not row:
            return
        row.update(fields)
        row["updated_at"] = _now()
        data[task_id] = row
        _save(data)


def _run_service_task(task_id: str, auth, idem: str, body: dict[str, Any]) -> None:
    _patch_task(task_id, state="RUNNING")
    try:
        payload = execute_service_execution(auth, idem, body)
        _patch_task(task_id, state="SUCCEEDED", result=payload, error=None)
    except DeError as exc:
        _patch_task(
            task_id,
            state="FAILED" if exc.code != "EXECUTION_ERROR" or exc.detail.get("abort_reason") != "cancel_signal" else "CANCELED",
            error=exc.to_dict(),
            result=None,
        )
    except Exception as exc:  # noqa: BLE001 — persist unexpected failures on the task record
        _patch_task(
            task_id,
            state="FAILED",
            error={"code": "INTERNAL_ERROR", "message": str(exc)},
            result=None,
        )


def cancel_task(task_id: str) -> dict[str, Any]:
    record = get_task(task_id)
    if not record:
        raise DeError("ASSET_UNAVAILABLE", "异步任务不存在")
    state = record.get("state")
    if state in ("SUCCEEDED", "FAILED", "CANCELED"):
        return {
            "task_id": task_id,
            "status": "NO_OP_ALREADY_COMPLETED",
            "state": state,
            "message": "任务已结束",
        }
    from .fg_abort_signal import async_abort_enabled, request_abort

    svc = record.get("service_execution_id") or ""
    if async_abort_enabled() and state == "RUNNING" and svc:
        request_abort(svc)
        from .fg_cancel_intent import record_intent

        record_intent(svc)
        return {
            "task_id": task_id,
            "status": "CANCEL_ACCEPTED",
            "downstream_abort_signaled": True,
            "message": "已向进行中的异步任务发出协作式中止信号",
        }
    if state == "PENDING":
        _patch_task(task_id, state="CANCELED", error={"code": "EXECUTION_ERROR", "message": "提交后启动前已取消"})
        return {"task_id": task_id, "status": "CANCELED", "state": "CANCELED"}
    return {
        "task_id": task_id,
        "status": "CANCEL_RECEIVED",
        "state": state,
        "message": "已记录取消意图；未启用协作式中止时无法保证立即停下",
    }