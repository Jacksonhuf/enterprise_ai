"""R21: verify the D/E health OpenMetrics endpoint over a real uvicorn socket."""
from __future__ import annotations

import os
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _free_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return listener.getsockname()[1]


class HealthHTTPSmokeTests(unittest.TestCase):
    def test_openmetrics_health_over_real_http(self):
        port = _free_port()
        script = """
import os
import uvicorn
from app import fg_api
uvicorn.run(
    fg_api.app,
    host="127.0.0.1",
    port=int(os.environ["TEST_HEALTH_PORT"]),
    log_level="warning",
)
"""
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temporary:
            env = {
                **os.environ,
                "DE_DATA_DIR": temporary,
                "DE_STARTUP_BOOTSTRAP": "1",
                "DE_FG_DOWNSTREAM": "rules",
                "DE_FG_URL": "http://127.0.0.1:9",
                "COGNARA_SERVICE_TOKEN": "health-http-smoke-token",
                "TEST_HEALTH_PORT": str(port),
                "PYTHONUTF8": "1",
                "NO_PROXY": "127.0.0.1,localhost",
            }
            process = subprocess.Popen(
                [sys.executable, "-c", script],
                cwd=ROOT,
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
            )
            url = (
                f"http://127.0.0.1:{port}"
                "/healthz?format=prometheus"
            )
            try:
                deadline = time.monotonic() + 15
                response = None
                while time.monotonic() < deadline:
                    if process.poll() is not None:
                        output = process.stdout.read().decode(
                            "utf-8",
                            errors="replace",
                        )
                        self.fail(f"uvicorn exited before readiness: {output}")
                    try:
                        response = urllib.request.urlopen(url, timeout=2)
                        break
                    except (urllib.error.URLError, ConnectionError):
                        time.sleep(0.1)
                if response is None:
                    self.fail("health endpoint did not become ready")
                with response:
                    body = response.read().decode("utf-8")
                    self.assertEqual(response.status, 200)
                    self.assertTrue(
                        response.headers["Content-Type"].startswith(
                            "text/plain; version=0.0.4"
                        )
                    )
            finally:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=5)
                process.stdout.close()

        self.assertIn("cognara_de_health_up 1", body)
        self.assertIn("cognara_de_outbox_pending 0", body)
        self.assertIn(
            'cognara_de_outbox_audit_pending{outcome="failed"} 0',
            body,
        )
        self.assertIn('cognara_de_store_up{store="platform_database"} 1', body)
        self.assertNotIn(temporary, body)


if __name__ == "__main__":
    unittest.main()
