"""Primary CI contract/smoke scripts do not depend on the process locale."""
from __future__ import annotations

import ast
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
PYTHON = sys.executable


def run(script: str, *args: str, extra_env: dict[str, str] | None = None):
    env = dict(os.environ)
    env["PYTHONUTF8"] = "0"
    env["PYTHONIOENCODING"] = "utf-8"
    env.update(extra_env or {})
    return subprocess.run(
        [PYTHON, str(ROOT / "scripts" / script), *args],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )


class PrimaryCIScriptUTF8Tests(unittest.TestCase):
    def test_contract_capture_gate_reads_unicode_independent_of_locale(self):
        with tempfile.TemporaryDirectory() as temporary:
            capture = Path(temporary) / "contract.jsonl"
            sitecustomize = Path(temporary) / "sitecustomize.py"
            record = {
                "provider": "de-fg-api",
                "method": "POST",
                "path": "/internal/v1/executions",
                "request": {
                    "capability_type": "BASIC_METRIC",
                    "target": {"asset_id": "asset-1"},
                    "payload": {"parameters": {"query": "库存📦"}},
                    "execution_options": {"max_rows": 100},
                    "correlation_context": {
                        "turn_id": "turn-1",
                        "application_release_id": "release-1",
                        "assistant_message_id": "message-1",
                        "tool_call_id": "tool-1",
                    },
                    "principal_context": {
                        "tenant_id": "42",
                        "actor_user_id": "u1",
                        "application_id": "app1",
                    },
                },
                "response": {
                    "execution_id": "exec-1",
                    "status": "SUCCESS",
                    "result": {"value": 1},
                    "actual_dependencies": [],
                    "evidence_ref": {"execution_id": "exec-1"},
                    "error": None,
                },
                "status": 200,
            }
            capture.write_text(
                json.dumps(record, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )
            # The isolated local environment lacks the optional RFC3339 package.
            # Install only that checker in the child process; file encoding still
            # follows the explicit PYTHONUTF8=0 locale path under test.
            sitecustomize.write_text(
                "import jsonschema\n"
                "jsonschema.FormatChecker.checkers.setdefault("
                "'date-time', lambda value: True)\n",
                encoding="utf-8",
            )
            python_path = os.pathsep.join(
                value
                for value in (
                    temporary,
                    os.environ.get("PYTHONPATH", ""),
                )
                if value
            )
            result = run(
                "validate-contract-capture.py",
                str(capture),
                extra_env={"PYTHONPATH": python_path},
            )

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(
            "Validated 1 real internal HTTP request/response pairs",
            result.stdout,
        )

    def test_de_coverage_gate_reads_unicode_independent_of_locale(self):
        paths = (
            ("POST", "/internal/v1/references/validate"),
            ("POST", "/internal/v1/service-executions"),
            ("GET", "/internal/v1/executions/exe-1/evidence"),
            ("POST", "/internal/v1/identity/introspect"),
            ("POST", "/internal/v1/authorization/check"),
        )
        with tempfile.TemporaryDirectory() as temporary:
            capture = Path(temporary) / "coverage.jsonl"
            rows = [
                {
                    "provider": "de-fg-api",
                    "method": method,
                    "path": path,
                    "marker": "库存📦",
                }
                for method, path in paths
            ]
            capture.write_text(
                "\n".join(
                    json.dumps(row, ensure_ascii=False)
                    for row in rows
                )
                + "\n",
                encoding="utf-8",
            )
            result = run(
                "validate-fg-de-contract-coverage.py",
                str(capture),
            )

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("OK: D/E contract coverage", result.stdout)

    def test_runbook_smoke_summary_reads_and_writes_utf8_independent_of_locale(self):
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary) / "smoke.log"
            output = Path(temporary) / "summary.json"
            source.write_text(
                "库存📦\n"
                "--- PASS: TestR20Schema8RunbookDefaultSmoke\n"
                "write phase public+profile elapsed=12ms\n"
                "read phase workers=64 elapsed=34ms\n",
                encoding="utf-8",
            )
            result = run(
                "collect-runbook-smoke-summary.py",
                str(source),
                str(output),
            )
            summary = json.loads(output.read_text(encoding="utf-8"))

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(summary["status"], "pass")
        self.assertEqual(summary["write_phase_elapsed"], "12ms")
        self.assertEqual(summary["read_phase_elapsed"], "34ms")

    def test_alerting_render_pipeline_is_locale_independent(self):
        fixture = (
            ROOT
            / "docs/development/fixtures/r21-alerting-dry-run.rules.json"
        )
        data = json.loads(fixture.read_text(encoding="utf-8"))
        data["marker"] = "库存📦"
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary) / "rules.json"
            rendered = Path(temporary) / "alerts.prom.txt"
            source.write_text(
                json.dumps(data, ensure_ascii=False),
                encoding="utf-8",
            )
            validate = run(
                "validate-r21-alerting-dry-run.py",
                str(source),
            )
            render = run(
                "render-r21-alerting-staging-prometheus.py",
                str(source),
                str(rendered),
            )
            verify = run(
                "validate-r21-staging-alert-render.py",
                str(rendered),
            )
            text = rendered.read_text(encoding="utf-8")

        for result in (validate, render, verify):
            self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("STAGING IMPORT ONLY", text)
        self.assertEqual(text.count("ALERT "), 6)

    def test_alerting_gate_rejects_nonfinite_and_injectable_rules(self):
        fixture = (
            ROOT
            / "docs/development/fixtures/r21-alerting-dry-run.rules.json"
        )
        base = json.loads(fixture.read_text(encoding="utf-8"))
        cases = []
        for field, value in (
            ("threshold_seconds", True),
            ("threshold_seconds", float("inf")),
            ("pilot_observed_seconds", -1),
            ("name", "bad\nALERT injected"),
            ("metric", "fg.metric\nIF injected"),
            ("source_test", "Test\ninjected"),
        ):
            data = json.loads(json.dumps(base))
            data["rules"][0][field] = value
            cases.append(data)
        duplicate = json.loads(json.dumps(base))
        duplicate["rules"][1]["name"] = duplicate["rules"][0]["name"]
        cases.append(duplicate)

        with tempfile.TemporaryDirectory() as temporary:
            for index, data in enumerate(cases):
                path = Path(temporary) / f"invalid-{index}.json"
                path.write_text(
                    json.dumps(data, ensure_ascii=False, allow_nan=True),
                    encoding="utf-8",
                )
                result = run("validate-r21-alerting-dry-run.py", str(path))
                with self.subTest(index=index):
                    self.assertNotEqual(result.returncode, 0)
                    self.assertNotIn("OK:", result.stdout)

    def test_staging_import_ticket_reads_unicode_independent_of_locale(self):
        fixture = (
            ROOT
            / "docs/development/fixtures/staging-alert-import-ticket-example.json"
        )
        data = json.loads(fixture.read_text(encoding="utf-8"))
        data["notes"] = "库存📦非生产工单"
        with tempfile.TemporaryDirectory() as temporary:
            ticket = Path(temporary) / "ticket.json"
            ticket.write_text(
                json.dumps(data, ensure_ascii=False),
                encoding="utf-8",
            )
            result = run("validate-staging-import-ticket.py", str(ticket))

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("PENDING_SRE_CLOSE", result.stdout)

    def test_openmetrics_tier_pipeline_is_locale_independent(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            log = directory / "tier.log"
            summary = directory / "tier.json"
            rendered = directory / "tier.prom.txt"
            log.write_text(
                "库存📦\n"
                "message load tier workers=64 elapsed=120ms\n"
                "message load tier workers=96 elapsed=250ms\n"
                "governance usage tier workers=64 elapsed=90ms\n"
                "governance usage tier workers=96 elapsed=180ms\n",
                encoding="utf-8",
            )
            collect = run(
                "collect-tier-probe-summary.py",
                str(log),
                str(summary),
            )
            render = run(
                "render-openmetrics-from-tier-summary.py",
                str(summary),
                str(rendered),
            )
            verify = run(
                "validate-openmetrics-tier-linkage.py",
                str(summary),
                str(rendered),
            )
            text = rendered.read_text(encoding="utf-8")

        for result in (collect, render, verify):
            self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("cognara_fg_msg_load_tier64_seconds 0.12", text)
        self.assertIn("cognara_fg_gov_usage_tier96_seconds 0.18", text)

    def test_openmetrics_full_six_metric_snapshot_pipeline(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            tier = directory / "tier.json"
            runbook = directory / "runbook.json"
            mixed = directory / "mixed.json"
            mixed_log = directory / "mixed.log"
            stage1 = directory / "stage1.prom"
            stage2 = directory / "stage2.prom"
            stage3 = directory / "stage3.prom"
            tier.write_text(
                json.dumps(
                    {
                        "disclaimer": "TIER_PROBE_SUMMARY_NOT_SLO",
                        "marker": "库存📦",
                        "tiers": [
                            {
                                "probe": "message_load",
                                "workers": 64,
                                "elapsed": "120ms",
                            },
                            {
                                "probe": "message_load",
                                "workers": 96,
                                "elapsed": "250ms",
                            },
                            {
                                "probe": "governance_usage",
                                "workers": 64,
                                "elapsed": "90ms",
                            },
                            {
                                "probe": "governance_usage",
                                "workers": 96,
                                "elapsed": "180ms",
                            },
                        ],
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            runbook.write_text(
                json.dumps(
                    {
                        "status": "pass",
                        "read_phase_elapsed": "34ms",
                        "notes": "烟测📦",
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            mixed_log.write_text(
                (
                    "混合读📦\n"
                    "mixed read-only smoke routes=6 workers=36 elapsed=45ms\n"
                ),
                encoding="utf-8",
            )
            commands = (
                (
                    "render-openmetrics-from-tier-summary.py",
                    str(tier),
                    str(stage1),
                ),
                (
                    "render-openmetrics-from-runbook-summary.py",
                    str(runbook),
                    str(stage1),
                    str(stage2),
                ),
                (
                    "render-openmetrics-from-mixed-read-summary.py",
                    str(mixed),
                    str(stage2),
                    str(stage3),
                ),
                (
                    "validate-openmetrics-ci-snapshot-full.py",
                    str(tier),
                    str(runbook),
                    str(mixed),
                    str(stage3),
                ),
                (
                    "validate-openmetrics-exporter-draft.py",
                    str(stage3),
                ),
            )
            collect_mixed = run(
                "collect-mixed-read-probe-summary.py",
                str(mixed_log),
                str(mixed),
            )
            self.assertEqual(
                collect_mixed.returncode,
                0,
                collect_mixed.stderr,
            )
            results = [run(script, *args) for script, *args in commands]
            for index, result in enumerate(results):
                self.assertEqual(
                    result.returncode,
                    0,
                    f"step={index} stdout={result.stdout!r} stderr={result.stderr!r} "
                    f"files={sorted(path.name for path in directory.iterdir())}",
                )
            snapshot = stage3.read_text(encoding="utf-8")

        metrics = {
            line.split()[0]
            for line in snapshot.splitlines()
            if line.startswith("cognara_fg_")
        }
        self.assertEqual(len(metrics), 6)
        self.assertIn(
            "cognara_fg_runbook_smoke_read_seconds 0.034",
            snapshot,
        )
        self.assertIn(
            "cognara_fg_mixed_read_smoke_seconds 0.045",
            snapshot,
        )

    def test_test_sources_declare_text_encoding(self):
        violations = []
        for path in (ROOT / "ontoexec/tests").glob("test_*.py"):
            tree = ast.parse(path.read_text(encoding="utf-8-sig"))
            for node in ast.walk(tree):
                if not (
                    isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Attribute)
                    and node.func.attr in {"read_text", "write_text"}
                ):
                    continue
                if not any(
                    keyword.arg == "encoding"
                    for keyword in node.keywords
                ):
                    violations.append(
                        f"{path.name}:{node.lineno}:{node.func.attr}"
                    )

        self.assertEqual(violations, [])


if __name__ == "__main__":
    unittest.main()
