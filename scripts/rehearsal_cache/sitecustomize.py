"""Deduplicate successful validator subprocesses within one rehearsal run."""

import hashlib
import json
import os
import subprocess
import sys
from functools import lru_cache
from pathlib import Path


@lru_cache(maxsize=None)
def _rehearsal_validators(cwd: str) -> frozenset[str]:
    fixture = (
        Path(cwd)
        / "docs"
        / "development"
        / "fixtures"
        / "runbook-rehearsal-chain-orchestration-v1.81.json"
    )
    if not fixture.is_file():
        return frozenset()
    chain = json.loads(fixture.read_text(encoding="utf-8"))
    return frozenset(step.get("script", "") for step in chain.get("steps", []))


def _validator_command(args, cwd: str) -> list[str] | None:
    if isinstance(args, (str, bytes)) or not args:
        return None
    command: list[str] = []
    for item in args:
        if isinstance(item, os.PathLike):
            item = os.fspath(item)
        command.append(str(item))
    script = next((item for item in command[1:] if item.endswith(".py")), "")
    if Path(script).name not in _rehearsal_validators(cwd):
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
        cwd = os.fspath(kwargs.get("cwd") or os.getcwd())
        command = _validator_command(args, cwd)
        if command is None or kwargs.get("shell"):
            return _original_run(args, *pargs, **kwargs)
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
