"""R13 seed: D/E → F/G audit/usage delivery with durable outbox retries."""
from __future__ import annotations

import json
import logging
import math
import os
import tempfile
import threading
import time
import uuid
from datetime import datetime, timezone
from typing import Any

import httpx

from . import config
from .errors import DeError

MAX_OUTBOX_ATTEMPTS = 8
OUTBOX_NAME = "fg_event_outbox.jsonl"
_store_lock = threading.RLock()
_flush_lock = threading.Lock()


def _now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def _outbox_path():
    return config.DATA_DIR / OUTBOX_NAME


def _load_outbox() -> list[dict[str, Any]]:
    path = _outbox_path()
    try:
        content = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return []
    rows = [json.loads(line) for line in content.splitlines() if line.strip()]
    ids = set()
    for row in rows:
        if (not isinstance(row, dict) or row.get("kind") not in ("audit-events", "usage-events")
                or not isinstance(row.get("event"), dict)
                or not isinstance(row["event"].get("event_id"), str) or not row["event"]["event_id"]
                or not isinstance(row.get("headers"), dict)
                or type(row.get("attempts", 0)) is not int or row.get("attempts", 0) < 0
                or type(row.get("next_at", 0)) not in (int, float)
                or not math.isfinite(row.get("next_at", 0)) or row.get("next_at", 0) < 0):
            raise ValueError("Invalid event outbox record")
        if "outbox_id" in row:
            if not isinstance(row["outbox_id"], str) or not row["outbox_id"] or row["outbox_id"] in ids:
                raise ValueError("Invalid event outbox identity")
            ids.add(row["outbox_id"])
    return rows


