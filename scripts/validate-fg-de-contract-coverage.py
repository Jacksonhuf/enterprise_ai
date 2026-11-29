#!/usr/bin/env python3
"""R11-β: ensure contract-capture jsonl includes D/E fg_api paths from SO1002 chain."""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

REQUIRED = [
    ("POST", r"^/internal/v1/references/validate$"),
    ("POST", r"^/internal/v1/service-executions$"),
    ("GET", r"^/internal/v1/executions/[^/]+/evidence$"),
    ("POST", r"^/internal/v1/identity/introspect$"),
    ("POST", r"^/internal/v1/authorization/check$"),
]

EXTENDED = [
    ("POST", r"^/internal/v1/services/discover$"),
    ("POST", r"^/internal/v1/executions$"),
    ("POST", r"^/internal/v1/assets/discover$"),
    ("POST", r"^/internal/v1/assets/context$"),
    ("POST", r"^/internal/v1/execution-requests/lookup$"),
    ("POST", r"^/internal/v1/executions/[^/]+/cancel$"),
    ("POST", r"^/internal/v1/service-executions/[^/]+/cancel$"),
    ("GET", r"^/internal/v1/operations/status$"),
]

INGRESS = [
    ("POST", r"^/internal/v1/usage-events$"),
    ("POST", r"^/internal/v1/audit-events$"),
]


def main() -> int:
    path = Path(sys.argv[1])
    if not path.is_file():
        print(f"Missing capture file: {path}", file=sys.stderr)
        return 1
    rows: list[dict] = []
    de_rows: list[dict] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        rows.append(row)
        if row.get("provider") == "de-fg-api":
            de_rows.append(row)
    if not de_rows:
        print("No de-fg-api rows in capture (set COGNARA_CONTRACT_CAPTURE and run TestFGDE*)")
        return 1
    missing = []
    for method, pattern in REQUIRED:
        if not any(
            row.get("method") == method and re.fullmatch(pattern, row.get("path", ""))
            for row in rows
        ):
            missing.append(f"{method} {pattern}")
    if missing:
        print("Missing required D/E capture paths:")
        for m in missing:
            print(f"  - {m}")
        return 1
    extended_missing = [
        f"{method} {pattern}"
        for method, pattern in EXTENDED
        if not any(
            row.get("method") == method and re.fullmatch(pattern, row.get("path", ""))
            for row in rows
        )
    ]
    if extended_missing and os.environ.get("COGNARA_REQUIRE_FG_DE_EXTENDED") == "1":
        print("Missing extended D/E capture paths:")
        for m in extended_missing:
            print(f"  - {m}")
        return 1
    if extended_missing:
        print("WARN: extended D/E paths not captured:", ", ".join(extended_missing))
    ingress_missing = [
        f"{method} {pattern}"
        for method, pattern in INGRESS
        if not any(
            row.get("provider") == "fg-callback"
            and row.get("method") == method
            and re.fullmatch(pattern, row.get("path", ""))
            for row in rows
        )
    ]
    if ingress_missing and os.environ.get("COGNARA_REQUIRE_FG_DE_EXTENDED") == "1":
        print("Missing D/E→F/G ingress capture paths:")
        for m in ingress_missing:
            print(f"  - {m}")
        return 1
    if ingress_missing:
        print("WARN: FGX-10/12 ingress not captured:", ", ".join(ingress_missing))
    print(
        f"OK: D/E contract coverage ({len(de_rows)} de-fg-api rows; "
        f"{len(REQUIRED)} required path kinds present)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
