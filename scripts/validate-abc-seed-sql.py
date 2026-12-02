#!/usr/bin/env python3
"""Validate that the A/B/C MySQL seed is directly executable without sed rewrites."""
from __future__ import annotations

import hashlib
import sys
from pathlib import Path


SEED = (
    Path(__file__).resolve().parents[1]
    / "modules/ontologymodel/scripts/data_setup/mysql/create-database.sql"
)
REQUIRED_TABLES = (
    "customers",
    "customer_orders",
    "inventory",
    "inventory_inbound",
    "bom_headers",
    "bom_items",
    "work_centers",
    "routings",
    "atp_commitments",
)
REQUIRED_SAMPLES = (
    "('SO1001', 'CUST_VIP_01', 'FG_A100', 180",
    "('SO1002', 'CUST_KEY_01', 'FG_A100', 200",
    "('INV001', 'FG_A100', 'PLANT1', 'FG', 40, 0, 20, 20",
    "('INV004', 'COMP_CHIP_X1', 'PLANT1', 'RM', 180, 100, 220, 60",
)


def malformed_comment_lines(sql: str) -> list[int]:
    """Find MySQL ``--`` comments without required following whitespace."""
    errors: list[int] = []
    quote: str | None = None
    escaped = False
    for line_number, line in enumerate(sql.splitlines(), start=1):
        if line.strip() == "/NO INSERT/":
            errors.append(line_number)
            continue
        i = 0
        while i < len(line) - 1:
            char = line[i]
            if escaped:
                escaped = False
                i += 1
                continue
            if quote is not None:
                if char == "\\":
                    escaped = True
                elif char == quote:
                    if i + 1 < len(line) and line[i + 1] == quote:
                        i += 1
                    else:
                        quote = None
                i += 1
                continue
            if char in {"'", '"', "`"}:
                quote = char
                i += 1
                continue
            if char == "-" and line[i + 1] == "-":
                following = line[i + 2] if i + 2 < len(line) else ""
                if following and not following.isspace() and following != "-":
                    errors.append(line_number)
                break
            i += 1
    return errors


def validate(sql: str) -> list[str]:
    errors = []
    for line_number in malformed_comment_lines(sql):
        errors.append(f"line {line_number}: malformed MySQL comment marker")
    lowered = sql.lower()
    for table in REQUIRED_TABLES:
        if f"create table {table}" not in lowered:
            errors.append(f"missing required table: {table}")
    for sample in REQUIRED_SAMPLES:
        if sample not in sql:
            errors.append(f"missing required seed sample: {sample}")
    if "create database if not exists ontology_demo_database" not in lowered:
        errors.append("missing deterministic Ontology_Demo_Database creation")
    return errors


def main() -> int:
    sql = SEED.read_text(encoding="utf-8")
    errors = validate(sql)
    if errors:
        for error in errors:
            print(f"ERROR: {error}", file=sys.stderr)
        return 1
    digest = hashlib.sha256(sql.encode("utf-8")).hexdigest()
    print(
        "OK: A/B/C MySQL seed direct-import syntax "
        f"({len(REQUIRED_TABLES)} required tables, sha256={digest})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
