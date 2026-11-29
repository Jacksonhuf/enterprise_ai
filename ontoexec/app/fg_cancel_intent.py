"""Record cancel intent for execution recovery (R14 validation)."""
from __future__ import annotations

import threading
from typing import Any

from . import config
from .fg_json_store import read_json, write_json

_STORE = "fg_cancel_intents.json"
_lock = threading.RLock()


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
            raise ValueError("Invalid cancel intent store shape")
        return data


def _save(data: dict[str, Any]) -> None:
    with _lock:
        write_json(_path(), data)


def intent_store_status() -> str:
    try:
        _load()
    except (OSError, ValueError):
        return "UNAVAILABLE"
    return "AVAILABLE"


def record_intent(target_id: str) -> None:
    if not target_id:
        return
    with _lock:
        data = _load()
        data[target_id] = {"recorded": True}
        _save(data)


def has_intent(target_id: str) -> bool:
    if not target_id:
        return False
    with _lock:
        return bool(_load().get(target_id))


def enrich_lookup(operation: str, body: dict[str, Any], hints: dict[str, Any] | None = None) -> dict[str, Any]:
    if hints:
        for key in ("execution_id", "service_execution_id"):
            if hints.get(key) and not body.get(key):
                body = dict(body)
                body[key] = hints[key]
        task_id = hints.get("async_task_id") or ""
        if task_id and operation == "SERVICE_EXECUTION":
            from .fg_async_tasks import enrich_lookup_from_task

            body = enrich_lookup_from_task(body, task_id)
    if body.get("state") == "UNKNOWN":
        for key in ("execution_id", "service_execution_id"):
            target = body.get(key) or ""
            if target and has_intent(target):
                body = dict(body)
                body["state"] = "CANCEL_INTENT_RECORDED"
                body["cancel_intent_recorded"] = True
                body["message"] = "曾记录取消意图；执行状态未知时不建议盲重放"
                return body
    if body.get("state") not in ("COMPLETED", "UNKNOWN"):
        for key in ("execution_id", "service_execution_id"):
            target = body.get(key) or ""
            if target and has_intent(target):
                body = dict(body)
                body["cancel_intent_recorded"] = True
                body["message"] = "已记录取消意图；不能据此声称远端已经中止"
                break
        return body
    for key in ("execution_id", "service_execution_id"):
        target = body.get(key) or ""
        if target and has_intent(target):
            body = dict(body)
            body["cancel_intent_recorded"] = True
            body["message"] = "曾记录取消意图；不能据此声称远端已中止"
            break
    if body.get("state") == "UNKNOWN" and operation == "SERVICE_EXECUTION":
        pass
    return body
