#!/usr/bin/env python3
"""Validate the versioned R11 runtime compatibility inventory.

This gate freezes the reviewed implementation surface without changing the
proposed v0.3 business schemas. It verifies that every formal operation is
accounted for, D/E routes are present on the expected side, request/response
Schema names still match, and open profile differences remain explicit.
"""
from __future__ import annotations

import ast
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator


ROOT = Path(__file__).resolve().parents[1]
FORMAL = ROOT / "contracts/api/fg-ae-v0.3.json"
FREEZE = ROOT / "contracts/api/fg-ae-runtime-compat-v1.json"
DE_ROUTES = ROOT / "ontoexec/app/fg_api.py"
HTTP_METHODS = {"get", "post", "put", "patch", "delete"}


def normalize_path(path: str) -> str:
    return re.sub(r"\{[^}]+\}", "{}", path)


def canonical_sha256(value: dict[str, Any]) -> str:
    raw = json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def formal_operations(contract: dict[str, Any]) -> dict[str, dict[str, Any]]:
    operations: dict[str, dict[str, Any]] = {}
    for path, item in contract.get("paths", {}).items():
        for method, operation in item.items():
            if method not in HTTP_METHODS:
                continue
            operation_id = operation.get("operationId")
            if not isinstance(operation_id, str) or not operation_id:
                raise ValueError(f"{method.upper()} {path} has no operationId")
            if operation_id in operations:
                raise ValueError(f"duplicate formal operationId: {operation_id}")
            request_schema = None
            if "requestBody" in operation:
                request_schema = _ref_name(
                    operation["requestBody"]["content"]["application/json"]["schema"]
                )
            success = [
                status
                for status in operation.get("responses", {})
                if str(status).startswith("2")
            ]
            if len(success) != 1:
                raise ValueError(
                    f"{operation_id} must declare exactly one success status"
                )
            success_status = int(success[0])
            success_schema = _ref_name(
                operation["responses"][success[0]]["content"]["application/json"][
                    "schema"
                ]
            )
            parameters = {
                item.get("name"): item
                for item in operation.get("parameters", [])
                if isinstance(item, dict)
            }
            operations[operation_id] = {
                "method": method.upper(),
                "path": path,
                "request_schema": request_schema,
                "success_status": success_status,
                "success_schema": success_schema,
                "request_id_required": bool(
                    parameters.get("X-Request-ID", {}).get("required")
                ),
                "idempotency_key_required": bool(
                    parameters.get("Idempotency-Key", {}).get("required")
                ),
            }
    return operations


def _ref_name(schema: dict[str, Any]) -> str:
    ref = schema.get("$ref")
    if not isinstance(ref, str) or "/" not in ref:
        raise ValueError(f"schema is not a component reference: {schema}")
    return ref.rsplit("/", 1)[-1]


def de_routes(path: Path) -> set[tuple[str, str]]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    routes: set[tuple[str, str]] = set()
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for decorator in node.decorator_list:
            if not isinstance(decorator, ast.Call):
                continue
            function = decorator.func
            if not (
                isinstance(function, ast.Attribute)
                and isinstance(function.value, ast.Name)
                and function.value.id == "app"
                and function.attr in HTTP_METHODS
                and decorator.args
                and isinstance(decorator.args[0], ast.Constant)
                and isinstance(decorator.args[0].value, str)
            ):
                continue
            route_path = decorator.args[0].value
            if not route_path.startswith("/internal/v1/"):
                continue
            routes.add(
                (
                    function.attr.upper(),
                    normalize_path(route_path),
                )
            )
    return routes


def _safe_evidence(root: Path, value: str) -> Path | None:
    path = (root / value).resolve()
    try:
        path.relative_to(root.resolve())
    except ValueError:
        return None
    return path


def _validate_extension_schema(
    root: Path,
    reference: str | None,
    errors: list[str],
) -> None:
    if reference is None:
        return
    file_name, separator, fragment = reference.partition("#")
    if not separator or not fragment.startswith("/$defs/"):
        errors.append(f"invalid extension schema reference: {reference}")
        return
    path = (root / file_name).resolve()
    try:
        path.relative_to(root.resolve())
    except ValueError:
        errors.append(f"extension schema escapes repository: {reference}")
        return
    if not path.is_file():
        errors.append(f"missing extension schema: {file_name}")
        return
    try:
        schema = json.loads(path.read_text(encoding="utf-8"))
        Draft202012Validator.check_schema(schema)
    except Exception as exc:
        errors.append(f"invalid extension schema {file_name}: {exc}")
        return
    current: Any = schema
    for part in fragment.strip("/").split("/"):
        if not isinstance(current, dict) or part not in current:
            errors.append(f"missing extension schema fragment: {reference}")
            return
        current = current[part]
    try:
        Draft202012Validator.check_schema(current)
    except Exception as exc:
        errors.append(f"invalid extension schema fragment {reference}: {exc}")


