"""契约加载与校验。schema 是唯一事实源，代码不重复定义字段。"""
from __future__ import annotations

import json
from functools import lru_cache
from typing import Any

from jsonschema import Draft7Validator

from .config import CONTRACTS_DIR
from .errors import DeError


@lru_cache(maxsize=8)
def _load(name: str) -> Draft7Validator:
    path = CONTRACTS_DIR / name
    if not path.exists():
        raise RuntimeError(f"契约缺失：{path}")
    schema = json.loads(path.read_text(encoding="utf-8"))
    Draft7Validator.check_schema(schema)
    return Draft7Validator(schema)


def validate(name: str, instance: dict[str, Any], stage: str = "D1") -> None:
    errs = sorted(_load(name).iter_errors(instance), key=lambda e: list(e.path))
    if not errs:
        return
    first = errs[0]
    where = "/".join(str(p) for p in first.path) or "(root)"
    # payload 里出现 sql/cypher 等视作契约红线
    code = "INVALID_REQUEST"
    raise DeError(code, f"契约校验失败 @ {where}: {first.message[:160]}", stage=stage,
                  detail={"path": where, "errors": [e.message[:120] for e in errs[:3]]})


def envelope(instance: dict[str, Any]) -> None:
    validate("task_envelope.schema.json", instance)


def result(instance: dict[str, Any]) -> None:
    validate("task_result.schema.json", instance, stage="D3")


def service_definition(instance: dict[str, Any]) -> None:
    validate("service_definition.schema.json", instance, stage="E1")
