"""D/E 八类基础错误码，以及 F/G 内部接口的兼容扩展。

判定优先级：INVALID_REQUEST → AUTHORIZATION_DENIED → ASSET_UNAVAILABLE
→ VERSION_INCOMPATIBLE → CAPABILITY_UNAVAILABLE → RESOURCE_LIMIT_EXCEEDED
→ EXECUTION_ERROR → INTERNAL_ERROR
"""
from __future__ import annotations

from typing import Any

CODES = {
    "INVALID_REQUEST": ("请求不符合契约", False),
    "AUTHORIZATION_DENIED": ("G1 拒绝或无权限", False),
    "ASSET_UNAVAILABLE": ("资产不存在/已撤销/未生效", False),
    "VERSION_INCOMPATIBLE": ("资产/Mapping/配置版本不兼容", False),
    "CAPABILITY_UNAVAILABLE": ("能力类型不支持或未启用", False),
    "EXECUTION_ERROR": ("执行期失败", True),
    "RESOURCE_LIMIT_EXCEEDED": ("超过行数/超时/步数限制", True),
    "EXECUTION_TIMEOUT": ("远端执行超时，结果可能未知", True),
    "INTERNAL_ERROR": ("未预期异常", True),
}

# Keep the legacy D/E catalog and task-result enum unchanged. This extension is
# already part of the F/G contract and is emitted by the FG HTTP facade only.
FG_CODES = {
    "AUTHENTICATION_REQUIRED": ("身份凭据缺失、无效或已失效", False),
    "IDEMPOTENCY_CONFLICT": ("同一幂等键对应不同请求内容", False),
    "REFERENCE_NOT_READY": ("引用或执行概要尚未就绪", False),
    "CANCELLATION_NOT_SUPPORTED": ("当前目标不支持取消", False),
}


class DeError(Exception):
    def __init__(self, code: str, message: str, stage: str = "D1",
                 detail: dict[str, Any] | None = None, trace_id: str | None = None):
        assert code in CODES or code in FG_CODES, f"未注册的错误码: {code}"
        super().__init__(message)
        self.code = code
        self.message = message
        self.stage = stage
        self.detail = detail or {}
        self.trace_id = trace_id

    @property
    def retryable(self) -> bool:
        return (CODES.get(self.code) or FG_CODES[self.code])[1]

    def to_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "message": self.message,
            "stage": self.stage,
            "retryable": self.retryable,
            "detail": self.detail,
            **({"trace_id": self.trace_id} if self.trace_id else {}),
        }
