#!/usr/bin/env python3
"""Verify Prometheus firing alerts reach a pinned local Alertmanager webhook."""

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
import threading
import time
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROM_VERSION = "3.16.0"
AM_VERSION = "0.35.1"
PROM_CACHE = Path.home() / ".cache" / "cognara-prometheus" / f"v{PROM_VERSION}"
AM_CACHE = Path.home() / ".cache" / "cognara-alertmanager" / f"v{AM_VERSION}"


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def download(url: str, destination: Path) -> None:
    with urllib.request.urlopen(url, timeout=60) as response:
        destination.write_bytes(response.read())


def verified_archive(
    *,
    base_url: str,
    cache: Path,
    archive_name: str,
    dist_dir: str,
    executable: str,
) -> Path:
    binary = cache / dist_dir / executable
    if binary.is_file() and os.access(binary, os.X_OK):
        return binary
    cache.mkdir(parents=True, exist_ok=True)
    archive = cache / archive_name
    checksums = cache / "sha256sums.txt"
    if not archive.is_file():
        download(f"{base_url}/{archive_name}", archive)
    if not checksums.is_file():
        download(f"{base_url}/sha256sums.txt", checksums)
    expected = ""
    for line in checksums.read_text(encoding="utf-8").splitlines():
        fields = line.split()
        if len(fields) >= 2 and fields[-1].lstrip("*") == archive_name:
            expected = fields[0]
            break
    if not expected:
        raise RuntimeError(f"official checksum missing for {archive_name}")
    actual = hashlib.sha256(archive.read_bytes()).hexdigest()
    if actual != expected:
        raise RuntimeError(f"checksum mismatch for {archive_name}")
    target = cache / dist_dir
    if target.exists():
        shutil.rmtree(target)
    with tarfile.open(archive, "r:gz") as bundle:
        bundle.extractall(cache, filter="data")
    binary.chmod(binary.stat().st_mode | 0o111)
    return binary


def ensure_prometheus() -> Path:
    archive = f"prometheus-{PROM_VERSION}.linux-amd64.tar.gz"
    return verified_archive(
        base_url=f"https://github.com/prometheus/prometheus/releases/download/v{PROM_VERSION}",
        cache=PROM_CACHE,
        archive_name=archive,
        dist_dir=f"prometheus-{PROM_VERSION}.linux-amd64",
        executable="prometheus",
    )


def ensure_alertmanager() -> Path:
    archive = f"alertmanager-{AM_VERSION}.linux-amd64.tar.gz"
    return verified_archive(
        base_url=f"https://github.com/prometheus/alertmanager/releases/download/v{AM_VERSION}",
        cache=AM_CACHE,
        archive_name=archive,
        dist_dir=f"alertmanager-{AM_VERSION}.linux-amd64",
        executable="alertmanager",
    )


def wait_json(url: str, timeout: float = 30) -> dict:
    deadline = time.monotonic() + timeout
    last_error = ""
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=2) as response:
                return json.loads(response.read())
        except Exception as exc:  # transient startup
            last_error = str(exc)
        time.sleep(0.2)
    raise RuntimeError(f"service did not become ready: {last_error}")


