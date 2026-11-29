"""Single-process JSON queue recovery; never replay interrupted business work."""
from contextlib import contextmanager
import os
import re
import threading

from . import config
from .fg_idempotency import owner_key, principal_binding, record_for, service_execution_id_for
from .fg_file_lock import lock_exclusive


_guard = threading.Lock()
_runtime = None


def acquire_worker_lease():
    """Keep the runtime lock until an already accepted daemon worker exits."""
    with _guard:
        if _runtime is None or _runtime[1] != config.DATA_DIR.resolve():
            return None
        return os.dup(_runtime[0])


def _completed_result(task):
    owner = task.get("owner")
    ref = task.get("service_ref")
    key = task.get("idempotency_key")
    if (not isinstance(owner, dict) or principal_binding(owner) != owner or not all(owner.values())
            or not isinstance(ref, dict) or not ref.get("service_id") or not ref.get("version")
            or not isinstance(key, str) or not key
            or task.get("operation") != "SERVICE_EXECUTION"
            or not isinstance(task.get("request_digest"), str)
            or not re.fullmatch(r"sha256:[0-9a-f]{64}", task["request_digest"])):
        return None
    try:
        completed = record_for(owner_key(owner), "SERVICE_EXECUTION", key)
    except (OSError, ValueError):
        # Legacy writes may have been interrupted. Preserve the damaged cache
        # for inspection; its contents cannot prove business completion.
        return None
    if (completed is None or completed.get("owner") != owner
            or completed.get("digest") != task.get("request_digest")
            or completed.get("service_execution_id") != task.get("service_execution_id")
            or task.get("service_execution_id") != service_execution_id_for(owner, key)
            or completed.get("resource") != {"type": "SERVICE", "id": ref["service_id"],
                                              "actions": ["service.invoke"]}
            or not isinstance(completed.get("result"), dict)):
        return None
    return completed["result"]


def reconcile_interrupted_tasks():
    # Caller must own the exclusive runtime lock before inspecting leftovers.
    from . import fg_async_tasks as tasks

    with tasks._lock:
        data = tasks._load()
        changed = False
        for task in data.values():
            if task.get("state") not in ("PENDING", "RUNNING"):
                continue
            previous = task["state"]
            result = _completed_result(task)
            task.update(state="SUCCEEDED" if result is not None else "FAILED", result=result,
                        updated_at=tasks._now(), error=None)
            if result is None:
                task["error"] = {
                    "code": "EXECUTION_ERROR", "message": "执行进程已中断，原执行结果需核实；禁止自动重放",
                    "stage": "D1", "retryable": False,
                    "detail": {"recovery_required": True, "interrupted_state": previous,
                               "safe_to_resubmit_same_key": False},
                }
            changed = True
        if changed:
            tasks._save(data)


@contextmanager
def async_runtime():
    global _runtime
    from .fg_async_tasks import async_tasks_enabled

    if not async_tasks_enabled():
        yield
        return
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    # A second live worker must not interpret the first worker's tasks as crashed.
    with (config.DATA_DIR / "fg_async_runtime.lock").open("a+b") as handle:
        try:
            lock_exclusive(handle)
        except BlockingIOError as exc:
            raise RuntimeError("Async JSON queue requires a single runtime with 独占 data directory") from exc
        with _guard:
            _runtime = (handle.fileno(), config.DATA_DIR.resolve())
        try:
            reconcile_interrupted_tasks()
            yield
        finally:
            with _guard:
                _runtime = None
            # close releases flock only after all worker duplicates also close.
            from .fg_async_tasks import wait_for_async_tasks

            # A timed-out worker keeps its duplicated lock until it actually exits.
            wait_for_async_tasks(timeout=6)
