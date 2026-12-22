"""Bounded, process-local execution jobs for one broker grant."""

import hashlib
import json
import secrets
from collections import deque
from dataclasses import dataclass
from threading import Lock, Thread

from .mcp_server import MAX_LINE, BusinessToolError, json_text


MAX_ACTIVE_JOBS = 8  # Includes the running job.
MAX_GRANT_JOBS = 32  # Includes terminal jobs; never evict dedup entries mid-grant.


@dataclass
class _Job:
    handle: str
    fingerprint: bytes
    status: str = "QUEUED"
    terminal: str = ""  # Immutable public JSON; never retain an exception or arguments.

    def snapshot(self):
        return {"execution_handle": self.handle, "status": self.status,
                **(json.loads(self.terminal) if self.terminal else {})}


class ExecutionJobs:
    def __init__(self, invoke, require_live_grant):
        self._invoke = invoke
        self._require_live_grant = require_live_grant
        self._lock = Lock()
        self._pending = deque()
        self._by_key = {}
        self._by_handle = {}
        self._running = False
        self._active = 0

    def submit(self, key, arguments):
        # Sort nested object keys but preserve array order and JSON value types.
        try:
            body = json.dumps(arguments, sort_keys=True, ensure_ascii=True,
                              allow_nan=False, separators=(",", ":"))
        except (TypeError, ValueError, RecursionError):
            raise BusinessToolError("INVALID_ARGUMENTS") from None
        if len(body) > MAX_LINE:
            raise BusinessToolError("INVALID_ARGUMENTS")
        fingerprint = hashlib.sha256(body.encode("ascii")).digest()
        with self._lock:
            self._require_live_grant()
            existing = self._by_key.get(key)
            if existing is not None:
                if existing.fingerprint != fingerprint:
                    raise BusinessToolError("REQUEST_KEY_CONFLICT")
                return {"execution_handle": existing.handle, "status": existing.status}
            if (len(self._by_handle) >= MAX_GRANT_JOBS
                    or self._active >= MAX_ACTIVE_JOBS):
                raise BusinessToolError("JOB_LIMIT")
            handle = secrets.token_urlsafe(32)
            while handle in self._by_handle:
                handle = secrets.token_urlsafe(32)
            job = _Job(handle, fingerprint)
            self._by_key[key] = self._by_handle[handle] = job
            self._pending.append((job, body))
            self._active += 1
            if not self._running:
                self._running = True
                try:
                    Thread(target=self._work, name="business-mcp-jobs", daemon=True).start()
                except RuntimeError:
                    self._running = False
                    self._pending.pop()
                    self._active -= 1
                    del self._by_key[key], self._by_handle[handle]
                    raise BusinessToolError("BROKER_UNAVAILABLE") from None
            return {"execution_handle": handle, "status": job.status}

    def status(self, handle):
        with self._lock:
            self._require_live_grant(checking_job=True)
            job = self._by_handle.get(handle)
            if job is None:
                raise BusinessToolError("JOB_UNKNOWN")
            return job.snapshot()

    def _work(self):
        while True:
            with self._lock:
                if not self._pending:
                    self._running = False
                    return
                job, body = self._pending.popleft()
                job.status = "RUNNING"
            status, terminal = self._execute(body)
            with self._lock:
                job.status, job.terminal = status, terminal
                self._active -= 1
            del body

    def _execute(self, body):
        try:
            result = self._invoke(json.loads(body))
            terminal = json_text({"execution": result})
            if len(terminal) > MAX_LINE:
                raise ValueError("Job result exceeds retention limit")
            return "SUCCEEDED", terminal
        except BusinessToolError as caught:
            # As in the synchronous path, surface only the local public catalog.
            error = BusinessToolError(caught.code, unknown_outcome=caught.unknown_outcome)
        except Exception:
            error = BusinessToolError("BAD_UPSTREAM_RESPONSE", unknown_outcome=True)
        return ("UNKNOWN" if error.unknown_outcome else "FAILED"), json_text(error.payload())
