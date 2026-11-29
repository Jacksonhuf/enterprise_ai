"""Small local JSON documents written with fsync and atomic replacement."""
from __future__ import annotations

import json
import math
import os
import tempfile
import time
from pathlib import Path
from typing import Any

MAX_JSON_DEPTH = 64
_REPLACE_ATTEMPTS = 5


def _reject_duplicate_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate key in JSON document")
        result[key] = value
    return result


def _reject_nonfinite_constant(value: str):
    raise ValueError(f"non-finite JSON constant is not allowed: {value}")


def validate_json_integrity(value: Any) -> None:
    stack = [(value, 1)]
    while stack:
        current, depth = stack.pop()
        if depth > MAX_JSON_DEPTH:
            raise ValueError("JSON document is too deeply nested")
        if current is None or isinstance(current, (str, bool)):
            continue
        if type(current) is int:
            continue
        if type(current) is float:
            if not math.isfinite(current):
                raise ValueError("JSON document contains a non-finite number")
            continue
        if isinstance(current, list):
            stack.extend((item, depth + 1) for item in current)
            continue
        if isinstance(current, dict):
            for key, item in current.items():
                if not isinstance(key, str):
                    raise ValueError("JSON object keys must be strings")
                stack.append((item, depth + 1))
            continue
        raise ValueError("JSON document contains an unsupported value")


def loads_json(text: str) -> Any:
    data = json.loads(
        text,
        object_pairs_hook=_reject_duplicate_keys,
        parse_constant=_reject_nonfinite_constant,
    )
    validate_json_integrity(data)
    return data


def dumps_json(value: Any, **kwargs) -> str:
    validate_json_integrity(value)
    return json.dumps(
        value,
        ensure_ascii=kwargs.pop("ensure_ascii", False),
        allow_nan=False,
        **kwargs,
    )


def read_json(path: Path) -> dict[str, Any]:
    data = loads_json(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("JSON document root must be an object")
    return data


def _replace_with_retry(source: str, target: Path) -> None:
    for attempt in range(_REPLACE_ATTEMPTS):
        try:
            os.replace(source, target)
            return
        except PermissionError:
            if attempt + 1 == _REPLACE_ATTEMPTS:
                raise
            time.sleep(0.01 * (2 ** attempt))


def write_json(path: Path, data: dict[str, Any]) -> None:
    validate_json_integrity(data)
    if not isinstance(data, dict):
        raise ValueError("JSON document root must be an object")
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=path.parent,
            prefix=f"{path.stem}-",
            suffix=".tmp",
            delete=False,
        ) as handle:
            temporary = handle.name
            handle.write(
                dumps_json(
                    data,
                    indent=2,
                )
            )
            handle.flush()
            os.fsync(handle.fileno())
        _replace_with_retry(temporary, path)
    finally:
        if temporary and os.path.exists(temporary):
            os.unlink(temporary)
