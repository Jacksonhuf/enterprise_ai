"""R11: keep the reviewed formal/compatibility ExecutionRequest difference explicit."""
from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[2]


def test_execution_request_profile_drift_gate():
    completed = subprocess.run(
        [sys.executable, str(ROOT / "scripts/validate-fg-execution-profile.py")],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
        check=False,
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr
    assert "formal V0.3" in completed.stdout
    assert "reviewed" in completed.stdout
