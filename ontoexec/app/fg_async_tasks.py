"""R14 validation: async service-execution task queue with poll/cancel."""
from __future__ import annotations

import hashlib
import json
import os
import re
import threading
import time
from datetime import datetime, timezone
from typing import Any

from . import config
from .config import boolean_env
from .errors import DeError
from .fg_json_store import read_json, write_json
from .fg_idempotency import request_digest, service_execution_id_for
from .fg_service_invoke import execute_service_execution
from .fg_support import (
    SERVICE_EXECUTION_REQUEST,
    service_correlation_request_id,
    validate_request_body,
)

_STORE = "fg_async_tasks.json"
_lock = threading.RLock()
_workers_condition = threading.Condition()
_workers: set[threading.Thread] = set()
TASK_ID_PATTERN = re.compile(r"^atask_[0-9a-f]{24}$")


def async_tasks_enabled() -> bool:
    return boolean_env("DE_FG_ASYNC_TASKS")


def async_task_store_status() -> str:
    """Read-only availability probe for the enabled local task document."""
    if not async_tasks_enabled():
        return "DISABLED"
    try:
        _load()
    except (OSError, ValueError):
        return "UNAVAILABLE"
    return "AVAILABLE"


def recommended_poll_interval_ms() -> int:
    raw = os.getenv("DE_FG_ASYNC_POLL_MS", "").strip()
    if not raw:
        return 200
    try:
        interval = int(raw)
    except ValueError as exc:
        raise ValueError("DE_FG_ASYNC_POLL_MS must be an integer >= 50") from exc
    if interval < 50:
        raise ValueError("DE_FG_ASYNC_POLL_MS must be an integer >= 50")
    return interval


def wait_for_async_tasks(timeout: float | None = None) -> bool:
    """Wait for accepted async workers; false means their leases still protect the data."""
    deadline = None if timeout is None else time.monotonic() + max(0.0, timeout)
    with _workers_condition:
        while _workers:
            if deadline is None:
                _workers_condition.wait()
                continue
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return False
            _workers_condition.wait(remaining)
    return True


def _start_service_worker(task_id, auth, idem, body, lease, service_lease=None):
    thread = threading.Thread(
        target=_run_service_task_leased,
        args=(task_id, auth, idem, body, lease, service_lease),
        daemon=True,
        name=f"fg-async-{task_id}",
    )
    with _workers_condition:
        _workers.add(thread)
    try:
        thread.start()
    except Exception:
        with _workers_condition:
            _workers.discard(thread)
            _workers_condition.notify_all()
        raise


def _path():
    return config.DATA_DIR / _STORE


def _load() -> dict[str, Any]:
    with _lock:
        path = _path()
        if not path.is_file():
            return {}
        data = read_json(path)
        if not isinstance(data, dict) or any(
            not isinstance(row, dict) for row in data.values()
        ):
            raise ValueError("Invalid async task store shape")
        return data


def _save(data: dict[str, Any]) -> None:
    with _lock:
        write_json(_path(), data)


def _owner(auth) -> dict[str, str]:
    owner = {key: str(auth.principal.get(key) or "") for key in
             ("tenant_id", "actor_user_id", "application_id")}
    if not all(owner.values()):
        raise DeError("AUTHORIZATION_DENIED", "异步任务需要完整的用户与应用委托")
    return owner


def task_id_for_idempotency(idem: str, owner: dict[str, str]) -> str:
    binding = json.dumps([owner, idem], sort_keys=True, separators=(",", ":"))
    digest = hashlib.sha256(binding.encode("utf-8")).hexdigest()
    return "atask_" + digest[:24]


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def get_task(task_id: str) -> dict[str, Any] | None:
    return _load().get(task_id)


def authorized_task(auth, task_id: str) -> dict[str, Any]:
    if not isinstance(task_id, str) or not TASK_ID_PATTERN.fullmatch(task_id):
        raise DeError("ASSET_UNAVAILABLE", "异步任务不存在或不可访问")
    record = get_task(task_id)
    # Legacy records without a trusted owner cannot be adopted by the first reader.
    if not record or record.get("owner") != _owner(auth):
        raise DeError("ASSET_UNAVAILABLE", "异步任务不存在或不可访问")
    ref = record.get("service_ref") or {}
    if not ref.get("service_id") or not ref.get("version"):
        raise DeError("ASSET_UNAVAILABLE", "异步任务不存在或不可访问")
    auth.check("SERVICE", ref["service_id"], "service.invoke")
    return record