def _save_outbox(rows: list[dict[str, Any]]) -> None:
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=config.DATA_DIR,
                                         prefix="fg_event_outbox-", suffix=".tmp", delete=False) as handle:
            temporary = handle.name
            for row in rows:
                handle.write(json.dumps(row, ensure_ascii=False) + "\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, _outbox_path())
    finally:
        if temporary and os.path.exists(temporary):
            os.unlink(temporary)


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
    # FGX-10/12 require ServiceAuth, not the original user's delegation. Use
    # current configuration, so persisted/replayed headers cannot pin an old key.
    token = os.getenv("COGNARA_SERVICE_TOKEN", "")
    if not token or kind not in ("audit-events", "usage-events"):
        raise ValueError("Event service authentication is unavailable")
    hdrs = {"Authorization": "Bearer " + token, "Content-Type": "application/json",
            "Idempotency-Key": str(event["event_id"])}
    response = httpx.post(
        base.rstrip("/") + "/internal/v1/" + kind,
        json=event,
        headers=hdrs,
        timeout=5,
    )
    response.raise_for_status()
    receipt = response.json()
    if (response.status_code != 200 or not isinstance(receipt, dict)
            or set(receipt) != {"event_id", "receipt_status"}
            or receipt.get("event_id") != event["event_id"]
            or receipt.get("receipt_status") not in ("ACCEPTED", "DUPLICATE")):
        raise ValueError("Invalid event receipt")


def enqueue_outbox(kind: str, headers: dict[str, str], event: dict[str, Any]) -> None:
    _enqueue_outbox_batch(headers, [(kind, event)])


def _strip_outbox_headers(rows: list[dict[str, Any]]) -> bool:
    changed = False
    for row in rows:
        if row["headers"]:
            row["headers"] = {}
            changed = True
    return changed


def _enqueue_outbox_batch(headers: dict[str, str], batch: list[tuple[str, dict[str, Any]]]) -> None:
    """Persist related completion events together before any callback is sent."""
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    records = [{
        "outbox_id": uuid.uuid4().hex,
        "kind": kind,
        "headers": {},  # Keep the legacy record shape, never persist request credentials.
        "event": event,
        "attempts": 0,
        "next_at": time.time(),
    } for kind, event in batch]
    with _store_lock:
        rows = _load_outbox()
        _strip_outbox_headers(rows)
        rows.extend(records)
        _save_outbox(rows)


def outbox_pending_count() -> int:
    return outbox_delivery_snapshot()["outbox_pending"]


def outbox_delivery_snapshot() -> dict[str, Any]:
    """Aggregate only; never expose event payloads or saved authentication headers."""
    with _store_lock:
        return _delivery_snapshot(_load_outbox(), time.time())


def _delivery_state(row: dict[str, Any], now: float) -> str:
    if row.get("attempts", 0) >= MAX_OUTBOX_ATTEMPTS:
        return "EXHAUSTED"
    return "READY" if row.get("next_at", 0) <= now else "WAITING"


def _delivery_snapshot(rows: list[dict[str, Any]], now: float) -> dict[str, Any]:
    states = [_delivery_state(row, now) for row in rows]
    exhausted, ready = states.count("EXHAUSTED"), states.count("READY")
    pending = len(rows) - exhausted
    return {
        "outbox_total": len(rows), "outbox_pending": pending,
        "outbox_retry_ready": ready, "outbox_retry_waiting": pending - ready,
        "outbox_exhausted": exhausted,
        "outbox_delivery_status": "EXHAUSTED" if exhausted else "PENDING" if pending else "CLEAR",
    }


def inspect_event_outbox(*, state: str = "EXHAUSTED", limit: int = 50, offset: int = 0) -> dict[str, Any]:
    """Local operator diagnostics only; no event bodies, headers, I/O mutation or delivery."""
    if (state not in ("ALL", "READY", "WAITING", "EXHAUSTED")
            or type(limit) is not int or not 1 <= limit <= 200
            or type(offset) is not int or offset < 0):
        raise ValueError("Invalid outbox inspection filters")
    with _store_lock:
        rows, now = _load_outbox(), time.time()
        matched = [row for row in rows if state == "ALL" or _delivery_state(row, now) == state]
        items = [{
            "outbox_id": row.get("outbox_id"), "event_id": row["event"]["event_id"],
            "kind": row["kind"], "attempts": row.get("attempts", 0),
            "state": _delivery_state(row, now), "next_at_unix_seconds": row.get("next_at", 0),
        } for row in matched[offset:offset + limit]]
        return {
            "summary": _delivery_snapshot(rows, now), "sampled_at_unix_seconds": now,
            "state_filter": state, "matched_count": len(matched), "items": items,
            "offset": offset, "limit": limit,
            "next_offset": offset + limit if offset + limit < len(matched) else None,
        }


def event_delivery_batch_size() -> int:
    try:
        size = int(os.getenv("DE_FG_EVENT_OUTBOX_BATCH_SIZE", "20"))
    except ValueError as exc:
        raise ValueError("DE_FG_EVENT_OUTBOX_BATCH_SIZE must be an integer from 1 to 200") from exc
    if not 1 <= size <= 200:
        raise ValueError("DE_FG_EVENT_OUTBOX_BATCH_SIZE must be an integer from 1 to 200")
    return size


def flush_event_outbox(headers: dict[str, str] | None = None, *, stop_event: threading.Event | None = None) -> int:
    """One local flusher; network I/O never holds the queue storage lock."""
    batch_size = event_delivery_batch_size()
    if not _flush_lock.acquire(blocking=False):
        return 0
    try:
        return _flush_event_outbox(headers, stop_event=stop_event, batch_size=batch_size)
    finally:
        _flush_lock.release()


def _flush_event_outbox(
    headers: dict[str, str] | None, *, stop_event: threading.Event | None = None, batch_size: int,
) -> int:
    base = os.getenv("DE_FG_URL", "").rstrip("/")
    token = os.getenv("COGNARA_SERVICE_TOKEN", "")
    if not base or not token:
        return 0
    with _store_lock:
        rows = _load_outbox()
        legacy = any("outbox_id" not in row for row in rows)
        scrubbed = _strip_outbox_headers(rows)
        for row in rows:
            row.setdefault("outbox_id", uuid.uuid4().hex)
        if legacy or scrubbed:
            _save_outbox(rows)  # Persist identities/header removal before any callback.
    outcomes: dict[str, dict[str, Any] | None] = {}
    delivered = 0
    attempted = 0
    now = time.time()
    for record in rows:
        if stop_event is not None and stop_event.is_set():
            break
        if record.get("attempts", 0) >= MAX_OUTBOX_ATTEMPTS:
            continue
        if record.get("next_at", 0) > now:
            continue
        if attempted >= batch_size:
            break
        attempted += 1  # Failures consume the budget just like successful callbacks.
        try:
            _post_event(base, {}, record["kind"], record["event"])
            delivered += 1
            outcomes[record["outbox_id"]] = None
        except (httpx.HTTPError, ValueError, OSError):
            record["attempts"] = int(record.get("attempts", 0)) + 1
            record["next_at"] = now + min(60, 2 ** record["attempts"])
            outcomes[record["outbox_id"]] = record
    if outcomes:
        with _store_lock:
            # Merge into the current queue, preserving entries enqueued during I/O.
            current = _load_outbox()
            remaining = [outcomes.get(row.get("outbox_id"), row) for row in current]
            _save_outbox([row for row in remaining if row is not None])
    return delivered


def deliver_service_completion_events(
    headers: dict[str, str],
    principal: dict[str, Any],
    service_id: str,
    execution_id: str,
) -> None:
    """Durably queue both completion events, then attempt their normal delivery."""
    sid = "svc_" + uuid.uuid4().hex[:12]
    audit, usage = service_completion_events(principal, service_id, sid, execution_id)
    base = os.getenv("DE_FG_URL", "").rstrip("/")
    if not base:
        raise DeError("CAPABILITY_UNAVAILABLE", "F/G callback URL is missing")
    _enqueue_outbox_batch(headers, [("audit-events", audit), ("usage-events", usage)])
    try:
        flush_event_outbox(headers)
    except (OSError, ValueError):
        # The pair is already durable. Delivery/acknowledgement failure must not
        # prevent the caller from saving its completed business result.
        logging.getLogger(__name__).warning("Completion event delivery remains pending after durable enqueue")
