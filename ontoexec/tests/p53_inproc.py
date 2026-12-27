"""Opt-in in-process verification. Keep all D3 records in an isolated test store."""

import os
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from app import asset_resolver, c2_inproc, d1, d2, d3, metric_facts, resolver, store
from app.fg_context import authorization


def execute(providers, local, base, parameters, *, capability=None, expected="160.0000"):
    from cognitive_platform.domains.a_assets.a4_model import ContextLevel
    from cognitive_platform.domains.g_governance.access_control import AccessRequest

    auth = local.operator
    token = auth.evidence
    asset = base["asset_id"]
    env = dict(task_id=uuid4().hex, capability_type="BASIC_METRIC",
               target=dict(asset_id=asset, asset_version=str(base["revision"])),
               payload=dict(metric_ref=metric_facts.HANDLER, parameters=parameters),
               correlation_context=dict(request_id=uuid4().hex),
               principal_context=dict(user_id=auth.user.subject, application_id=auth.app.subject),
               execution_options=dict(timeout_ms=30000))

    if capability:
        env.update(capability_type=capability, payload=dict(inputs=parameters) if capability == "BASIC_RULE"
                   else dict(parameters=parameters))

    def decide(principal, target, action, context):
        assert principal == env["principal_context"] and target["type"] == "asset"
        assert target["id"] in (asset, local.asset, getattr(local, "child_asset", None))
        assert action == "EXECUTE" and context["task_id"] == env["task_id"]
        request = AccessRequest("execute", "asset", frozenset({"a1/asset/" + target["id"]}))
        assert providers.authorize(token, request) == request
        return dict(decision="ALLOW", policy_id="local.p53", obligations=[])

    class Reader(asset_resolver.A4AssetResolver):
        def _context(self, evidence, asset_id, level):
            assert token is evidence and asset_id == asset
            return providers.a4.get_context(evidence, asset_id, level=ContextLevel(level))

    a4 = Reader("http://unused.invalid")
    db = Path(os.environ["P53_EVIDENCE_DIR"]) / ("p53-" + env["task_id"] + ".db")
    assert not db.exists() and c2_inproc.configured() is None
    trace = authorization.set(token)
    identity = c2_inproc.evidence_var.set(token)
    try:
        c2_inproc.configure(providers)
        with (patch.object(asset_resolver, "configured", lambda: a4),
              patch.object(resolver, "g1", lambda: SimpleNamespace(decide=decide)),
              patch.dict(os.environ, DE_FG_DOWNSTREAM="integrated"),
              patch.object(store, "PLATFORM_DB", db)):
            bound = d1.validate(env)
            result = d2.dispatch(bound)
            assert result["status"] == "SUCCESS" and result["data"]["value"] == expected
            store.init()
            receipt = d3.record(bound, result, env["task_id"])
            event = store.get_evidence(receipt["evidence_id"])
            if capability:
                assert event["upstream"]["source"] == "B2_REVIEWED"
                proof = event["upstream"]["receipt"]
                if getattr(local, "child_asset", None):
                    rows, child = proof["dependencies"]
                    assert rows["mode"] == "COLLECTION" and rows["count"] == 2 and rows["evidence_ref"]
                    assert child["base"]["asset_id"] == local.child_asset and child["review_ref"]
                    assert child["findings"][0]["count"] == 1
                    return dict(result["data"], **receipt, child=child["outcome"], source=rows["evidence_ref"])
                assert proof["review_ref"] and len(proof["dependencies"]) == 1
                dep = proof["dependencies"][0]
                assert dep["base"]["asset_id"] == local.asset and dep["evidence_ref"]
                if capability == "BASIC_RULE":
                    assert proof["findings"] and result["data"]["outcome"] == expected
                result["data"]["evidence_ref"] = dep["evidence_ref"]
            else:
                assert event["upstream"]["receipt"]["evidence_ref"] == result["data"]["evidence_ref"]
            return dict(result["data"], **receipt, test_store=db.name)
    finally:
        c2_inproc.reset()
        c2_inproc.evidence_var.reset(identity)
        authorization.reset(trace)
