"""端口定义。跨团队依赖全部藏在这些 Protocol 后面。"""
from __future__ import annotations

from typing import Any, Protocol


class ExecutionPort(Protocol):
    adapter_id: str

    def execute(self, payload: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        """返回 {rows|value, columns, row_count, raw_ref}"""
        ...


class AuthPort(Protocol):
    def decide(self, principal: dict[str, Any], resource: dict[str, Any],
               action: str, context: dict[str, Any]) -> dict[str, Any]:
        """返回 G1Decision：{decision, reason, obligations?}"""
        ...


class AuditPort(Protocol):
    def emit(self, event: dict[str, Any]) -> None: ...


class MetricPort(Protocol):
    def compute(self, metric_ref: str, args: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]: ...


class RulePort(Protocol):
    def evaluate(self, rule_ref: str, inputs: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]: ...
