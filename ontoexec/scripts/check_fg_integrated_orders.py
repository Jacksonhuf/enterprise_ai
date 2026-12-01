"""Run R19 order regression in a fresh data directory and Python process.

Uses checked-in upstream SQL, real E/D execution and a local F/G callback fixture.
It does not contact production C2/G1 or require an existing platform.db.
"""
from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory(prefix="fg-integrated-orders-") as tmp:
        data = Path(tmp)
        source = data / "upstream_src"
        source.mkdir()
        shutil.copy2(root / "data/upstream_src/create-database.sql", source)
        env = os.environ.copy()
        # Explicit adapters keep a developer's live integration settings out of tests.
        env.update({
            "DE_DATA_DIR": str(data),
            "DE_UPSTREAM_DIR": str(data),
            "DE_FG_DOWNSTREAM": "integrated",
            "DE_C2_MODE": "mock",
            "DE_G1_MODE": "mock",
            "DE_FG_URL": "http://fg-fixture.invalid",
            "COGNARA_SERVICE_TOKEN": "integrated-orders-test-only",
            "FG_INTEGRATED_ORDERS_TEST": "1",
        })
        init = subprocess.run(
            [sys.executable, "-m", "app.init_db"],
            cwd=root, env=env, check=False,
        )
        if init.returncode != 0:
            return init.returncode
        return subprocess.run(
            [sys.executable, "-m", "pytest", "-q", str(root / "tests/test_fg_integrated_orders.py")],
            cwd=root.parent, env=env, check=False,
        ).returncode


if __name__ == "__main__":
    raise SystemExit(main())
