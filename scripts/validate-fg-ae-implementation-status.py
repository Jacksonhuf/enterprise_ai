#!/usr/bin/env python3
"""Validate local FGX implementation metadata against routes and evidence."""
from __future__ import annotations

import ast
import copy
import json
import re
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = ROOT / "contracts/api/fg-ae-v0.3.json"
ROUTES = ROOT / "ontoexec/app/fg_api.py"
STATUS_LOCAL = "LOCAL_IMPLEMENTED_NOT_PRODUCTION_ACCEPTED"
STATUS_ABSENT = "NOT_IMPLEMENTED_IN_AUDITED_FORKS"
STATUS_PROPOSED = "PROPOSED_NOT_IMPLEMENTED"

LOCAL_IMPLEMENTATIONS = {
    "FGX_03": ("POST", "/internal/v1/assets/discover"),
    "FGX_04": ("POST", "/internal/v1/assets/context"),
    "FGX_05": ("POST", "/internal/v1/services/discover"),
    "FGX_06": ("POST", "/internal/v1/executions"),
    "FGX_07": ("POST", "/internal/v1/service-executions"),
    "FGX_08": ("GET", "/internal/v1/executions/{id}/evidence"),
    "FGX_09": ("GET", "/internal/v1/service-executions/{id}"),
    "FGX_11": ("GET", "/internal/v1/operations/status"),
    "FGX_14": ("POST", "/internal/v1/execution-requests/lookup"),
    "FGX_15": ("POST", "/internal/v1/executions/{id}/cancel"),
    "FGX_16": ("POST", "/internal/v1/service-executions/{id}/cancel"),
    "FGX_17": ("POST", "/internal/v1/references/validate"),
    "FGX_18": ("GET", "/internal/v1/resources/{id}/content-projection"),
}

NON_LOCAL_STATUSES = {
    "FGX_01": STATUS_ABSENT,
    "FGX_02": STATUS_ABSENT,
    "FGX_10": STATUS_ABSENT,
    "FGX_12": STATUS_ABSENT,
    "FGX_13": STATUS_ABSENT,
}


def normalize_path(path: str) -> str:
    return re.sub(r"\{[^}]+\}", "{}", path)


def collect_routes(path: Path) -> set[tuple[str, str]]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    routes: set[tuple[str, str]] = set()
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for decorator in node.decorator_list:
            if not isinstance(decorator, ast.Call):
                continue
            func = decorator.func
            if not (
                isinstance(func, ast.Attribute)
                and isinstance(func.value, ast.Name)
                and func.value.id == "app"
                and func.attr in {"get", "post"}
                and decorator.args
                and isinstance(decorator.args[0], ast.Constant)
                and isinstance(decorator.args[0].value, str)
            ):
                continue
            routes.add((func.attr.upper(), normalize_path(decorator.args[0].value)))
    return routes


def iter_operations(contract: dict[str, Any]):
    for path, item in contract.get("paths", {}).items():
        for method, operation in item.items():
            if method.lower() not in {"get", "post", "put", "patch", "delete"}:
                continue
            yield method.upper(), path, operation


def validate(
    contract: dict[str, Any],
    routes: set[tuple[str, str]],
    root: Path = ROOT,
) -> list[str]:
    errors: list[str] = []
    legend = contract.get("info", {}).get("x-implementation-status-legend", {})
    required_statuses = {STATUS_LOCAL, STATUS_ABSENT, STATUS_PROPOSED}
    if not required_statuses.issubset(legend):
        errors.append("implementation status legend is incomplete")

    operations: dict[str, tuple[str, str, dict[str, Any]]] = {}
    for method, path, operation in iter_operations(contract):
        operation_id = operation.get("operationId")
        if not isinstance(operation_id, str) or not operation_id:
            errors.append(f"{method} {path}: missing operationId")
            continue
        if operation_id in operations:
            errors.append(f"{operation_id}: duplicate operationId")
            continue
        operations[operation_id] = (method, path, operation)

    expected_ids = set(LOCAL_IMPLEMENTATIONS) | set(NON_LOCAL_STATUSES)
    actual_ids = set(operations)
    if actual_ids != expected_ids:
        missing = sorted(expected_ids - actual_ids)
        extra = sorted(actual_ids - expected_ids)
        if missing:
            errors.append(f"missing operations: {', '.join(missing)}")
        if extra:
            errors.append(f"unexpected operations: {', '.join(extra)}")

    for operation_id, (expected_method, expected_path) in LOCAL_IMPLEMENTATIONS.items():
        found = operations.get(operation_id)
        if found is None:
            continue
        method, path, operation = found
        if (method, path) != (expected_method, expected_path):
            errors.append(
                f"{operation_id}: expected {expected_method} {expected_path}, "
                f"found {method} {path}"
            )
        if operation.get("x-implementation-status") != STATUS_LOCAL:
            errors.append(f"{operation_id}: local implementation status is not explicit")
        if (method, normalize_path(path)) not in routes:
            errors.append(f"{operation_id}: provider route not found in fg_api.py")
        evidence = operation.get("x-local-evidence")
        if not isinstance(evidence, list) or not evidence:
            errors.append(f"{operation_id}: x-local-evidence must be a non-empty list")
            continue
        for evidence_path in evidence:
            if not isinstance(evidence_path, str) or not evidence_path.startswith(
                "ontoexec/tests/"
            ):
                errors.append(f"{operation_id}: invalid local evidence path")
                continue
            resolved = (root / evidence_path).resolve()
            try:
                resolved.relative_to((root / "ontoexec/tests").resolve())
            except ValueError:
                errors.append(f"{operation_id}: local evidence escapes tests directory")
                continue
            if not resolved.is_file():
                errors.append(f"{operation_id}: missing local evidence {evidence_path}")

    for operation_id, expected_status in NON_LOCAL_STATUSES.items():
        found = operations.get(operation_id)
        if found is None:
            continue
        _, _, operation = found
        if operation.get("x-implementation-status") != expected_status:
            errors.append(
                f"{operation_id}: expected {expected_status}, "
                f"found {operation.get('x-implementation-status')}"
            )
        if "x-local-evidence" in operation:
            errors.append(f"{operation_id}: non-local operation has local evidence")

    return errors


def main() -> int:
    contract = json.loads(CONTRACT.read_text(encoding="utf-8"))
    errors = validate(copy.deepcopy(contract), collect_routes(ROUTES))
    if errors:
        for error in errors:
            print(f"ERROR: {error}")
        return 1
    print(
        "OK: FGX implementation metadata "
        f"({len(LOCAL_IMPLEMENTATIONS)} local routes, "
        f"{len(NON_LOCAL_STATUSES)} non-local operations)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
