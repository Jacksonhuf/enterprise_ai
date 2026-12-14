#!/usr/bin/env python3
"""Extract runbook default smoke lines from go test output and write JSON summary."""
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

TEST = "TestR20Schema8RunbookDefaultSmoke"
OUTBOX_MYSQL_TESTS = (
    "TestTurnPersistCreatesAuditOutboxMySQLSchema9",
    "TestMySQLTurnCoCommitOutboxWorkerE2E",
    "TestMySQLTurnCoCommitOutboxWorkerReconcileE2E",
)
log_path = Path(sys.argv[1]) if len(sys.argv) > 1 else None
out_path = Path(sys.argv[2]) if len(sys.argv) > 2 else Path("/tmp/runbook-smoke-summary.json")
text = (
    log_path.read_text(encoding="utf-8")
    if log_path and log_path.is_file()
    else sys.stdin.read()
)

status = "unknown"
if re.search(rf"--- PASS: {re.escape(TEST)}", text):
    status = "pass"
elif re.search(rf"--- FAIL: {re.escape(TEST)}", text):
    status = "fail"
elif f"ok  	github.com" in text and TEST not in text:
    status = "included_in_package_ok"

write_elapsed = None
read_elapsed = None
for line in text.splitlines():
    if "write phase public+profile elapsed=" in line:
        m = re.search(r"elapsed=([\d.]+[a-zµ]+)", line)
        if m:
            write_elapsed = m.group(1)
    if "read phase workers=" in line and "elapsed=" in line:
        m = re.search(r"elapsed=([\d.]+[a-zµ]+)", line)
        if m:
            read_elapsed = m.group(1)

outbox_mysql: dict[str, str] = {}
for name in OUTBOX_MYSQL_TESTS:
    if re.search(rf"--- PASS: {name}", text):
        outbox_mysql[name] = "pass"
    elif re.search(rf"--- FAIL: {name}", text):
        outbox_mysql[name] = "fail"
    elif re.search(rf"--- SKIP: {name}", text):
        outbox_mysql[name] = "skip"

summary = {
    "test": TEST,
    "status": status,
    "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    "write_phase_elapsed": write_elapsed,
    "read_phase_elapsed": read_elapsed,
    "outbox_mysql_worker_tests": outbox_mysql,
    "notes": "Attach this file or CI artifact to runbook checklist §4 when production apply smoke is recorded.",
}
out_path.write_text(
    json.dumps(summary, indent=2, ensure_ascii=False) + "\n",
    encoding="utf-8",
)
print(json.dumps(summary, ensure_ascii=False))
if status == "fail":
    raise SystemExit(1)
