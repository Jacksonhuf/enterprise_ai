#!/usr/bin/env python3
"""Validate R02 page/API acceptance matrix fixture against router, views, and R18 manifest (v1.43)."""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FX = ROOT / "docs/development/fixtures"
ROUTER = Path(__file__).resolve().parents[1] / "archive/frontend-pre-v0.28.8/src/cognara/router.ts"
MANIFEST = Path(__file__).resolve().parents[1] / "archive/frontend-pre-v0.28.8/r18-baselines/manifest.json"
SERVER = ROOT / "backend/platform/internal/platform/api/server.go"
API_RE = re.compile(r"^(GET|POST|PUT|DELETE|PATCH) (/[^\s]+)$")
REGISTERED_RE = re.compile(r'(?:add|HandleFunc)\("(GET|POST|PUT|DELETE|PATCH) (/[^"]+)"')
ROUTE_RE = re.compile(r'^[ \t]*(?:\{[ \t]*)?path:[ \t]*"(/[^"]*)"', re.MULTILINE)
ROUTE_STRING_RE = re.compile(r'^[ \t]*"(/[^"]+)",?[ \t]*$', re.MULTILINE)


def archived_view(view: str) -> Path:
    if view.startswith("frontend/"):
        return Path(__file__).resolve().parents[1] / "archive/frontend-pre-v0.28.8" / view.removeprefix("frontend/")
    return Path(__file__).resolve().parents[1] / view


def path_segments(path: str) -> list[str]:
    return [segment for segment in path.split("/") if segment]


def api_matches(want: tuple[str, str], registered: tuple[str, str]) -> bool:
    want_method, want_path = want
    registered_method, registered_path = registered
    if want_method != registered_method:
        return False
    want_parts = path_segments(want_path)
    registered_parts = path_segments(registered_path)
    if len(want_parts) != len(registered_parts):
        return False
    for wanted, actual in zip(want_parts, registered_parts):
        actual_parameter = actual.startswith("{") and actual.endswith("}")
        wanted_parameter = wanted.startswith("{") and wanted.endswith("}")
        if actual_parameter:
            if not wanted_parameter and not wanted:
                return False
            continue
        if wanted_parameter or wanted != actual:
            return False
    return True


def main() -> None:
    path = Path(sys.argv[1])
    matrix = json.loads(path.read_text(encoding="utf-8"))
    status = matrix.get("matrix_status")
    if status not in (
        "R02_PAGE_API_ACCEPTANCE_MATRIX_V143",
        "R02_PAGE_API_ACCEPTANCE_MATRIX_V145",
        "R02_PAGE_API_ACCEPTANCE_MATRIX_V149",
        "R02_PAGE_API_ACCEPTANCE_MATRIX_V150",
        "R02_PAGE_API_ACCEPTANCE_MATRIX_V151",
    ):
        raise SystemExit("matrix_status must be V143, V145, V149, V150, or V151")
    if matrix.get("matrix_status") in (
        "R02_PAGE_API_ACCEPTANCE_MATRIX_V150",
        "R02_PAGE_API_ACCEPTANCE_MATRIX_V151",
    ):
        link = matrix.get("gap_registry_link", "")
        if not link or not (FX / link).is_file():
            raise SystemExit("V150/V151 matrix requires valid gap_registry_link fixture")
    entries = matrix.get("entries", [])
    expected = int(matrix.get("design_entry_count", 17))
    if len(entries) != expected:
        raise SystemExit(f"entries count {len(entries)} != design_entry_count {expected}")
    ids = [e["design_id"] for e in entries]
    if len(ids) != len(set(ids)):
        raise SystemExit("duplicate design_id in entries")
    manifest_slugs = {
        s["slug"]
        for s in json.loads(MANIFEST.read_text(encoding="utf-8"))["spots"]
    }
    expected_spots = int(matrix.get("r18_spot_count_expected", 38))
    if len(manifest_slugs) != expected_spots:
        raise SystemExit(f"manifest spot count {len(manifest_slugs)} != {expected_spots}")
    router_text = ROUTER.read_text(encoding="utf-8")
    patterns = set(ROUTE_RE.findall(router_text)) | set(ROUTE_STRING_RE.findall(router_text))
    if not patterns:
        raise SystemExit("no registered routes parsed from router.ts")
    registered_apis = [
        (method, api_path)
        for method, api_path in REGISTERED_RE.findall(SERVER.read_text(encoding="utf-8"))
    ]
    if not registered_apis:
        raise SystemExit("no registered APIs parsed from server.go")

    def validate_routes(block: dict, label: str) -> None:
        for route in block.get("routes", []):
            if route.partition("?")[0] not in patterns:
                raise SystemExit(f"{label}: route not in router: {route}")

    primary_apis: list[str] = []
    for entry in entries:
        validate_routes(entry, entry["design_id"])
        for slug in entry.get("r18_slugs", []):
            if slug not in manifest_slugs:
                raise SystemExit(f"{entry['design_id']}: unknown r18 slug {slug}")
        for view in entry.get("views", []):
            vp = archived_view(view)
            if not vp.is_file():
                raise SystemExit(f"{entry['design_id']}: missing view file {view}")
        primary_apis.extend(entry.get("primary_apis", []))

    def ingest_extra(block: dict | None, label: str) -> None:
        if not block:
            return
        validate_routes(block, label)
        for slug in block.get("r18_slugs", []):
            if slug not in manifest_slugs:
                raise SystemExit(f"{label}: unknown r18 slug {slug}")
        for view in block.get("views", []):
            if view and not archived_view(view).is_file():
                raise SystemExit(f"{label}: missing view {view}")

    ingest_extra(matrix.get("settings_sections_entry"), "settings_sections")
    for i, block in enumerate(matrix.get("supplementary_r18_mappings", [])):
        ingest_extra(block, f"supplementary[{i}]")
    all_matrix_slugs: set[str] = set()
    for entry in entries:
        all_matrix_slugs.update(entry.get("r18_slugs", []))
    extra = matrix.get("settings_sections_entry")
    if extra:
        all_matrix_slugs.update(extra.get("r18_slugs", []))
        primary_apis.extend(extra.get("primary_apis", []))
    for block in matrix.get("supplementary_r18_mappings", []):
        all_matrix_slugs.update(block.get("r18_slugs", []))
        primary_apis.extend(block.get("primary_apis", []))
    uncovered = manifest_slugs - all_matrix_slugs
    if uncovered:
        raise SystemExit(f"R18 slugs not mapped to any design entry: {sorted(uncovered)}")
    for api in primary_apis:
        match = API_RE.fullmatch(api)
        if not match:
            raise SystemExit(f"primary API must be exactly 'METHOD path': {api}")
        wanted = (match.group(1), match.group(2))
        if not any(api_matches(wanted, actual) for actual in registered_apis):
            raise SystemExit(f"primary API is not registered in server.go: {api}")
    print(
        f"OK: R02 matrix ({len(entries)} design entries, "
        f"{len(all_matrix_slugs)} R18 slugs, "
        f"{len(set(primary_apis))} unique APIs mapped)"
    )
    print(f"Validated {path}")


if __name__ == "__main__":
    main()
