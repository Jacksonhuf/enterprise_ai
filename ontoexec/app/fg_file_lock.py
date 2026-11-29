"""Non-blocking exclusive lock for the local D/E runtime journals."""
from __future__ import annotations

import errno
import os


class FileLockBusy(BlockingIOError):
    """Another file descriptor already owns the runtime lock."""


def lock_exclusive(handle) -> None:
    """Acquire an exclusive lock without blocking.

    Closing every duplicated descriptor releases the lock. Linux retains the
    existing flock semantics; Windows uses the CRT's one-byte file lock.
    """
    if os.name == "nt":
        import msvcrt

        handle.seek(0, os.SEEK_END)
        if handle.tell() == 0:
            handle.write(b"\0")
            handle.flush()
        handle.seek(0)
        try:
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as exc:
            if (
                exc.errno in (errno.EACCES, errno.EAGAIN, errno.EDEADLK)
                or getattr(exc, "winerror", None) in (33, 36)
            ):
                raise FileLockBusy(errno.EAGAIN, "runtime lock is already held") from exc
            raise
        return

    try:
        import fcntl
    except ImportError as exc:
        raise RuntimeError("exclusive file locking is unavailable") from exc
    try:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError as exc:
        raise FileLockBusy(errno.EAGAIN, "runtime lock is already held") from exc