def enrich_lookup_from_task(body: dict[str, Any], task_id: str) -> dict[str, Any]:
    task = get_task(task_id)
    if not task or body.get("state") not in (None, "UNKNOWN"):
        return body
    body = dict(body)
    body["async_task_id"] = task_id
    # The task's opaque service execution ID is already visible through poll;
    # include it so cancel-intent lookup can bind to the same execution.
    if task.get("service_execution_id"):
        body["service_execution_id"] = task["service_execution_id"]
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
    if not isinstance(body, dict):
        raise DeError("INVALID_REQUEST", "异步任务请求必须为对象")
    service_correlation_request_id(idem)
    operation = body.get("operation")
    if operation is None:
        operation = "SERVICE_EXECUTION"
    if not isinstance(operation, str):
        raise DeError("INVALID_REQUEST", "异步任务 operation 必须为字符串")
    operation = operation.strip()
    if operation != "SERVICE_EXECUTION":
        raise DeError("INVALID_REQUEST", "当前仅支持 SERVICE_EXECUTION 异步任务")
    service_request = dict(body)
    service_request.pop("operation", None)
    validate_request_body(
        SERVICE_EXECUTION_REQUEST,
        service_request,
        "ServiceExecutionRequest",
    )
    owner = _owner(auth)
    ref = body.get("service_ref")
    if not isinstance(ref, dict) or not all(
        isinstance(ref.get(key), str) and ref[key].strip() for key in ("service_id", "version")
    ):
        raise DeError("INVALID_REQUEST", "需要显式服务ID和版本")
    auth.check("SERVICE", ref["service_id"], "service.invoke")
    digest = request_digest(body)
    task_id = task_id_for_idempotency(idem, owner)
    svc_id = service_execution_id_for(auth.principal, idem)
    with _lock:
        data = _load()
        legacy_id = "atask_" + hashlib.sha256(idem.encode("utf-8")).hexdigest()[:24]
        if legacy_id in data:
            raise DeError("IDEMPOTENCY_CONFLICT", "旧任务缺少可信归属，请先核对原执行状态")
        existing = data.get(task_id)
        if existing:
            if existing.get("owner") != owner or existing.get("request_digest") != digest:
                raise DeError("IDEMPOTENCY_CONFLICT", "同键载荷不同")
            return public_task_view(existing)
        record = {
            "task_id": task_id,
            "operation": operation,
            "state": "PENDING",
            "idempotency_key": idem,
            "owner": owner,
            "request_digest": digest,
            "service_ref": {"service_id": ref["service_id"], "version": ref["version"]},
            "service_execution_id": svc_id,
            "result": None,
            "error": None,
            "recommended_poll_interval_ms": recommended_poll_interval_ms(),
            "created_at": _now(),
            "updated_at": _now(),
        }
        data[task_id] = record
        _save(data)
    from .fg_async_recovery import acquire_worker_lease
    from .fg_sync_runtime import acquire_service_lease

    lease = None
    service_lease = None
    try:
        lease = acquire_worker_lease()
        service_lease = acquire_service_lease()
        _start_service_worker(task_id, auth, idem, body, lease, service_lease)
    except Exception as exc:
        if lease is not None:
            os.close(lease)
        if service_lease is not None:
            os.close(service_lease)
        _patch_task(
            task_id,
            state="FAILED",
            result=None,
            error={
                "code": "INTERNAL_ERROR",
                "message": "异步任务未能启动；原执行状态需核实",
                "stage": "D1",
                "retryable": False,
                "detail": {
                    "recovery_required": True,
                    "admission_failed": True,
                    "safe_to_resubmit_same_key": False,
                },
            },
        )
        raise DeError(
            "INTERNAL_ERROR",
            "异步任务未能启动；原执行状态需核实",
            detail={
                "recovery_required": True,
                "admission_failed": True,
                "safe_to_resubmit_same_key": False,
            },
        ) from exc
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
    # Claim under the same lock as pending cancellation; a late worker cannot
    # resurrect a canceled or already claimed task.
    with _lock:
        data = _load()
        row = data.get(task_id)
        if not row or row.get("state") != "PENDING":
            return
        row.update(state="RUNNING", updated_at=_now())
        _save(data)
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
            error={"code": "INTERNAL_ERROR", "message": "异步任务执行异常"},
            result=None,
        )


def cancel_task(task_id: str) -> dict[str, Any]:
    with _lock:
        data = _load()
        record = data.get(task_id)
        if not record:
            raise DeError("ASSET_UNAVAILABLE", "异步任务不存在")
        state = record.get("state")
        if state in ("SUCCEEDED", "FAILED", "CANCELED"):
            return {"task_id": task_id, "status": "NO_OP_ALREADY_COMPLETED",
                    "state": state, "message": "任务已结束"}
        if state == "PENDING":
            record.update(state="CANCELED", updated_at=_now(),
                          error={"code": "EXECUTION_ERROR", "message": "提交后启动前已取消"})
            _save(data)
            return {"task_id": task_id, "status": "CANCELED", "state": "CANCELED"}
    from .fg_abort_signal import async_abort_enabled, request_abort
    from .fg_cancel_intent import record_intent

    svc = record.get("service_execution_id") or ""
    if state == "RUNNING" and svc:
        # CANCEL_RECEIVED is a promise that intent was saved. Cooperative abort
        # is a stronger, optional capability and does not gate the record.
        try:
            record_intent(svc)
        except (OSError, ValueError) as exc:
            raise DeError(
                "INTERNAL_ERROR",
                "取消意图保存失败；执行状态需核实",
                detail={
                    "cancel_intent_recorded": False,
                    "downstream_abort_signaled": False,
                },
            ) from exc
        if not async_abort_enabled():
            return {
                "task_id": task_id,
                "status": "CANCEL_RECEIVED",
                "state": state,
                "message": "已记录取消意图；未启用协作式中止时无法保证立即停下",
            }
        try:
            request_abort(svc)
        except (OSError, ValueError) as exc:
            raise DeError(
                "INTERNAL_ERROR",
                "取消意图已记录，但中止信号保存失败；执行状态需核实",
                detail={
                    "cancel_intent_recorded": True,
                    "downstream_abort_signaled": False,
                },
            ) from exc
        return {
            "task_id": task_id,
            "status": "CANCEL_ACCEPTED",
            "downstream_abort_signaled": True,
            "message": "已向进行中的异步任务发出协作式中止信号",
        }
    return {
        "task_id": task_id,
        "status": "CANCEL_RECEIVED",
        "state": state,
        "message": "已记录取消意图；未启用协作式中止时无法保证立即停下",
    }


def _run_service_task_leased(task_id, auth, idem, body, lease, service_lease=None):
    try:
        _run_service_task(task_id, auth, idem, body)
    finally:
        if lease is not None:
            os.close(lease)
        if service_lease is not None:
            os.close(service_lease)
        with _workers_condition:
            _workers.discard(threading.current_thread())
            _workers_condition.notify_all()