def wait_target_up(base: str, timeout: float = 30) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        targets = wait_json(base + "/api/v1/targets", timeout=5)
        if any(
            target.get("scrapePool") == "cognara-fg-ci-exporter"
            and target.get("health") == "up"
            for target in targets["data"]["activeTargets"]
        ):
            return
        time.sleep(0.4)
    raise RuntimeError("Prometheus target did not become up")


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
    alertmanager = ensure_alertmanager()
    exporter_port = free_port()
    prometheus_port = free_port()
    alertmanager_port = free_port()
    webhook_port = free_port()
    received: list[dict] = []
    received_condition = threading.Condition()

    class WebhookHandler(BaseHTTPRequestHandler):
        def do_POST(self):
            length = int(self.headers.get("content-length", "0"))
            raw = self.rfile.read(length)
            try:
                payload = json.loads(raw)
            except ValueError:
                payload = {}
            with received_condition:
                received.append(payload)
                received_condition.notify_all()
            self.send_response(200)
            self.end_headers()

        def log_message(self, *_args):
            return

    webhook = ThreadingHTTPServer(("127.0.0.1", webhook_port), WebhookHandler)
    webhook_thread = threading.Thread(target=webhook.serve_forever, daemon=True)
    webhook_thread.start()
    exporter = None
    prom = None
    am = None
    try:
        with tempfile.TemporaryDirectory(prefix="cognara-alertmanager-") as temporary:
            temp = Path(temporary)
            metrics = temp / "metrics"
            threshold = 4.0
            metrics.write_text(
                f"# TYPE cognara_fg_runbook_smoke_read_seconds gauge\n"
                f"cognara_fg_runbook_smoke_read_seconds {threshold + 1.0}\n",
                encoding="utf-8",
            )
            rules = temp / "alerts.yml"
            rules.write_text(
                "\n".join(
                    [
                        "groups:",
                        "  - name: cognara-r21-rehearsal",
                        "    rules:",
                        "      - alert: fg_runbook_smoke_read_phase_high",
                        f"        expr: cognara_fg_runbook_smoke_read_seconds > {threshold}",
                        "        for: 1s",
                        "        labels:",
                        "          severity: warning",
                        "          rehearsal: \"true\"",
                        "",
                    ]
                ),
                encoding="utf-8",
            )
            am_config = temp / "alertmanager.yml"
            am_config.write_text(
                "\n".join(
                    [
                        "route:",
                        "  receiver: rehearsal",
                        "  group_by: ['alertname']",
                        "  group_wait: 1s",
                        "  group_interval: 1s",
                        "  repeat_interval: 1h",
                        "receivers:",
                        "  - name: rehearsal",
                        "    webhook_configs:",
                        f"      - url: 'http://127.0.0.1:{webhook_port}/alerts'",
                        "        send_resolved: true",
                        "",
                    ]
                ),
                encoding="utf-8",
            )
            prom_config = temp / "prometheus.yml"
            prom_config.write_text(
                "\n".join(
                    [
                        "global:",
                        "  scrape_interval: 1s",
                        "  evaluation_interval: 1s",
                        "rule_files:",
                        f"  - '{rules}'",
                        "alerting:",
                        "  alertmanagers:",
                        "    - static_configs:",
                        f"        - targets: ['127.0.0.1:{alertmanager_port}']",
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
                env={
                    **os.environ,
                    "COGNARA_OPENMETRICS_PATH": str(metrics),
                    "COGNARA_OPENMETRICS_RELOAD": "1",
                },
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            am = subprocess.Popen(
                [
                    str(alertmanager),
                    f"--config.file={am_config}",
                    f"--storage.path={temp / 'am-data'}",
                    f"--web.listen-address=127.0.0.1:{alertmanager_port}",
                    "--cluster.listen-address=",
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            am_base = f"http://127.0.0.1:{alertmanager_port}"
            wait_json(am_base + "/api/v2/status")
            prom = subprocess.Popen(
                [
                    str(prometheus),
                    f"--config.file={prom_config}",
                    f"--storage.tsdb.path={temp / 'prom-data'}",
                    f"--web.listen-address=127.0.0.1:{prometheus_port}",
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            prom_base = f"http://127.0.0.1:{prometheus_port}"
            wait_target_up(prom_base)
            query = urllib.parse.urlencode(
                {"query": "cognara_fg_runbook_smoke_read_seconds"}
            )
            wait_json(prom_base + "/api/v1/query?" + query, timeout=20)
            deadline = time.monotonic() + 30
            firing_payload = None
            while time.monotonic() < deadline:
                with received_condition:
                    for item in received:
                        if item.get("status") == "firing":
                            firing_payload = item
                            break
                    if firing_payload:
                        break
                    received_condition.wait(timeout=0.5)
            if firing_payload is None:
                alerts = wait_json(am_base + "/api/v2/alerts", timeout=5)
                raise RuntimeError(f"Alertmanager webhook was not delivered: {alerts!r}")
            alerts = firing_payload.get("alerts") or []
            if not alerts:
                raise RuntimeError(f"webhook payload is not firing: {firing_payload!r}")
            labels = alerts[0].get("labels") or {}
            if labels.get("alertname") != "fg_runbook_smoke_read_phase_high" or labels.get("severity") != "warning":
                raise RuntimeError(f"webhook alert labels mismatch: {labels!r}")
            metrics.write_text(
                "# TYPE cognara_fg_runbook_smoke_read_seconds gauge\n"
                "cognara_fg_runbook_smoke_read_seconds 0\n",
                encoding="utf-8",
            )
            deadline = time.monotonic() + 30
            resolved_payload = None
            while time.monotonic() < deadline:
                with received_condition:
                    for item in received:
                        if item.get("status") == "resolved":
                            resolved_payload = item
                            break
                    if resolved_payload:
                        break
                    received_condition.wait(timeout=0.5)
            if resolved_payload is None:
                alerts = wait_json(am_base + "/api/v2/alerts", timeout=5)
                raise RuntimeError(f"Alertmanager resolved webhook was not delivered: {alerts!r}")
            resolved_alerts = resolved_payload.get("alerts") or []
            if not resolved_alerts or (resolved_alerts[0].get("labels") or {}).get("alertname") != labels["alertname"]:
                raise RuntimeError(f"resolved webhook labels mismatch: {resolved_payload!r}")
        print(
            json.dumps(
                {
                    "status": "PASS",
                    "prometheus_version": PROM_VERSION,
                    "alertmanager_version": AM_VERSION,
                    "alert": labels["alertname"],
                    "webhook_status": "firing->resolved",
                    "resolved_notifications": 1,
                    "duration_sec": round(time.monotonic() - started, 3),
                },
                sort_keys=True,
            )
        )
        return 0
    finally:
        stop(prom)
        stop(am)
        stop(exporter)
        webhook.shutdown()
        webhook.server_close()
        webhook_thread.join(timeout=2)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, RuntimeError, ValueError) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        raise SystemExit(1)
