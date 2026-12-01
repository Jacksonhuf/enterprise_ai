"""R13 seed: D/E → F/G audit/usage delivery with durable outbox retries."""
from __future__ import annotations

import json
import logging
import math
import os
import re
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
MAX_EVENT_RECEIPT_BYTES = 1024 * 1024
MAX_EVENT_JSON_DEPTH = 64
OUTBOX_NAME = "fg_event_outbox.jsonl"
_store_lock = threading.RLock()
_flush_lock = threading.Lock()
_COMPLETION_OUTCOMES = {
    "SUCCESS": "success",
    "EMPTY": "success",
    "PARTIAL": "partial",
    "FAILED": "failed",
}
_AUDIT_OUTCOMES = ("success", "accepted", "denied", "failed", "partial", "canceled")
_TENANT_ID_PATTERN = re.compile(r"^[1-9][0-9]{0,19}$")
_MAX_UINT64 = 18446744073709551615


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def completion_outcome(status: Any) -> str:
    if not isinstance(status, str):
        raise ValueError("Unsupported completion result status")
    outcome = _COMPLETION_OUTCOMES.get(status)
    if outcome is None:
        raise ValueError("Unsupported completion result status")
    return outcome


def _bounded_event_id(value: Any, field: str, maximum: int = 128) -> str:
    if (
        not isinstance(value, str)
        or not value
        or value != value.strip()
        or len(value) > maximum
    ):
        raise ValueError(f"{field} must be a nonempty bounded ID")
    return value


def _event_subject(principal: dict[str, Any]) -> dict[str, Any]:
    tenant_id = str(principal.get("tenant_id") or "")
    if (
        not _TENANT_ID_PATTERN.fullmatch(tenant_id)
        or int(tenant_id) > _MAX_UINT64
    ):
        raise ValueError("Event tenant_id must be a canonical uint64")
    actor_user_id = _bounded_event_id(
        principal.get("actor_user_id"),
        "Event actor_user_id",
        maximum=64,
    )
    application_id = _bounded_event_id(
        principal.get("application_id"),
        "Event application_id",
    )
    return {
        "tenant_id": tenant_id,
        "actor_user_id": actor_user_id,
        "client_id": application_id,
    }


def _outbox_path():
    return config.DATA_DIR / OUTBOX_NAME


def _validate_finite_event_json(value: Any) -> None:
    stack = [(value, 1)]
    while stack:
        current, depth = stack.pop()
        if depth > MAX_EVENT_JSON_DEPTH:
            raise ValueError("Event JSON is too deeply nested")
        if current is None or isinstance(current, (str, bool)):
            continue
        if type(current) is int:
            continue
        if type(current) is float:
            if not math.isfinite(current):
                raise ValueError("Event JSON contains a non-finite number")
            continue
        if isinstance(current, list):
            stack.extend((item, depth + 1) for item in current)
            continue
        if isinstance(current, dict):
            for key, item in current.items():
                if not isinstance(key, str):
                    raise ValueError("Event JSON keys must be strings")
                stack.append((item, depth + 1))
            continue
        raise ValueError("Event JSON contains an unsupported value")


def _validate_outbox_event(row: dict[str, Any]) -> None:
    event = row.get("event")
    event_id = event.get("event_id") if isinstance(event, dict) else None
    if (
        row.get("kind") not in ("audit-events", "usage-events")
        or not isinstance(event, dict)
        or not isinstance(event_id, str)
        or not 1 <= len(event_id) <= 128
        or not isinstance(row.get("headers"), dict)
    ):
        raise ValueError("Invalid event outbox record")
    _validate_finite_event_json(event)
    _validate_finite_event_json(row["headers"])


def _reject_duplicate_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate key in event outbox JSON")
        result[key] = value
    return result


def _reject_nonfinite_constant(value: str):
    raise ValueError(f"non-finite JSON constant is not allowed: {value}")


def _load_outbox() -> list[dict[str, Any]]:
    with _store_lock:
        path = _outbox_path()
        try:
            content = path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return []
        rows = [
            json.loads(
                line,
                object_pairs_hook=_reject_duplicate_keys,
                parse_constant=_reject_nonfinite_constant,
            )
            for line in content.splitlines()
            if line.strip()
        ]
        ids = set()
        for row in rows:
            if (not isinstance(row, dict)
                    or type(row.get("attempts", 0)) is not int or row.get("attempts", 0) < 0
                    or type(row.get("next_at", 0)) not in (int, float)
                    or not math.isfinite(row.get("next_at", 0)) or row.get("next_at", 0) < 0):
                raise ValueError("Invalid event outbox record")
            _validate_outbox_event(row)
            if "outbox_id" in row:
                if (
                    not isinstance(row["outbox_id"], str)
                    or not 1 <= len(row["outbox_id"]) <= 128
                    or row["outbox_id"] in ids
                ):
                    raise ValueError("Invalid event outbox identity")
                ids.add(row["outbox_id"])
        return rows


