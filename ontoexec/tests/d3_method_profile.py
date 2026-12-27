"""Opt-in isolated D trace. No service startup, production credentials or external connections."""

from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context
from time import perf_counter

from app import store
from test_p73_steps import budget, run


def test_budget_profile_and_parallel_consumers(budget):
    def timed(call):
        start = perf_counter()
        result = run(call)
        return result, round((perf_counter() - start) * 1000, 2)

    source, cold = timed(budget.call("balance"))

    def consume():
        call = budget.call("evaluate", [source["evidence_ref"]])
        result, duration = timed(call)
        assert result["data"]["outcome"] == "SATISFIED"
        replay, elapsed = timed(call)
        assert replay == result
        event = store.get_evidence(result["evidence_ref"])
        assert event["upstream"]["receipt"]["dependencies"][0]["prior_evidence_id"] == source["evidence_ref"]
        step = event["steps"][0]
        return result["execution_id"], duration, elapsed, step["validation_ms"], step["duration_ms"]

    samples = [consume() for _ in range(20)]
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = [pool.submit(copy_context().run, consume) for _ in range(8)]
        parallel = [future.result() for future in futures]
    assert len({s[0] for s in samples + parallel}) == 28 and budget.reads == 1
    print({"producer_ms": cold, "rule_p95_ms": sorted(s[1] for s in samples)[18],
           "replay_p95_ms": sorted(s[2] for s in samples)[18],
           "validation_p95_ms": sorted(s[3] for s in samples)[18],
           "dispatch_p95_ms": sorted(s[4] for s in samples)[18],
           "parallel_max_ms": max(s[1] for s in parallel), "reads": budget.reads})
