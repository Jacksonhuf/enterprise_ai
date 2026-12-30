#!/usr/bin/env python3
"""Ensure scripts-smoke R18 slugs match committed manifest and PNG baselines (v1.24)."""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SMOKE = Path(__file__).resolve().parents[1] / "archive/frontend-pre-v0.28.8/scripts-smoke.mjs"
BASE = Path(__file__).resolve().parents[1] / "archive/frontend-pre-v0.28.8/r18-baselines"
MANIFEST = BASE / "manifest.json"
IDENTITIES = {"demo-user", "demo-engineer", "demo-admin"}


def main() -> None:
    text = SMOKE.read_text(encoding="utf-8")
    spots_start = text.find("const r18Spots=[")
    if spots_start < 0:
        raise SystemExit("r18Spots declaration not found in scripts-smoke.mjs")
    spots_end = text.find("];", spots_start)
    if spots_end < 0:
        raise SystemExit("r18Spots array terminator not found in scripts-smoke.mjs")
    spots_text = text[spots_start:spots_end]
    smoke_spots = []
    for line in spots_text.splitlines():
        match = re.search(r"\{slug:'([^']+)',path:'([^']+)'(.*)\}", line)
        if not match:
            continue
        slug, path, rest = match.groups()
        identity_match = re.search(r"identity:'([^']+)'", rest)
        smoke_spots.append(
            {
                "slug": slug,
                "path": path,
                "identity": identity_match.group(1) if identity_match else None,
                "publicLogin": "publicLogin:true" in rest,
            }
        )
    smoke_slugs = [spot["slug"] for spot in smoke_spots]
    if not smoke_slugs:
        raise SystemExit("no r18 slugs in scripts-smoke.mjs")
    data = json.loads(MANIFEST.read_text(encoding="utf-8"))
    manifest_spots = data["spots"]
    manifest_slugs = [s["slug"] for s in manifest_spots]
    if smoke_slugs != manifest_slugs:
        raise SystemExit(
            f"slug order/count mismatch smoke={len(smoke_slugs)} manifest={len(manifest_slugs)}"
        )
    manifest_by_slug = {spot["slug"]: spot for spot in manifest_spots}
    for spot in smoke_spots:
        slug = spot["slug"]
        identity = spot["identity"]
        if spot["publicLogin"]:
            if identity is not None:
                raise SystemExit(f"{slug}: public login must not declare an identity")
        elif identity not in IDENTITIES:
            raise SystemExit(f"{slug}: non-public spot requires an explicit supported identity")
        recorded_identity = manifest_by_slug[slug].get("identity")
        if recorded_identity != identity:
            raise SystemExit(
                f"{slug}: manifest identity {recorded_identity!r} != explicit identity {identity!r}"
            )
    missing_png = [s for s in smoke_slugs if not (BASE / f"{s}.png").is_file()]
    if missing_png:
        raise SystemExit(f"missing baseline PNG: {missing_png[:5]}")
    print(f"OK: R18 manifest sync ({len(smoke_slugs)} spots)")
    print(f"Validated {SMOKE} vs {MANIFEST}")


if __name__ == "__main__":
    main()