def _save_outbox(rows: list[dict[str, Any]]) -> None:
    with _store_lock:
        config.DATA_DIR.mkdir(parents=True, exist_ok=True)
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=config.DATA_DIR,
                                             prefix="fg_event_outbox-", suffix=".tmp", delete=False) as handle:
                temporary = handle.name
                for row in rows:
                    handle.write(
                        json.dumps(
                            row,
                            ensure_ascii=False,
                            allow_nan=False,
                        )
                        + "\n"
                    )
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
    execution_id: str | None,
    status: str = "SUCCESS",
) -> tuple[dict[str, Any], dict[str, Any]]:
    subject = _event_subject(principal)
    service_id = _bounded_event_id(service_id, "Event service_id", maximum=64)
    service_execution_id = _bounded_event_id(
        service_execution_id,
        "Event service_execution_id",
    )
    correlation: dict[str, str] = {
        "service_execution_id": service_execution_id,
    }
    turn_id = principal.get("turn_id")
    if isinstance(turn_id, str) and turn_id:
        correlation["turn_id"] = _bounded_event_id(turn_id, "Event turn_id")
    if execution_id is not None:
        execution_id = _bounded_event_id(
            execution_id,
            "Event execution_id",
        )
        correlation["execution_id"] = execution_id
    audit = {
        "event_id": "audit-" + service_execution_id,
        "event_type": "service.execution.completed",
        "occurred_at": _now_iso(),
        "producer": "E",
        "subject": subject,
        "resource": {"type": "SERVICE", "id": service_id},
        "action": "service.invoke",
        "outcome": completion_outcome(status),
        "correlation": correlation,
    }
    if execution_id is not None:
        audit["evidence_ref"] = {"execution_id": execution_id}
    usage = {
        "event_id": "usage-" + service_execution_id,
        "occurred_at": audit["occurred_at"],
        "producer": "E",
        "tenant_id": subject["tenant_id"],
        "application_id": subject["client_id"],
        "capability": service_id,
        "count": 1,
        "unit": "CALL",
    }
    if execution_id is not None:
        usage["execution_id"] = execution_id
    return audit, usage


def direct_completion_events(
    principal: dict[str, Any],
    asset_id: str,
    execution_id: str,
    status: str = "SUCCESS",
) -> tuple[dict[str, Any], dict[str, Any]]:
    subject = _event_subject(principal)
    asset_id = _bounded_event_id(asset_id, "Event asset_id", maximum=64)
    execution_id = _bounded_event_id(execution_id, "Event execution_id")
    occurred_at = _now_iso()
    correlation = {"execution_id": execution_id}
    turn_id = principal.get("turn_id")
    if isinstance(turn_id, str) and turn_id:
        correlation["turn_id"] = _bounded_event_id(turn_id, "Event turn_id")
    audit = {
        "event_id": "audit-" + execution_id,
        "event_type": "execution.completed",
        "occurred_at": occurred_at,
        "producer": "D",
        "subject": subject,
        "resource": {"type": "EXECUTION", "id": execution_id},
        "action": "execution.invoke",
        "outcome": completion_outcome(status),
        "correlation": correlation,
        "evidence_ref": {"execution_id": execution_id},
    }
    usage = {
        "event_id": "usage-" + execution_id,
        "occurred_at": occurred_at,
        "producer": "D",
        "tenant_id": subject["tenant_id"],
        "application_id": subject["client_id"],
        "capability": asset_id,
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
            "Idempotency-Key": str(event["event_id"]),
            "X-Request-ID": "event_" + uuid.uuid4().hex}
    response = httpx.post(
        base.rstrip("/") + "/internal/v1/" + kind,
        json=event,
        headers=hdrs,
        timeout=5,
    )
    response.raise_for_status()
    content = getattr(response, "content", None)
    if content is not None and len(content) > MAX_EVENT_RECEIPT_BYTES:
        raise ValueError("Event receipt too large")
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
    for record in records:
        _validate_outbox_event(record)
    with _store_lock:
        rows = _load_outbox()
        _strip_outbox_headers(rows)
        existing = {
            (row.get("kind"), (row.get("event") or {}).get("event_id")):
            (row.get("event") or {})
            for row in rows
        }
        for record in records:
            identity = (record["kind"], record["event"]["event_id"])
            if identity in existing:
                if existing[identity] != record["event"]:
                    raise ValueError("Conflicting event identity")
                continue
            rows.append(record)
            existing[identity] = record["event"]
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


def _pending_event_age_seconds(event: dict[str, Any], now: float) -> int | None:
    occurred_at = event.get("occurred_at")
    if not isinstance(occurred_at, str):
        return None
    try:
        occurred = datetime.fromisoformat(occurred_at)
        if occurred.utcoffset() is None:
            return None
        elapsed = now - occurred.timestamp()
    except (ValueError, OverflowError, OSError):
        return None
    return int(elapsed) if elapsed >= 0 else None


