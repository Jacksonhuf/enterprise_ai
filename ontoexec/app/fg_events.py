"""R13 seed: D/E → F/G audit/usage delivery with durable outbox retries."""
from __future__ import annotations

import json
import os
import time
import uuid
from datetime import datetime, timezone
from typing import Any

import httpx

from . import config
from .errors import DeError

MAX_OUTBOX_ATTEMPTS = 8
OUTBOX_NAME = "fg_event_outbox.jsonl"


def _now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def _outbox_path():
    return config.DATA_DIR / OUTBOX_NAME


def service_completion_events(
    principal: dict[str, Any],
    service_id: str,
    service_execution_id: str,
    execution_id: str,
) -> tuple[dict[str, Any], dict[str, Any]]:
    subject = {
        "tenant_id": str(principal.get("tenant_id") or ""),
        "actor_user_id": principal.get("actor_user_id") or "",
        "client_id": principal.get("application_id") or "",
    }
    audit = {
        "event_id": "audit-" + service_execution_id,
        "event_type": "service.execution.completed",
        "occurred_at": _now_iso(),
        "producer": "E",
        "subject": subject,
        "resource": {"type": "SERVICE", "id": service_id},
        "action": "service.invoke",
        "outcome": "success",
        "correlation": {
            "turn_id": principal.get("turn_id") or "",
            "execution_id": execution_id,
            "service_execution_id": service_execution_id,
        },
        "evidence_ref": {"execution_id": execution_id},
    }
    usage = {
        "event_id": "usage-" + service_execution_id,
        "occurred_at": audit["occurred_at"],
        "producer": "E",
        "tenant_id": subject["tenant_id"],
        "application_id": subject["client_id"],
        "capability": service_id,
        "count": 1,
        "unit": "CALL",
        "execution_id": execution_id,
    }
    return audit, usage


def _post_event(base: str, headers: dict[str, str], kind: str, event: dict[str, Any]) -> None:
    hdrs = dict(headers)
    hdrs["Content-Type"] = "application/json"
    hdrs["Idempotency-Key"] = str(event["event_id"])
    response = httpx.post(
        base.rstrip("/") + "/internal/v1/" + kind,
        json=event,
        headers=hdrs,
        timeout=5,
    )
    response.raise_for_status()


def enqueue_outbox(kind: str, headers: dict[str, str], event: dict[str, Any]) -> None:
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    record = {
        "kind": kind,
        "headers": {
            "Authorization": headers.get("Authorization", ""),
            "X-Delegation-Token": headers.get("X-Delegation-Token", ""),
        },
        "event": event,
        "attempts": 0,
        "next_at": time.time(),
    }
    with _outbox_path().open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


def outbox_pending_count() -> int:
    path = _outbox_path()
    if not path.is_file():
        return 0
    count = 0
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        record = json.loads(line)
        if record.get("attempts", 0) >= MAX_OUTBOX_ATTEMPTS:
            continue
        count += 1
    return count


def flush_event_outbox(headers: dict[str, str] | None = None) -> int:
    """Retry pending events. Returns count delivered."""
    path = _outbox_path()
    if not path.is_file():
        return 0
    base = os.getenv("DE_FG_URL", "").rstrip("/")
    token = os.getenv("COGNARA_SERVICE_TOKEN", "")
    if not base or not token:
        return 0
    remaining: list[dict[str, Any]] = []
    delivered = 0
    now = time.time()
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        record = json.loads(line)
        if record.get("attempts", 0) >= MAX_OUTBOX_ATTEMPTS:
            remaining.append(record)
            continue
        if record.get("next_at", 0) > now:
            remaining.append(record)
            continue
        hdrs = dict(record.get("headers") or {})
        if headers:
            hdrs.setdefault("Authorization", headers.get("Authorization", ""))
            hdrs.setdefault("X-Delegation-Token", headers.get("X-Delegation-Token", ""))
        if not hdrs.get("Authorization"):
            hdrs["Authorization"] = "Bearer " + token
        try:
            _post_event(base, hdrs, record["kind"], record["event"])
            delivered += 1
        except (httpx.HTTPError, ValueError, OSError):
            record["attempts"] = int(record.get("attempts", 0)) + 1
            record["next_at"] = now + min(60, 2 ** record["attempts"])
            remaining.append(record)
    path.write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in remaining) + ("\n" if remaining else ""),
        encoding="utf-8",
    )
    return delivered


def deliver_service_completion_events(
    headers: dict[str, str],
    principal: dict[str, Any],
    service_id: str,
    execution_id: str,
) -> None:
    """Best-effort FGX-10/12 callbacks; failures go to outbox (R13 seed)."""
    sid = "svc_" + uuid.uuid4().hex[:12]
    audit, usage = service_completion_events(principal, service_id, sid, execution_id)
    base = os.getenv("DE_FG_URL", "").rstrip("/")
    if not base:
        raise DeError("CAPABILITY_UNAVAILABLE", "F/G callback URL is missing")
    for kind, event in (("audit-events", audit), ("usage-events", usage)):
        try:
            _post_event(base, headers, kind, event)
        except (httpx.HTTPError, ValueError, OSError):
            enqueue_outbox(kind, headers, event)