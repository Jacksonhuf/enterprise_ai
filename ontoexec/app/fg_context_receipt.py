"""Durable local execution-context receipts for D/E validation."""
from __future__ import annotations

import threading
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from . import config
from .errors import DeError
from .fg_json_store import read_json, write_json

_STORE = "fg_context_receipts.json"
_TTL = timedelta(minutes=5)
_lock = threading.RLock()


def _path():
    return config.DATA_DIR / _STORE


def _load() -> dict[str, dict[str, Any]]:
    with _lock:
        path = _path()
        if not path.is_file():
            return {}
        try:
            data = read_json(path)
        except (OSError, UnicodeError, ValueError) as exc:
            raise DeError(
                "INTERNAL_ERROR",
                "context receipt store is unavailable",
            ) from exc
        if not isinstance(data, dict):
            raise DeError(
                "INTERNAL_ERROR",
                "context receipt store is unavailable",
            )
        for key, record in data.items():
            principal = record.get("principal") if isinstance(record, dict) else None
            versions = record.get("versions") if isinstance(record, dict) else None
            if (
                not isinstance(key, str)
                or not key
                or not isinstance(record, dict)
                or not isinstance(principal, dict)
                or any(
                    not isinstance(principal.get(field), str)
                    for field in (
                        "tenant_id",
                        "actor_user_id",
                        "application_id",
                    )
                )
                or not isinstance(versions, dict)
                or not versions
                or any(
                    not isinstance(asset_id, str)
                    or not asset_id
                    or not isinstance(version, str)
                    or not version
                    for asset_id, version in versions.items()
                )
                or record.get("level") not in (
                    "SUMMARY",
                    "STANDARD",
                    "EXECUTION_CONTEXT",
                )
            ):
                raise DeError(
                    "INTERNAL_ERROR",
                    "context receipt store is unavailable",
                )
        return data


def _save(data: dict[str, dict[str, Any]]) -> None:
    with _lock:
        try:
            write_json(_path(), data)
        except OSError as exc:
            raise DeError(
                "INTERNAL_ERROR",
                "context receipt store is unavailable",
            ) from exc


def _prune(data: dict[str, dict[str, Any]], now: datetime) -> bool:
    changed = False
    for key, record in list(data.items()):
        expires = record.get("expires")
        try:
            expiry = datetime.fromisoformat(str(expires))
        except (TypeError, ValueError) as exc:
            raise DeError(
                "INTERNAL_ERROR",
                "context receipt store is unavailable",
            ) from exc
        if expiry.tzinfo is None:
            raise DeError(
                "INTERNAL_ERROR",
                "context receipt store is unavailable",
            )
        if expiry <= now:
            data.pop(key, None)
            changed = True
    return changed


def issue_context_receipt(
    auth_principal: dict[str, Any],
    versions: dict[str, str],
    level: str,
) -> str:
    if level not in ("SUMMARY", "STANDARD", "EXECUTION_CONTEXT"):
        raise DeError("INVALID_REQUEST", "Invalid context level")
    if not isinstance(versions, dict) or not versions:
        raise DeError("INVALID_REQUEST", "Context versions are required")
    now = datetime.now(timezone.utc)
    receipt = "ctx_" + uuid.uuid4().hex
    with _lock:
        data = _load()
        _prune(data, now)
        data[receipt] = {
            "principal": {
                key: str(auth_principal.get(key) or "")
                for key in ("tenant_id", "actor_user_id", "application_id")
            },
            "versions": {
                str(key): str(value) for key, value in versions.items()
            },
            "level": level,
            "expires": (now + _TTL).isoformat(),
        }
        _save(data)
    return receipt


def get_context_receipt(receipt: str) -> dict[str, Any] | None:
    now = datetime.now(timezone.utc)
    with _lock:
        data = _load()
        changed = _prune(data, now)
        record = data.get(receipt)
        if changed:
            _save(data)
        return dict(record) if isinstance(record, dict) else None


def receipt_store_status() -> str:
    try:
        with _lock:
            data = _load()
            _prune(data, datetime.now(timezone.utc))
    except DeError:
        return "UNAVAILABLE"
    return "AVAILABLE"