def _delivery_snapshot(rows: list[dict[str, Any]], now: float) -> dict[str, Any]:
    states = [_delivery_state(row, now) for row in rows]
    exhausted, ready = states.count("EXHAUSTED"), states.count("READY")
    pending = len(rows) - exhausted
    pending_outcomes = {outcome: 0 for outcome in _AUDIT_OUTCOMES}
    exhausted_outcomes = {outcome: 0 for outcome in _AUDIT_OUTCOMES}
    oldest_pending_age = 0
    unknown_pending_age = 0
    for row, state in zip(rows, states):
        if state != "EXHAUSTED":
            age = _pending_event_age_seconds(row["event"], now)
            if age is None:
                unknown_pending_age += 1
            else:
                oldest_pending_age = max(oldest_pending_age, age)
        if row["kind"] != "audit-events":
            continue
        outcome = row["event"].get("outcome")
        if outcome not in _AUDIT_OUTCOMES:
            continue
        if state == "EXHAUSTED":
            exhausted_outcomes[outcome] += 1
        else:
            pending_outcomes[outcome] += 1
    return {
        "outbox_total": len(rows), "outbox_pending": pending,
        "outbox_retry_ready": ready, "outbox_retry_waiting": pending - ready,
        "outbox_exhausted": exhausted,
        "outbox_oldest_pending_age_seconds": None if unknown_pending_age else oldest_pending_age,
        "outbox_pending_age_unknown": unknown_pending_age,
        "outbox_pending_audit_outcomes": pending_outcomes,
        "outbox_exhausted_audit_outcomes": exhausted_outcomes,
        "outbox_delivery_status": "EXHAUSTED" if exhausted else "PENDING" if pending else "CLEAR",
    }


def _inspection_event_fields(
    kind: str, event: dict[str, Any],
) -> dict[str, Any]:
    if kind != "audit-events":
        return {}
    fields = {}
    event_type = event.get("event_type")
    if isinstance(event_type, str) and 1 <= len(event_type) <= 64:
        fields["event_type"] = event_type
    producer = event.get("producer")
    if producer in ("A", "B", "C", "D", "E", "F", "G"):
        fields["producer"] = producer
    outcome = event.get("outcome")
    if outcome in _AUDIT_OUTCOMES:
        fields["outcome"] = outcome
    return fields


def inspect_event_outbox(
    *,
    state: str = "EXHAUSTED",
    outcome: str = "",
    limit: int = 50,
    offset: int = 0,
) -> dict[str, Any]:
    """Local operator diagnostics only; no event bodies, headers, I/O mutation or delivery."""
    if (state not in ("ALL", "READY", "WAITING", "EXHAUSTED")
            or outcome not in ("", *_AUDIT_OUTCOMES)
            or type(limit) is not int or not 1 <= limit <= 200
            or type(offset) is not int or offset < 0):
        raise ValueError("Invalid outbox inspection filters")
    with _store_lock:
        rows, now = _load_outbox(), time.time()
        matched = [
            row for row in rows
            if (state == "ALL" or _delivery_state(row, now) == state)
            and (
                not outcome
                or (
                    row["kind"] == "audit-events"
                    and row["event"].get("outcome") == outcome
                )
            )
        ]
        items = [{
            "outbox_id": row.get("outbox_id"), "event_id": row["event"]["event_id"],
            "kind": row["kind"], "attempts": row.get("attempts", 0),
            "state": _delivery_state(row, now), "next_at_unix_seconds": row.get("next_at", 0),
            **_inspection_event_fields(row["kind"], row["event"]),
        } for row in matched[offset:offset + limit]]
        return {
            "summary": _delivery_snapshot(rows, now), "sampled_at_unix_seconds": now,
            "state_filter": state, "outcome_filter": outcome or None,
            "matched_count": len(matched), "items": items,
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
    execution_id: str | None,
    service_execution_id: str | None = None,
) -> None:
    """Durably queue both completion events, then attempt their normal delivery."""
    sid = service_execution_id or "svc_" + uuid.uuid4().hex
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


def deliver_staged_completion_events(
    batch: list[tuple[str, dict[str, Any]]],
) -> None:
    """Durably enqueue an already staged completion batch."""
    if not batch:
        return
    _enqueue_outbox_batch({}, batch)
    try:
        flush_event_outbox({})
    except (OSError, ValueError):
        logging.getLogger(__name__).warning(
            "Completion event delivery remains queued after staging"
        )


def recover_pending_completion_events() -> int:
    """Enqueue completion batches persisted with their business result."""
    from .fg_idempotency import (
        clear_pending_completion_events,
        pending_completion_events,
    )

    recovered = 0
    for record_key, row in pending_completion_events():
        raw_batch = row.get("pending_completion_events")
        if not isinstance(raw_batch, list):
            continue
        batch = []
        valid = True
        for item in raw_batch:
            if (
                not isinstance(item, dict)
                or item.get("kind") not in ("audit-events", "usage-events")
                or not isinstance(item.get("event"), dict)
            ):
                valid = False
                break
            batch.append((item["kind"], item["event"]))
        if not valid or not batch:
            continue
        try:
            _enqueue_outbox_batch({}, batch)
        except (OSError, ValueError):
            logging.getLogger(__name__).warning(
                "Staged completion event recovery remains pending"
            )
            continue
        clear_pending_completion_events(
            record_key,
            str(row.get("digest") or ""),
        )
        recovered += 1
    return recovered
