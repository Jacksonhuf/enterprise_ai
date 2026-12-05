"""正式进程内 C2 适配器（#391 / #240）。

宿主（同一个服务进程）通过 ``configure(providers)`` 注入 A/B/C 的 ``AbcProviders``；
D/E 在 ``DE_C2_MODE=inproc`` 时用本适配器执行受控语义查询，不再走 HTTP 或 Mock。

边界：
  * D/E 负责把受支持的 query_ir 转成 C2 ``QueryRequest``；
  * ACTIVE ``ConfigRef``、``call_id``、``scope_ref`` 都来自受信提供方与本机执行号；
  * 只支持一跳（一个类 + 一个字段），filters/多字段/多跳明确拒绝（与 INT-02 一致）。
"""
from __future__ import annotations

from contextvars import ContextVar
from typing import Any

from .errors import DeError

_PROVIDERS: Any | None = None
evidence_var: ContextVar[Any | None] = ContextVar("de_c2_evidence", default=None)


def configure(providers: Any) -> None:
    """由宿主在启动装配时调用一次。"""
    global _PROVIDERS
    if providers is None:
        raise ValueError("providers 不能为空")
    _PROVIDERS = providers


def configured() -> Any | None:
    return _PROVIDERS


def reset() -> None:
    global _PROVIDERS
    _PROVIDERS = None


class InProcC2Adapter:
    adapter_id = "c2:inproc"

    def execute(self, payload: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        providers = _PROVIDERS
        if providers is None:
            raise DeError(
                "CAPABILITY_UNAVAILABLE",
                "进程内 C2 未装配：宿主需在启动时调用 c2_inproc.configure(providers)",
                stage="D2",
            )

        evidence = ctx.get("evidence")
        if evidence is None:
            raise DeError(
                "AUTHORIZATION_DENIED",
                "进程内 C2 需要受信 evidence（由网关校验后注入）",
                stage="D2",
            )

        asset = ctx.get("asset") or {}
        asset_id = str(asset.get("id") or "")
        mapping_id = str(asset.get("mapping_version") or "")
        call_id = str(ctx.get("call_id") or "")

        try:
            from cognitive_platform.domains.c_resources.c2_model import (
                Query, QueryRequest, RuntimeKey,
            )
        except Exception as exc:  # noqa: BLE001
            raise DeError(
                "CAPABILITY_UNAVAILABLE",
                f"进程内 C2 需要 A/B/C 的 c2_model（{type(exc).__name__}）",
                stage="D2",
            ) from exc

        try:
            key = RuntimeKey(asset_id=asset_id, mapping_id=mapping_id)
        except Exception as exc:  # noqa: BLE001
            raise DeError(
                "INVALID_REQUEST",
                "无法构造 C2 RuntimeKey：需要 32 位资产 ID 与合法 mapping_id",
                stage="D2",
                detail={"asset_id": asset_id, "mapping_id": mapping_id},
            ) from exc

        status = providers.c2_status(evidence, key)
        if getattr(status, "status", None) != "ACTIVE":
            raise DeError(
                "CAPABILITY_UNAVAILABLE",
                f"C2 配置未激活：{getattr(status, 'status', None)}",
                stage="D2",
                detail={"asset_id": asset_id, "status": getattr(status, "status", None)},
            )

        if payload.get("filters"):
            raise DeError(
                "INVALID_REQUEST",
                "C2 一跳查询不支持 filters：请用 A5 映射或拆成单字段查询",
                stage="D2",
                detail={"filters": payload.get("filters")},
            )

        object_item = payload.get("object_item") or payload.get("entity_type")
        field_item = payload.get("field_item")
        if isinstance(payload.get("select"), list) and payload["select"]:
            field_item = field_item or payload["select"][0]
        if not object_item:
            raise DeError("INVALID_REQUEST", "C2 查询缺少 object_item", stage="D2")

        request = QueryRequest(
            config=status.ref,
            call_id=call_id,
            query=Query(object_item=str(object_item),
                        field_item=str(field_item) if field_item else None,
                        limit=int(ctx.get("limit") or 100)),
        )
        result = providers.c2_query.execute_semantic_query(evidence, request)

        rows: list[dict[str, Any]] = []
        for row in getattr(result, "rows", ()) or ():
            rows.append({k: (getattr(v, "value", v)) for k, v in dict(row).items()})
        columns = [{"name": name} for name in (rows[0].keys() if rows else [])]
        return {
            "rows": rows,
            "row_count": len(rows),
            "columns": columns,
            "raw_ref": f"c2:{getattr(result, 'call_id', call_id)}",
            "c2": {
                "call_id": getattr(result, "call_id", call_id),
                "config_ref": str(getattr(getattr(result, "config", None), "ref", None)),
                "scope_ref": getattr(result, "scope_ref", None),
                "has_more": bool(getattr(result, "has_more", False)),
            },
        }
