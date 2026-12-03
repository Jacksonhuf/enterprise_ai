"""Deduplicate successful validator subprocesses within one rehearsal run."""

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path


def _validator_command(args) -> list[str] | None:
    if isinstance(args, (str, bytes)) or not args:
        return None
    command: list[str] = []
    for item in args:
        if isinstance(item, os.PathLike):
            item = os.fspath(item)
        command.append(str(item))
    if not any(Path(item).name.startswith("validate-") for item in command[1:]):
        return None
    if not any(item.endswith(".py") for item in command[1:]):
        return None
    return command


def _cache_key(command: list[str], cwd: str) -> str:
    payload = json.dumps(
        {"command": command, "cwd": cwd},
        ensure_ascii=False,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


_cache_root = os.environ.get("COGNARA_REHEARSAL_CACHE_DIR")
if _cache_root:
    _original_run = subprocess.run

    def _cached_run(args, *pargs, **kwargs):
        command = _validator_command(args)
        if command is None or kwargs.get("shell"):
            return _original_run(args, *pargs, **kwargs)
        cwd = os.fspath(kwargs.get("cwd") or os.getcwd())
        marker = Path(_cache_root) / f"{_cache_key(command, cwd)}.ok"
        if marker.is_file():
            print(f"SKIP: unchanged rehearsal result ({Path(command[-1]).name})")
            return subprocess.CompletedProcess(command, 0)
        result = _original_run(args, *pargs, **kwargs)
        if result.returncode == 0:
            marker.parent.mkdir(parents=True, exist_ok=True)
            marker.touch()
        return result

    subprocess.run = _cached_run
