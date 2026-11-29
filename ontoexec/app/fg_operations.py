"""Read-only FGX-11 operations status projection."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any


def build_operations_status(
    *,
    platform_database_status: str,
    scenario_database_status: str,
    context_receipt_status: str,
    completion_cache_status: str,
    completion_recovery_pending: int | None,
    sync_journal_status: str,
    outbox_delivery_status: str,
    cancel_request_status: str,
    cancel_intent_status: str,
    async_tasks_enabled: bool,
    async_task_status: str,
    async_abort_enabled: bool,
    abort_signal_status: str,
    integrated: bool,
) -> dict[str, Any]:
    storage_up = platform_database_status == "AVAILABLE"
    scenario_up = scenario_database_status == "AVAILABLE"
    context_receipts_up = context_receipt_status == "AVAILABLE"
    completion_cache_up = completion_cache_status == "AVAILABLE"
    sync_journal_up = sync_journal_status == "AVAILABLE"
    outbox_healthy = outbox_delivery_status not in (
        "UNAVAILABLE",
        "EXHAUSTED",
    )
    cancel_enabled = (
        storage_up
        and cancel_request_status == "AVAILABLE"
        and cancel_intent_status == "AVAILABLE"
    )
    completion_recovery_clear = completion_recovery_pending == 0
    async_tasks_up = (
        not async_tasks_enabled or async_task_status == "AVAILABLE"
    )
    async_abort_up = (
        not async_abort_enabled or abort_signal_status == "AVAILABLE"
    )
    d_status = "UP" if storage_up else "DOWN"
    if d_status == "UP" and not (
        context_receipts_up and completion_cache_up and sync_journal_up
    ):
        d_status = "DEGRADED"
    if d_status == "UP" and integrated and not scenario_up:
        d_status = "DEGRADED"

    modules = [
        {
            "module": "A",
            "status": "UNKNOWN",
            "summary": "Python A is not independently probed by the D/E operations facade.",
        },
        {
            "module": "B",
            "status": "UNKNOWN",
            "summary": "Python B is not independently probed by the D/E operations facade.",
        },
        {
            "module": "C",
            "status": "UNKNOWN",
            "summary": "Python C is not independently probed by the D/E operations facade.",
        },
        {
            "module": "D",
            "status": d_status,
            "summary": (
                "D execution stores are unavailable."
                if not storage_up
                else (
                    "D context receipt storage is unavailable."
                    if not context_receipts_up
                    else (
                        "D execution cache storage is unavailable."
                        if not completion_cache_up
                        else (
                            "D synchronous execution journal is unavailable."
                            if not sync_journal_up
                            else (
                                "D execution storage is available; downstream business storage is unavailable."
                                if integrated and not scenario_up
                                else (
                                    "D platform and business stores are available; external C2/G1 health is not asserted."
                                    if integrated
                                    else "D rules-only execution storage is available."
                                )
                            )
                        )
                    )
                )
            ),
        },
        {
            "module": "E",
            "status": (
                "DOWN"
                if not storage_up
                else "DEGRADED"
                if not (
                    outbox_healthy
                    and cancel_enabled
                    and completion_recovery_clear
                    and async_tasks_up
                    and async_abort_up
                )
                else "UP"
            ),
            "summary": (
                "E service definition and execution stores are available."
                if storage_up
                else "E service definition and execution stores are unavailable."
            )
            if (
                storage_up
                and outbox_healthy
                and cancel_enabled
                and completion_recovery_clear
                and async_tasks_up
                and async_abort_up
            )
            else (
                "E completion event recovery is pending or unknown."
                if storage_up and not completion_recovery_clear
                else "E asynchronous task store is unavailable."
                if storage_up and not async_tasks_up
                else "E cooperative abort store is unavailable."
                if storage_up and not async_abort_up
                else "E event outbox delivery is unavailable or exhausted."
                if storage_up and not outbox_healthy
                else "E cancellation request or intent storage is unavailable."
                if storage_up
                else "E service definition and execution stores are unavailable."
            ),
        },
    ]

    cancel_reason = (
        "Routes record cancellation intent; remote termination is not guaranteed."
        if cancel_enabled
        else "Cancellation request or intent storage is unavailable."
    )
    capabilities = [
        {
            "name": "REFERENCE_VALIDATION",
            "enabled": storage_up,
            "reason": (
                "Reference validation uses the available service store."
                if storage_up
                else "Reference validation requires the service store."
            ),
        },
        {
            "name": "ATOMIC_IDEMPOTENCY_LOOKUP",
            "enabled": False,
            "reason": "Durable atomic lookup across instances is not verified.",
        },
        {
            "name": "EXECUTION_CANCEL",
            "enabled": cancel_enabled,
            "reason": cancel_reason,
        },
        {
            "name": "SERVICE_EXECUTION_CANCEL",
            "enabled": cancel_enabled,
            "reason": cancel_reason,
        },
        {
            "name": "RESOURCE_PROJECTION",
            "enabled": True,
            "reason": (
                "Bounded local F/G resource projection is available for "
                "inventory-policy; this does not imply full C1 parsing, "
                "download, or production integration."
            ),
        },
    ]
    return {
        "sampled_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "modules": modules,
        "integration_capabilities": capabilities,
    }
