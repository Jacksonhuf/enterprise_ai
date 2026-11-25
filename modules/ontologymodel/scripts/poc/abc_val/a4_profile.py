"""Offline timing and connection-count comparison for A4 execution references."""

import argparse
from collections import defaultdict
from contextlib import closing, ExitStack
from functools import wraps
import json
from time import perf_counter, sleep
from unittest.mock import patch

from backend.tests.fixtures.abc_val import Scenario, bootstrap_facts
from cognitive_platform.be08_a4 import ExecutionEvidenceReferences
from cognitive_platform.domains.a_assets.a4_model import A4Error, ContextLevel
from scripts.poc.abc_val.scenario import MAPPING_ID


class PreviousSnapshot:
    def __init__(self, integration):
        self.integration = integration

    def describe_context_snapshot(self, evidence, version):
        snapshot = self.integration.describe_dependencies(evidence, version.asset_id, MAPPING_ID)
        return snapshot if snapshot.asset == version else None


def measure(scene, references, repeats, connect_delay):
    timings = defaultdict(list)
    with ExitStack() as patches:
        def instrument(label, instance, method, connect=False):
            call = getattr(instance, method)

            @wraps(call)
            def observed(*args, **kwargs):
                started = perf_counter()
                try:
                    if connect:
                        opening = perf_counter()
                        if connect_delay:
                            sleep(connect_delay)
                        timings["connection_preparation_model"].append((perf_counter() - opening) * 1000)
                    return call(*args, **kwargs)
                finally:
                    timings[label].append((perf_counter() - started) * 1000)

            patches.enter_context(patch.object(instance, method, observed))

        patches.enter_context(patch.object(scene.a4, "_execution_references", references))
        for name in ("summary", "professional", "execution"):
            instrument(f"A4.{name}", scene.a4, "_" + name)
        for label, obj, name in (
            ("BE08.previous_snapshot", scene.be08, "describe_dependencies"),
            ("BE08.context_snapshot", scene.queries, "describe_context_snapshot"),
            ("BE08.evidence", scene.reader, "read"),
            ("A123.asset", scene.assets, "get_asset"),
            ("A6.lifecycle", scene.lifecycle, "get_lifecycle"),
            ("A5.formal", scene.a5, "get_effective_revision"),
            ("A5.derive", scene.a5, "derivation_input"),
            ("B1.package", scene.b1, "read_package"),
            ("C2.status", scene.c2, "get_runtime_status"),
            ("C1.source", scene.c1, "get_source"),
            ("C1.resource", scene.c1, "get_resource"),
        ):
            instrument(label, obj, name)
        for label, service in (
            ("A123", scene.assets), ("A6", scene.lifecycle), ("A5", scene.a5),
            ("B1", scene.b1), ("C1", scene.c1), ("C2", scene.c2),
        ):
            instrument(f"transaction.{label}", service._repository, "transaction", connect=True)
        # The real ABC-VAL resource proof opens a facts connection and the
        # evidence store opens a separate evidence connection at these points.
        instrument("fact_proof", scene.proofs, "read", connect=True)
        instrument("evidence_lookup", scene.store, "lookup", connect=True)
        runs = []
        for _ in range(repeats):
            timings.clear()
            opened = perf_counter()
            try:
                context = scene.a4.get_context(scene.vip, scene.runtime_key.asset_id,
                                               level=ContextLevel.EXECUTION_CONTEXT)["execution"]
                status = context["status"]
                if status == "COMPATIBLE":
                    assert context["references"]["evidence_id"] == references.evidence_id
            except A4Error as exc:
                status = exc.code
            runs.append({"status": status, "total_ms": round((perf_counter() - opened) * 1000, 3),
                         "stages": {name: {"calls": len(samples), "inclusive_ms": round(sum(samples), 3)}
                                    for name, samples in sorted(timings.items())}})
        return runs


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repeats", type=int, default=5)
    parser.add_argument("--connect-ms", type=float, default=0, help="inject synthetic per-connection delay in memory")
    args = parser.parse_args()
    if args.repeats < 1 or not 0 <= args.connect_ms <= 50:
        parser.error("positive repeats and a connection delay from 0 to 50 ms are required")
    reports = {"mode": "offline_memory", "synthetic_connection_delay_ms": args.connect_ms}
    for name in ("previous", "current"):
        with closing(bootstrap_facts()) as facts:
            scene = Scenario(facts)
            assert scene.publish(scene.first_draft, 0).status == "ENABLED"
            scene.approve_count()
            result = scene.be08.execute(scene.vip, scene.runtime_key.asset_id, MAPPING_ID)
            snapshot = PreviousSnapshot(scene.be08) if name == "previous" else scene.queries
            references = ExecutionEvidenceReferences(snapshot, scene.reader, result.evidence_id)
            reports[name] = measure(scene, references, args.repeats, args.connect_ms / 1000)
    print(json.dumps(reports, indent=2))


if __name__ == "__main__":
    main()
