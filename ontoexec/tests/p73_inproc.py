"""Integration host for one formal metric and one downstream formal rule."""

import os
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from app import asset_resolver, c2_inproc, d, resolver, store
from app.fg_context import authorization


def consume(providers, local, method, metric, rule):
    from cognitive_platform.domains.a_assets.a4_model import ContextLevel
    from cognitive_platform.domains.g_governance.access_control import AccessRequest

    auth = local.operator
    token = auth.evidence
    identity = dict(user_id=auth.user.subject, application_id=auth.app.subject)
    run_id = uuid4().hex

    class Reader(asset_resolver.A4AssetResolver):
        def _context(self, evidence, uid, level):
            assert token is evidence and uid in (metric["asset_id"], rule["asset_id"])
            return providers.a4.get_context(evidence, uid, level=ContextLevel(level))

    def decide(principal, target, action, context):
        assert principal == identity and target["type"] == "asset" and action == "EXECUTE"
        request = AccessRequest("execute", "asset", frozenset({"a1/asset/" + target["id"]}))
        assert providers.authorize(token, request) == request
        return dict(decision="ALLOW", policy_id="local.p73", obligations=[])

    def call(base, step, result, refs, **payload):
        env = dict(task_id=uuid4().hex, principal_context=identity, correlation_context=dict(request_id=uuid4().hex),
                   target=dict(asset_id=base["asset_id"], asset_version=str(base["revision"])),
                   capability_type="BASIC_RULE" if "inputs" in payload else "BASIC_METRIC", payload=payload,
                   execution_options=dict(timeout_ms=30000))
        return dict(env=env, step=dict(base=method, step_id=step, result_id=result, run_id=run_id, evidence=refs))

    def run(request):
        result, status = d.handle(**request)
        assert status == 200, result["error"]
        assert result["status"] == "SUCCESS"
        return result

    db = Path(os.environ["P53_EVIDENCE_DIR"]) / ("p73-" + run_id + ".db")
    assert not db.exists() and c2_inproc.configured() is None
    trace = authorization.set(token)
    evidence = c2_inproc.evidence_var.set(token)
    try:
        c2_inproc.configure(providers)
        with (patch.object(asset_resolver, "configured", lambda: Reader("http://unused.invalid")),
              patch.object(resolver, "g1", lambda: SimpleNamespace(decide=decide)),
              patch.dict(os.environ, DE_FG_DOWNSTREAM="integrated"), patch.object(store, "PLATFORM_DB", db)):
            store.init()
            before = len(local.seen)
            params = {a.name: a.value for a in local.requested.arguments}
            value = run(call(metric, "supply", "net", [], parameters=params))
            assert value["data"]["value"] == "160.0000"
            ref = value["evidence_ref"]
            print("D metric", ref, flush=True)
            check = call(rule, "check", "verdict", [ref], inputs={"quantity": "180.0000"})
            verdict = run(check)
            assert verdict["data"]["outcome"] == "UNSATISFIED"
            proof = store.get_evidence(verdict["evidence_ref"])["upstream"]["receipt"]
            assert proof["dependencies"][0]["prior_evidence_id"] == ref
            assert proof["method"]["sources"][0]["purpose"] == "可用量"
            assert run(check) == verdict
            local.restricted = auth.app
            try:
                denied, code = d.handle(**check)
                assert code == 403 and denied["data"] is None, (code, denied["error"])
            finally:
                local.restricted = None
            assert run(check) == verdict and len(local.seen) == before + 1
            return dict(metric=ref, verdict=verdict["evidence_ref"], outcome=verdict["data"]["outcome"],
                        controlled_reads=len(local.seen) - before, database=db.name)
    finally:
        c2_inproc.reset()
        c2_inproc.evidence_var.reset(evidence)
        authorization.reset(trace)
