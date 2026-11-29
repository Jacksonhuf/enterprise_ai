from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

MARKER = "FG_PLAN_INTEGRATION_DATA"


if os.getenv(MARKER):
    class PlanIntegrationTests(unittest.TestCase):
        def test_two_real_e_calls_keep_all_execution_and_evidence_ids(self):
            from app import bootstrap, llm_chat

            bootstrap.ensure()
            plan = {
                "kind": "PLAN",
                "plan": "对比两个订单的交付承诺",
                "steps": [
                    {
                        "kind": "SERVICE",
                        "service_id": "svc.delivery.commit-check",
                        "version": "1.0.0",
                        "input": {"order_id": "SO1001"},
                    },
                    {
                        "kind": "SERVICE",
                        "service_id": "svc.delivery.commit-check",
                        "version": "1.0.0",
                        "input": {"order_id": "SO1003"},
                    },
                ],
            }
            talk = {
                "reply": "两单都不能直接承诺，需要分别补货。",
                "brief": {"conclusion": "两单均需补货"},
            }
            with patch.object(
                llm_chat,
                "_chat",
                side_effect=[
                    json.dumps(plan, ensure_ascii=False),
                    json.dumps(talk, ensure_ascii=False),
                ],
            ):
                started = time.monotonic()
                result = llm_chat.ask_llm("SO1001 和 SO1003 哪个更急？")
                elapsed = time.monotonic() - started

            self.assertEqual(result["path"], "PLAN")
            self.assertEqual(result["result"]["status"], "SUCCESS")
            self.assertEqual(len(result["result"]["steps"]), 2)
            self.assertEqual(len(result["execution_ids"]), 8)
            self.assertEqual(len(result["evidence_refs"]), 8)
            self.assertEqual(len(set(result["execution_ids"])), 8)
            self.assertEqual(len(set(result["evidence_refs"])), 8)
            self.assertEqual(result["understood"]["order_id"], "SO1001、SO1003")
            self.assertLess(elapsed, 15.0)

else:
    class PlanIntegrationLauncher(unittest.TestCase):
        def test_isolated_plan_integration_child(self):
            with tempfile.TemporaryDirectory(
                prefix="fg-plan-integration-",
                ignore_cleanup_errors=True,
            ) as temporary:
                data_dir = Path(temporary)
                shutil.copytree(ROOT / "data" / "raw", data_dir / "raw")
                repo = str(ROOT)
                env = {
                    **os.environ,
                    MARKER: str(data_dir),
                    "DE_DATA_DIR": str(data_dir),
                    "DE_UPSTREAM_DIR": str(data_dir / "missing-upstream"),
                    "DE_STARTUP_BOOTSTRAP": "1",
                    "DE_FG_DOWNSTREAM": "rules",
                    "DE_LLM_ENV_FILE": str(data_dir / "missing.env"),
                    "PYTHONPATH": os.pathsep.join(
                        filter(None, (repo, os.environ.get("PYTHONPATH")))
                    ),
                    "PYTHONUTF8": "1",
                }
                completed = subprocess.run(
                    [sys.executable, str(Path(__file__).resolve())],
                    cwd=ROOT,
                    env=env,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=30,
                )
                self.assertEqual(
                    completed.returncode,
                    0,
                    f"stdout={completed.stdout}\nstderr={completed.stderr}",
                )


if __name__ == "__main__":
    unittest.main()
