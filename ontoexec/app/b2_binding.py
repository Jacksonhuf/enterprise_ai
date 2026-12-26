"""Read-only B2 binding checks. Only trusted providers supply support evidence."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import re

from .errors import DeError


def registered_handler(capability: str, object_id: str) -> str | None:
    from . import capabilities_ext
    from .adapters import MetricAdapter, RuleAdapter

    if not isinstance(object_id, str):
        return None
    if capability == "BASIC_METRIC":
        handler = capabilities_ext.B2_METRIC_HANDLERS.get(object_id)
        return handler if handler in MetricAdapter.METRICS else None
    if capability == "BASIC_RULE":
        handler = capabilities_ext.B2_RULE_HANDLERS.get(object_id)
        return handler if handler in RuleAdapter.RULES else None
    return None


def check_handler(env: dict, object_id: str, configured: str | None = None) -> str:
    capability = env["capability_type"]
    handler = registered_handler(capability, object_id)
    if not handler:
        raise DeError("CAPABILITY_UNAVAILABLE", "B2 资产尚未绑定受控处理器", stage="D1")
    key = "metric_ref" if capability == "BASIC_METRIC" else "rule_ref"
    payload = env.get("payload") or {}
    if ((configured is not None and configured != handler) or payload.get(key, handler) != handler
            or ("rule_ref" if key == "metric_ref" else "metric_ref") in payload):
        raise DeError("CAPABILITY_UNAVAILABLE", "请求与正式处理器绑定不一致", stage="D1")
    return handler


@dataclass(frozen=True)
class Candidate:
    capability: str
    object_id: str
    version: str
    digest: str
    inputs: str
    output: str
    dependencies: tuple[str, ...]


@dataclass(frozen=True)
class Support:
    candidate: Candidate
    handler: str
    implementation_version: str
    expires_at: datetime

    def matches(self, candidate: Candidate, now: datetime) -> bool:
        """Match an exact candidate without dispatching or granting runtime access."""
        return bool(
            self.candidate == candidate and self.expires_at.tzinfo and now.tzinfo and self.expires_at > now
            and self.handler and self.implementation_version
            and candidate.version and isinstance(candidate.digest, str) and re.fullmatch(r"[0-9a-f]{64}", candidate.digest)
            and candidate.inputs and candidate.output and all(candidate.dependencies)
            and registered_handler(candidate.capability, candidate.object_id) == self.handler
        )
