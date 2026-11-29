#!/usr/bin/env python3
"""Run scenario acceptance scripts against an isolated temporary D/E data set."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ONTOEXEC = Path(__file__).resolve().parents[1]
CHECKS = (
    "tests/test_capabilities.py",
    "tests/test_scenario_services.py",
    "tests/test_console.py",
    "tests/test_demo.py",
)


def _environment(data_dir: Path) -> dict[str, str]:
    return {
        **os.environ,
        "DE_DATA_DIR": str(data_dir),
        "DE_STARTUP_BOOTSTRAP": "1",
        "DE_FG_DOWNSTREAM": "rules",
        "DE_UPSTREAM_DIR": str(ONTOEXEC / "data" / "upstream_src"),
        "FG_SCENARIO_TESTS": "1",
        "PYTHONUTF8": "1",
        "PYTHONPATH": str(ONTOEXEC),
    }


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="fg-scenario-acceptance-") as temporary:
        data_dir = Path(temporary) / "data"
        data_dir.mkdir(parents=True)
        shutil.copytree(ONTOEXEC / "data" / "raw", data_dir / "raw")
        upstream_src = data_dir / "upstream_src"
        upstream_src.mkdir()
        shutil.copy2(
            ONTOEXEC / "data" / "upstream_src" / "create-database.sql",
            upstream_src / "create-database.sql",
        )
        env = _environment(data_dir)
        os.environ.clear()
        os.environ.update(env)
        sys.path.insert(0, str(ONTOEXEC))
        from app import bootstrap

        bootstrap.ensure()
        for check in CHECKS:
            result = subprocess.run(
                [sys.executable, check],
                cwd=ONTOEXEC,
                env=env,
                timeout=120,
            )
            if result.returncode != 0:
                print(
                    f"Scenario acceptance failed: {check}",
                    file=sys.stderr,
                )
                return result.returncode
    print("Scenario acceptance passed with isolated temporary data.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
