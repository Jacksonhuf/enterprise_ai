#!/usr/bin/env python3
"""Download a pinned Prometheus, scrape the local OpenMetrics mock, and verify it."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import socket
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VERSION = "3.16.0"
ARCHIVE = f"prometheus-{VERSION}.linux-amd64.tar.gz"
DIST_DIR = f"prometheus-{VERSION}.linux-amd64"
RELEASE = f"https://github.com/prometheus/prometheus/releases/download/v{VERSION}"
CACHE = Path.home() / ".cache" / "cognara-prometheus" / f"v{VERSION}"
ALERT_SOURCE = ROOT / "docs" / "development" / "fixtures" / "r21-alerting-dry-run.rules.json"


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def download(url: str, destination: Path) -> None:
    with urllib.request.urlopen(url, timeout=60) as response:
        destination.write_bytes(response.read())


def ensure_prometheus() -> Path:
    binary = CACHE / DIST_DIR / "prometheus"
    if binary.is_file() and os.access(binary, os.X_OK):
        return binary
    CACHE.mkdir(parents=True, exist_ok=True)
    archive = CACHE / ARCHIVE
    checksums = CACHE / "sha256sums.txt"
    if not archive.is_file():
        download(f"{RELEASE}/{ARCHIVE}", archive)
    if not checksums.is_file():
        download(f"{RELEASE}/sha256sums.txt", checksums)
    expected = ""
    for line in checksums.read_text(encoding="utf-8").splitlines():
        fields = line.split()
        if len(fields) >= 2 and fields[-1].lstrip("*") == ARCHIVE:
            expected = fields[0]
            break
    if not expected:
        raise RuntimeError("official Prometheus checksum is missing")
    actual = hashlib.sha256(archive.read_bytes()).hexdigest()
    if actual != expected:
        raise RuntimeError("Prometheus archive checksum mismatch")
    target = CACHE / DIST_DIR
    if target.exists():
        shutil.rmtree(target)
    with tarfile.open(archive, "r:gz") as bundle:
        bundle.extractall(CACHE, filter="data")
    binary.chmod(binary.stat().st_mode | 0o111)
    return binary


def wait_json(url: str, timeout: float = 30) -> dict:
    deadline = time.monotonic() + timeout
    last_error = ""
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=2) as response:
                return json.loads(response.read())
        except Exception as exc:  # transient startup and scrape polling
            last_error = str(exc)
        time.sleep(0.25)
    raise RuntimeError(f"Prometheus endpoint did not become ready: {last_error}")


def wait_target_up(base: str, timeout: float = 30) -> dict:
    deadline = time.monotonic() + timeout
    observed: list[dict] = []
    while time.monotonic() < deadline:
        targets = wait_json(base + "/api/v1/targets", timeout=5)
        observed = targets["data"]["activeTargets"]
        for target in observed:
            if (
                target.get("scrapePool") == "cognara-fg-ci-exporter"
                and target.get("health") == "up"
            ):
                return target
        time.sleep(0.5)
    summary = [
        {
            "scrapePool": target.get("scrapePool"),
            "health": target.get("health"),
            "lastError": target.get("lastError"),
        }
        for target in observed
    ]
    raise RuntimeError(f"Prometheus target did not become up: {summary!r}")


def wait_alert_firing(base: str, alert_name: str, timeout: float = 30) -> dict:
    deadline = time.monotonic() + timeout
    observed: list[dict] = []
    while time.monotonic() < deadline:
        response = wait_json(base + "/api/v1/alerts", timeout=5)
        observed = response["data"]["alerts"]
        for alert in observed:
            if alert.get("labels", {}).get("alertname") == alert_name:
                if alert.get("state") == "firing":
                    return alert
        time.sleep(0.5)
    summary = [
        {"labels": alert.get("labels"), "state": alert.get("state")}
        for alert in observed
    ]
    raise RuntimeError(f"Prometheus alert did not fire: {summary!r}")


def stop(process: subprocess.Popen | None) -> None:
    if process is None or process.poll() is not None:
        return
    process.terminate()
    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=5)


def main() -> int:
    started = time.monotonic()
    prometheus = ensure_prometheus()
    exporter_port = free_port()
    prometheus_port = free_port()
    while prometheus_port == exporter_port:
        prometheus_port = free_port()
    exporter = None
    server = None
    try:
        with tempfile.TemporaryDirectory(prefix="cognara-prometheus-") as temporary:
            temp = Path(temporary)
            config = temp / "prometheus.yml"
            metrics_path = temp / "metrics"
            alert_data = json.loads(ALERT_SOURCE.read_text(encoding="utf-8"))
            alert_rule = alert_data["rules"][0]
            threshold = float(alert_rule["threshold_seconds"])
            alert_value = threshold + 1.0
            metrics_path.write_text(
                "\n".join(
                    [
                        "# TYPE cognara_fg_runbook_smoke_read_seconds gauge",
                        f"cognara_fg_runbook_smoke_read_seconds {alert_value}",
                        "",
                    ]
                ),
                encoding="utf-8",
            )
            rules = temp / "alerts.yml"
            rules.write_text(
                "\n".join(
                    [
                        "groups:",
                        "  - name: cognara-r21-rehearsal",
                        "    rules:",
                        f"      - alert: {alert_rule['name']}",
                        f"        expr: cognara_fg_runbook_smoke_read_seconds > {threshold}",
                        "        for: 1s",
                        "        labels:",
                        "          severity: warning",
                        "          rehearsal: \"true\"",
                        "        annotations:",
                        "          summary: isolated R21 Prometheus alert rehearsal",
                        "",
                    ]
                ),
                encoding="utf-8",
            )
            config.write_text(
                "\n".join(
                    [
                        "global:",
                        "  scrape_interval: 1s",
                        "  evaluation_interval: 1s",
                        "rule_files:",
                        f"  - '{rules}'",
                        "scrape_configs:",
                        "  - job_name: cognara-fg-ci-exporter",
                        "    metrics_path: /metrics",
                        "    static_configs:",
                        f"      - targets: ['127.0.0.1:{exporter_port}']",
                        "",
                    ]
                ),
                encoding="utf-8",
            )
            exporter = subprocess.Popen(
                [
                    sys.executable,
                    str(ROOT / "scripts" / "serve-openmetrics-exporter-mock.py"),
                    str(exporter_port),
                ],
                env={**os.environ, "COGNARA_OPENMETRICS_PATH": str(metrics_path)},
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            server = subprocess.Popen(
                [
                    str(prometheus),
                    f"--config.file={config}",
                    f"--storage.tsdb.path={temp / 'data'}",
                    f"--web.listen-address=127.0.0.1:{prometheus_port}",
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            base = f"http://127.0.0.1:{prometheus_port}"
            wait_target_up(base)
            alert = wait_alert_firing(base, alert_rule["name"])
            query = urllib.parse.urlencode(
                {"query": "cognara_fg_runbook_smoke_read_seconds"}
            )
            result = wait_json(base + "/api/v1/query?" + query, timeout=20)
            samples = result["data"]["result"]
            if not samples:
                raise RuntimeError("Prometheus scrape returned no runbook metric")
            value = float(samples[0]["value"][1])
            if value != alert_value:
                raise RuntimeError(f"Prometheus metric mismatch: {value!r}")
            if alert["labels"].get("severity") != "warning" or alert["labels"].get("rehearsal") != "true":
                raise RuntimeError(f"Prometheus alert labels mismatch: {alert['labels']!r}")
        print(
            json.dumps(
                {
                    "status": "PASS",
                    "prometheus_version": VERSION,
                    "target_health": "up",
                    "job": "cognara-fg-ci-exporter",
                    "metric": "cognara_fg_runbook_smoke_read_seconds",
                    "value": value,
                    "alert": alert_rule["name"],
                    "alert_state": "firing",
                    "duration_sec": round(time.monotonic() - started, 3),
                },
                sort_keys=True,
            )
        )
        return 0
    finally:
        stop(server)
        stop(exporter)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, RuntimeError, ValueError) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        raise SystemExit(1)
