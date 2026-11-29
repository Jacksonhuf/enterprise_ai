"""Opt-in local event retry worker, within the exclusive D/E runtime."""
from contextlib import contextmanager
import logging
import os
import threading

from .fg_events import (
    flush_event_outbox,
    recover_pending_completion_events,
)
from .fg_sync_runtime import acquire_service_lease

_DRAIN_TIMEOUT_SECONDS = 6


def event_delivery_interval() -> int:
    try:
        interval = int(os.getenv("DE_FG_EVENT_OUTBOX_INTERVAL_SEC", "0"))
    except ValueError as exc:
        raise ValueError("DE_FG_EVENT_OUTBOX_INTERVAL_SEC must be an integer from 0 to 3600") from exc
    if not 0 <= interval <= 3600:
        raise ValueError("DE_FG_EVENT_OUTBOX_INTERVAL_SEC must be an integer from 0 to 3600")
    return interval


@contextmanager
def event_delivery_runtime(interval: int | None = None):
    interval = event_delivery_interval() if interval is None else interval
    if type(interval) is not int or not 0 <= interval <= 3600:
        raise ValueError("Invalid event retry interval")
    if interval == 0:
        yield None
        return
    lease = acquire_service_lease()
    if lease is None:
        raise RuntimeError("Event retry worker requires the exclusive D/E runtime")
    stop = threading.Event()

    def run():
        try:
            while not stop.wait(interval):
                try:
                    recover_pending_completion_events()
                    flush_event_outbox(stop_event=stop)
                except Exception:
                    # Preserve the queue and keep the worker alive; never log payloads,
                    # saved headers, paths or raw exception details.
                    logging.getLogger(__name__).warning("Event retry worker iteration failed; queue remains pending")
        finally:
            os.close(lease)

    thread = threading.Thread(target=run, name="fg-event-outbox", daemon=True)
    try:
        thread.start()
    except BaseException:
        os.close(lease)
        raise
    try:
        yield thread
    finally:
        stop.set()
        thread.join(timeout=_DRAIN_TIMEOUT_SECONDS)
        if thread.is_alive():
            logging.getLogger(__name__).warning("Event retry worker is draining with its runtime lease retained")
