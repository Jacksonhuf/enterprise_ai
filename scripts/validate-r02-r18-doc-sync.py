#!/usr/bin/env python3
"""Keep human R02/R18 progress documents aligned with machine fixtures."""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MATRIX = ROOT / "docs/development/fixtures/r02-page-api-acceptance-matrix-v1.45.json"
MANIFEST = Path(__file__).resolve().parents[1] / "archive/frontend-pre-v0.28.8/r18-baselines/manifest.json"
MATRIX_DOC = ROOT / "docs/development/r02-page-api-acceptance-matrix-v1.45.md"
R18_DOC = ROOT / "docs/development/r18-gap-checklist-v1.45.md"
PLAN = ROOT / "docs/development/remaining-work-and-delivery-plan.md"


def main() -> None:
    matrix = json.loads(MATRIX.read_text(encoding="utf-8"))
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    matrix_doc = MATRIX_DOC.read_text(encoding="utf-8")
    r18_doc = R18_DOC.read_text(encoding="utf-8")
    plan = PLAN.read_text(encoding="utf-8")
    matrix_version = MATRIX.stem.rsplit("-v", 1)[1]
    r02_row = next(
        (line for line in plan.splitlines() if line.startswith("| R02 |")),
        "",
    )
    claimed = re.search(r"matrix v(\d+\.\d+)", r02_row)
    if not claimed or claimed.group(1) != matrix_version:
        raise SystemExit(
            f"R02 task row must cite matrix v{matrix_version}"
        )

    slugs = {spot["slug"] for spot in manifest.get("spots", [])}
    expected = int(matrix.get("r18_spot_count_expected", -1))
    if expected != len(slugs):
        raise SystemExit(
            f"matrix expects {expected} R18 spots but manifest has {len(slugs)}"
        )
    if f"| R18抽页 | {expected}/{expected} |" not in matrix_doc:
        raise SystemExit("R02 human matrix does not state the current R18 spot count")
    if f"| Chromium烟测 | {expected}/{expected} |" not in r18_doc:
        raise SystemExit("R18 checklist does not state the current Chromium count")

    design_ids = {entry["design_id"] for entry in matrix.get("entries", [])}
    missing_design = sorted(design_id for design_id in design_ids if design_id not in matrix_doc)
    if missing_design:
        raise SystemExit(f"R02 human matrix is missing design IDs: {missing_design}")

    missing_slugs = sorted(slug for slug in slugs if f"`{slug}`" not in r18_doc)
    if missing_slugs:
        raise SystemExit(f"R18 checklist is missing manifest slugs: {missing_slugs}")

    for required in (
        "governance-access-groups",
        "governance-access-roles",
        "services-engineer",
        "services-narrow",
    ):
        if f"`{required}`" not in r18_doc:
            raise SystemExit(f"R18 checklist is missing dedicated slug {required}")

    for stale in ("38/38", "services仅窄"):
        if stale in matrix_doc or stale in r18_doc:
            raise SystemExit(f"R02/R18 human documents contain stale marker: {stale}")

    print(
        f"OK: R02/R18 docs sync ({len(design_ids)} design entries, "
        f"{len(slugs)} R18 spots)"
    )


if __name__ == "__main__":
    main()
