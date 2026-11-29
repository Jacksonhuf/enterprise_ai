"""Create or restore a verified local D/E critical-state snapshot."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sqlite3
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.fg_json_store import read_json

SCHEMA_VERSION = 1
MANIFEST_NAME = "manifest.json"
CRITICAL_FILES = (
    "fg_idempotency.json",
    "fg_context_receipts.json",
    "fg_event_outbox.jsonl",
    "fg_cancel_requests.json",
    "fg_cancel_intents.json",
    "fg_abort_signals.json",
    "fg_in_flight.json",
    "fg_async_tasks.json",
)


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _safe_name(name: Any) -> str:
    if not isinstance(name, str) or name not in CRITICAL_FILES:
        raise ValueError("Snapshot contains an unsupported file name")
    return name


def _load_manifest(snapshot: Path) -> dict[str, Any]:
    path = snapshot / MANIFEST_NAME
    if path.is_symlink() or not path.is_file():
        raise ValueError("Snapshot manifest is missing")
    manifest = read_json(path)
    if (
        not isinstance(manifest, dict)
        or not {"schema_version", "created_at", "files", "missing_files"}.issubset(manifest)
        or set(manifest) - {
            "schema_version",
            "created_at",
            "files",
            "missing_files",
            "platform_database",
        }
        or manifest.get("schema_version") != SCHEMA_VERSION
        or not isinstance(manifest.get("created_at"), str)
        or not isinstance(manifest.get("files"), dict)
        or not isinstance(manifest.get("missing_files"), list)
    ):
        raise ValueError("Snapshot manifest shape is invalid")
    files = manifest["files"]
    missing = manifest["missing_files"]
    if (
        len(missing) != len(set(missing))
        or any(name not in CRITICAL_FILES for name in missing)
        or set(files).intersection(missing)
        or set(files).union(missing) != set(CRITICAL_FILES)
    ):
        raise ValueError("Snapshot manifest file inventory is invalid")
    for name, metadata in files.items():
        _safe_name(name)
        if (
            not isinstance(metadata, dict)
            or set(metadata) != {"sha256", "size"}
            or not isinstance(metadata.get("sha256"), str)
            or len(metadata["sha256"]) != 64
            or any(char not in "0123456789abcdef" for char in metadata["sha256"])
            or type(metadata.get("size")) is not int
            or metadata["size"] < 0
        ):
            raise ValueError("Snapshot manifest file metadata is invalid")
    platform = manifest.get("platform_database")
    if platform is not None and (
        not isinstance(platform, dict)
        or set(platform) != {"filename", "sha256", "size", "integrity"}
        or platform.get("filename") != "platform.db"
        or not isinstance(platform.get("sha256"), str)
        or len(platform["sha256"]) != 64
        or any(char not in "0123456789abcdef" for char in platform["sha256"])
        or type(platform.get("size")) is not int
        or platform["size"] < 0
        or platform.get("integrity") != "ok"
    ):
        raise ValueError("Snapshot platform database metadata is invalid")
    return manifest


def verify_snapshot(snapshot: Path) -> dict[str, Any]:
    if not snapshot.is_dir():
        raise ValueError("Snapshot directory is unavailable")
    manifest = _load_manifest(snapshot)
    for name, metadata in manifest["files"].items():
        source = snapshot / name
        if (
            source.is_symlink()
            or not source.is_file()
            or source.stat().st_size != metadata["size"]
            or _digest(source) != metadata["sha256"]
        ):
            raise ValueError("Snapshot file verification failed")
    platform = manifest.get("platform_database")
    if platform is not None:
        database = snapshot / platform["filename"]
        if (
            database.is_symlink()
            or not database.is_file()
            or database.stat().st_size != platform["size"]
            or _digest(database) != platform["sha256"]
            or _sqlite_integrity(database) != "ok"
        ):
            raise ValueError("Snapshot platform database verification failed")
    return manifest


def _sqlite_integrity(path: Path) -> str:
    connection = sqlite3.connect(path)
    try:
        return connection.execute("PRAGMA integrity_check").fetchone()[0]
    finally:
        connection.close()


def _backup_sqlite(source: Path, target: Path) -> None:
    uri = source.resolve().as_uri() + "?mode=ro"
    source_connection = sqlite3.connect(uri, uri=True)
    target_connection = sqlite3.connect(target)
    try:
        source_connection.backup(target_connection)
        target_connection.commit()
    finally:
        target_connection.close()
        source_connection.close()


def create_snapshot(
    data_dir: Path,
    output: Path,
    *,
    platform_db: Path | None = None,
) -> dict[str, Any]:
    if not data_dir.is_dir():
        raise ValueError("Data directory is unavailable")
    if output.exists():
        raise ValueError("Snapshot output already exists")
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = Path(tempfile.mkdtemp(prefix=".fg-local-snapshot-", dir=output.parent))
    try:
        files: dict[str, dict[str, Any]] = {}
        missing = []
        for name in CRITICAL_FILES:
            source = data_dir / name
            if source.is_symlink():
                raise ValueError("Snapshot source must not be a symbolic link")
            if not source.is_file():
                missing.append(name)
                continue
            target = temporary / name
            shutil.copy2(source, target)
            os.chmod(target, 0o600)
            files[name] = {
                "sha256": _digest(target),
                "size": target.stat().st_size,
            }
        manifest = {
            "schema_version": SCHEMA_VERSION,
            "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "files": files,
            "missing_files": missing,
        }
        if platform_db is not None:
            if platform_db.is_symlink() or not platform_db.is_file():
                raise ValueError("Platform database is unavailable")
            database = temporary / "platform.db"
            _backup_sqlite(platform_db, database)
            os.chmod(database, 0o600)
            integrity = _sqlite_integrity(database)
            if integrity != "ok":
                raise ValueError("Platform database integrity check failed")
            manifest["platform_database"] = {
                "filename": "platform.db",
                "sha256": _digest(database),
                "size": database.stat().st_size,
                "integrity": "ok",
            }
        manifest_path = temporary / MANIFEST_NAME
        with manifest_path.open("w", encoding="utf-8") as handle:
            handle.write(json.dumps(manifest, ensure_ascii=False, sort_keys=True) + "\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(manifest_path, 0o600)
        os.replace(temporary, output)
    finally:
        if temporary.exists():
            shutil.rmtree(temporary, ignore_errors=True)
    return manifest


def restore_snapshot(
    snapshot: Path,
    data_dir: Path,
    *,
    confirm: bool,
    target_platform_db: Path | None = None,
) -> dict[str, Any]:
    if not confirm:
        raise ValueError("Restore requires explicit confirmation")
    if not data_dir.is_dir():
        raise ValueError("Restore target directory is unavailable")
    manifest = verify_snapshot(snapshot)
    platform = manifest.get("platform_database")
    if platform is not None and target_platform_db is None:
        raise ValueError("Platform database restore target is required")
    restored = []
    for name in manifest["files"]:
        source = snapshot / name
        temporary = data_dir / (name + ".restore.tmp")
        try:
            data = source.read_bytes()
            with temporary.open("wb") as handle:
                handle.write(data)
                handle.flush()
                os.fsync(handle.fileno())
            os.chmod(temporary, 0o600)
            os.replace(temporary, data_dir / name)
            restored.append(name)
        finally:
            if temporary.exists():
                temporary.unlink()
    restored_platform = None
    if platform is not None:
        assert target_platform_db is not None
        target_platform_db.parent.mkdir(parents=True, exist_ok=True)
        temporary = target_platform_db.with_name(
            target_platform_db.name + ".restore.tmp"
        )
        try:
            shutil.copy2(snapshot / platform["filename"], temporary)
            if _sqlite_integrity(temporary) != "ok":
                raise ValueError("Platform database restore integrity check failed")
            os.replace(temporary, target_platform_db)
            restored_platform = str(target_platform_db.name)
        finally:
            if temporary.exists():
                temporary.unlink()
    return {
        "restored_files": restored,
        "missing_in_snapshot": manifest["missing_files"],
        "restored_platform_database": restored_platform,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    create = subparsers.add_parser("create")
    create.add_argument("--data-dir", type=Path, required=True)
    create.add_argument("--output", type=Path, required=True)
    create.add_argument("--platform-db", type=Path)
    restore = subparsers.add_parser("restore")
    restore.add_argument("--snapshot", type=Path, required=True)
    restore.add_argument("--data-dir", type=Path, required=True)
    restore.add_argument("--target-platform-db", type=Path)
    restore.add_argument("--confirm", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.command == "create":
            manifest = create_snapshot(
                args.data_dir,
                args.output,
                platform_db=args.platform_db,
            )
            result = {
                "snapshot_created": True,
                "file_count": len(manifest["files"]),
                "missing_count": len(manifest["missing_files"]),
            }
        else:
            result = restore_snapshot(
                args.snapshot,
                args.data_dir,
                confirm=args.confirm,
                target_platform_db=args.target_platform_db,
            )
    except (OSError, ValueError):
        print("Local snapshot operation failed; no unverified file was restored.", file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
