"""Record cancel intent for execution recovery (R14 validation)."""
from __future__ import annotations

import json
from typing import Any

from . import config

_STORE = "fg_cancel_intents.json"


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


def record_intent(target_id: str) -> None:
    if not target_id:
        return
    data = _load()
    data[target_id] = {"recorded": True}
    _save(data)


def has_intent(target_id: str) -> bool:
    if not target_id:
        return False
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