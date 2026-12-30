#!/usr/bin/env python3
"""Materialize the pre-V0.28.8 frontend snapshot for historical validators."""
import shutil
import subprocess
import tarfile
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
PIN = "cc5e7337db648645bca7f131231739d9b5ce2ec0"
DEST = REPO / "archive" / "frontend-pre-v0.28.8"
MARKER = DEST / "src" / "cognara" / "router.ts"


def have_pin() -> bool:
    return subprocess.run(
        ["git", "-C", str(REPO), "cat-file", "-e", PIN + "^{commit}"],
        capture_output=True,
    ).returncode == 0


def main() -> None:
    if MARKER.is_file():
        print("Archived frontend snapshot already present.")
        return
    if not have_pin():
        subprocess.run(["git", "-C", str(REPO), "fetch", "--depth=1", "origin", PIN], check=True)
    with tempfile.TemporaryDirectory(prefix="cognara-archive-") as temp:
        packed = Path(temp) / "frontend.tar"
        with packed.open("wb") as handle:
            subprocess.run(["git", "-C", str(REPO), "archive", PIN, "frontend"], check=True, stdout=handle)
        extract = Path(temp) / "extract"
        extract.mkdir()
        with tarfile.open(packed) as tar:
            tar.extractall(extract)
        DEST.parent.mkdir(parents=True, exist_ok=True)
        if DEST.exists():
            shutil.rmtree(DEST)
        shutil.move(str(extract / "frontend"), str(DEST))
    print("Restored archived frontend snapshot from", PIN)


if __name__ == "__main__":
    main()
