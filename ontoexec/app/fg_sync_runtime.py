"""Exclusive runtime for the local JSON synchronous execution journal."""
from contextlib import contextmanager
import fcntl
import os
import threading

from . import config

_guard = threading.Lock()
_runtimes = {}


def acquire_service_lease():
    # Draining requests retain the flock after the ASGI lifespan has closed.
    with _guard:
        descriptor = _runtimes.get(config.DATA_DIR.resolve())
        return os.dup(descriptor) if descriptor is not None else None


@contextmanager
def service_runtime():
    from .fg_in_flight import reconcile_interrupted_services

    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    directory = config.DATA_DIR.resolve()
    with (directory / "fg_service_runtime.lock").open("a") as handle:
        try:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise RuntimeError("Service JSON journal requires a single runtime with 独占 data directory") from exc
        with _guard:
            _runtimes[directory] = handle.fileno()
        try:
            reconcile_interrupted_services()
            yield
        finally:
            with _guard:
                _runtimes.pop(directory, None)
            # Close releases the flock only when the last accepted request lease closes.