def validate(
    formal: dict[str, Any],
    freeze: dict[str, Any],
    routes: set[tuple[str, str]],
    root: Path = ROOT,
) -> list[str]:
    errors: list[str] = []
    contract_meta = freeze.get("formal_contract") or {}
    expected_hash = contract_meta.get("canonical_sha256")
    actual_hash = canonical_sha256(formal)
    if expected_hash != actual_hash:
        errors.append(
            "formal contract canonical hash changed; review the freeze inventory "
            f"(expected {expected_hash}, actual {actual_hash})"
        )
    if contract_meta.get("version") != formal.get("info", {}).get("version"):
        errors.append("formal contract version does not match the freeze metadata")
    if freeze.get("status") != "COMPAT_FREEZE_CANDIDATE":
        errors.append("freeze status must remain COMPAT_FREEZE_CANDIDATE")

    formal_by_id = formal_operations(formal)
    open_items = {
        item.get("id")
        for item in freeze.get("open_items", [])
        if isinstance(item, dict) and item.get("status") == "OPEN"
    }
    if "FGX_06_FORMAL_EXECUTION_PROFILE" not in open_items:
        errors.append("FGX-06 formal/compatibility profile gap must remain OPEN")

    entries = freeze.get("operations")
    if not isinstance(entries, list):
        return errors + ["freeze operations must be a list"]
    seen: set[str] = set()
    formal_seen: set[str] = set()
    extension_count = 0
    for entry in entries:
        if not isinstance(entry, dict):
            errors.append("freeze operation entry must be an object")
            continue
        operation_id = entry.get("id")
        if not isinstance(operation_id, str) or not operation_id:
            errors.append("freeze operation has no id")
            continue
        if operation_id in seen:
            errors.append(f"duplicate freeze operation: {operation_id}")
            continue
        seen.add(operation_id)
        method = entry.get("method")
        path = entry.get("path")
        provider = entry.get("provider")
        source = entry.get("source")
        if method not in {item.upper() for item in HTTP_METHODS}:
            errors.append(f"{operation_id}: invalid method")
        if not isinstance(path, str) or not path.startswith("/internal/v1/"):
            errors.append(f"{operation_id}: invalid internal path")
        if provider not in {"DE_PYTHON", "FG_GO"}:
            errors.append(f"{operation_id}: invalid provider")
        evidence = entry.get("evidence")
        if not isinstance(evidence, list) or not evidence:
            errors.append(f"{operation_id}: evidence must be nonempty")
        else:
            for evidence_path in evidence:
                resolved = (
                    _safe_evidence(root, evidence_path)
                    if isinstance(evidence_path, str)
                    else None
                )
                if resolved is None or not resolved.is_file():
                    errors.append(
                        f"{operation_id}: missing or unsafe evidence {evidence_path}"
                    )
        if entry.get("request_id_required") is not True:
            errors.append(f"{operation_id}: X-Request-ID must be frozen as required")

        if source == "FORMAL":
            formal_count = sum(1 for item in entries if item.get("id") == operation_id)
            if formal_count != 1 or operation_id not in formal_by_id:
                errors.append(f"{operation_id}: unknown formal operation")
                continue
            formal_seen.add(operation_id)
            expected = formal_by_id[operation_id]
            for field in (
                "method",
                "path",
                "request_schema",
                "success_status",
                "success_schema",
                "request_id_required",
                "idempotency_key_required",
            ):
                if entry.get(field) != expected[field]:
                    errors.append(
                        f"{operation_id}: {field} drift "
                        f"(freeze={entry.get(field)!r}, contract={expected[field]!r})"
                    )
            operation = formal["paths"][path][method.lower()]
            default = operation.get("responses", {}).get("default", {})
            error_schema = (
                _ref_name(
                    default.get("content", {})
                    .get("application/json", {})
                    .get("schema", {})
                )
                if default
                else None
            )
            if error_schema != freeze.get("error_schema"):
                errors.append(
                    f"{operation_id}: default error schema does not match freeze"
                )
            if entry.get("request_profile") == "REVIEWED_COMPATIBILITY_OPEN":
                if operation_id != "FGX_06":
                    errors.append(
                        f"{operation_id}: only FGX-06 may use the open compatibility profile"
                    )
                if "FGX_06_FORMAL_EXECUTION_PROFILE" not in open_items:
                    errors.append("FGX-06 open profile is not registered")
            if (
                operation_id == "FGX_06"
                and entry.get("request_profile") != "REVIEWED_COMPATIBILITY_OPEN"
            ):
                errors.append(
                    "FGX-06 must retain the reviewed OPEN compatibility profile"
                )
            route = (method, normalize_path(path))
            if provider == "DE_PYTHON" and route not in routes:
                errors.append(f"{operation_id}: D/E route is missing: {method} {path}")
            if provider == "FG_GO" and route in routes:
                errors.append(f"{operation_id}: Go-owned route leaked into fg_api.py")
        elif source == "EXTENSION":
            extension_count += 1
            if operation_id in formal_by_id:
                errors.append(
                    f"{operation_id}: extension duplicates a formal operation"
                )
            route = (method, normalize_path(path))
            if provider == "DE_PYTHON" and route not in routes:
                errors.append(f"{operation_id}: D/E extension route is missing")
            _validate_extension_schema(
                root,
                entry.get("request_schema_ref"),
                errors,
            )
            _validate_extension_schema(
                root,
                entry.get("success_schema_ref"),
                errors,
            )
        else:
            errors.append(f"{operation_id}: unknown source {source!r}")

    missing_formal = sorted(set(formal_by_id) - formal_seen)
    if missing_formal:
        errors.append(
            "formal operations missing from freeze: " + ", ".join(missing_formal)
        )
    if extension_count != 3:
        errors.append(
            "freeze must contain the three reviewed async-task extensions "
            f"(found {extension_count})"
        )
    return errors


def main() -> int:
    try:
        formal = json.loads(FORMAL.read_text(encoding="utf-8"))
        freeze = json.loads(FREEZE.read_text(encoding="utf-8"))
        routes = de_routes(DE_ROUTES)
        errors = validate(formal, freeze, routes)
    except (OSError, ValueError, SyntaxError, json.JSONDecodeError) as exc:
        print(f"ERROR: {exc}")
        return 1
    if errors:
        for error in errors:
            print(f"ERROR: {error}")
        return 1
    print(
        "OK: R11 runtime compatibility freeze "
        f"({len(formal['paths'])} paths, {len(freeze['operations'])} operations, "
        f"{len(routes)} D/E routes, {len(freeze['open_items'])} open item)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
