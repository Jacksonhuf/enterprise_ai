#!/usr/bin/env python3
"""R02-β: D/E fg_api linkage fixture gate."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "docs/development/fixtures/r02-de-fg-api-matrix-v1.84.json"


def main() -> int:
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else FIXTURE
    doc = json.loads(path.read_text(encoding="utf-8"))
    if doc.get("cognitive_provider") != "de-fg-api":
        raise SystemExit("cognitive_provider must be de-fg-api")
    if not doc.get("evidence_tests"):
        raise SystemExit("evidence_tests required")
    for entry in doc.get("entries", []):
        if entry.get("link_mode") != "de_fg_api_demo":
            raise SystemExit(f"{entry.get('design_id')}: link_mode must be de_fg_api_demo")
        if not entry.get("primary_cognitive_paths"):
            raise SystemExit(f"{entry.get('design_id')}: missing primary_cognitive_paths")
    print(f"OK: R02 D/E matrix linkage ({len(doc['entries'])} entries, provider=de-fg-api)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())