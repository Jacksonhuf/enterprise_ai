"""Opt-in P7-3 verification on independent B2/B3 versions, using the P6-2 controlled reader."""

from types import SimpleNamespace

from backend.tests.fixtures.p72_methods import confirm, form, output, prior, step
from backend.tests.integration import p62_rule_mysql as p62
from cognitive_platform.abc_provider import B3Dependencies
from cognitive_platform.domains.a_assets.a123_model import AssetKind, ProfessionalRef
from cognitive_platform.domains.g_governance.access_control import Grant


class Owner(p62.RuleOwner):
    method = method_asset = None

    def grant(self, principal, request):
        if (self.method and principal in (self.operator.user, self.operator.app)
                and self.authenticate(self.operator.evidence)):
            action, scope = request.action, request.scope
            if action in ("b32.read", "b32.review", "b32.create"):
                if all(s.split("/")[2] == self.method for s in scope if s.startswith("b32/method/")):
                    return Grant(principal, action, request.resource, scope)
            if action in ("a1.read", "a1.register", "a3.assign") and any(self.method in s for s in scope):
                return Grant(principal, action, request.resource, scope)
            if action in ("a123.read", "a6.read", "a6.activate", "a6.deactivate", "a6.history"):
                if not self.method_asset:
                    self.method_asset = self.lookup_method()
                if self.method_asset and "a1/asset/" + self.method_asset in scope:
                    return Grant(principal, action, request.resource, scope)
        return super().grant(principal, request)


class Verification(p62.Verification):
    owner = Owner

    def __init__(self, support, consume, connect):
        super().__init__(support, None)
        self.consume, self.connect = consume, connect

    def method_options(self, local):
        no_legacy = SimpleNamespace(read=lambda *_: None)
        return dict(method_workbench=True, b3=B3Dependencies(self.connect, no_legacy, no_legacy),
                    knowledge_support=lambda e, ref: bool(local.authenticate(e) and
                        (ref.kind, ref.object_id, ref.revision, ref.digest) in getattr(local, "approved", ())))

    def check_method(self, build, local, client, session, first, rule):
        token = local.operator.evidence
        providers = build()
        refs = [dict(source="B2", object_id=uid, revision=1, digest=base["digest"], kind=kind)
                for uid, base, kind in ((local.uid, first["base"], "METRIC"), (local.rule, rule, "RULE"))]
        local.approved = {(r["kind"], r["object_id"], r["revision"], r["digest"]) for r in refs}
        body = form(local.run, local.run + "-method", "逐项核对正式库存结果", "同一物料和时点", [
            step("supply", "查询", dict(ref_id="metric"), output("net", "预计可用", ref_id="metric", unit="EA")),
            step("check", "核对", prior("supply", "net", "可用量", unit="EA"), dict(ref_id="rule"),
                 output("verdict", "库存满足", ref_id="rule"))])
        body["references"] = [dict(ref_id=uid, position=position, target=ref, purpose=uid, usage="DETERMINISTIC")
                              for uid, position, ref in zip(("metric", "rule"), ("supply", "check"), refs)]

        def post(op, data):
            headers = {"Authorization": "Bearer " + session}
            if op != "check":
                headers["Idempotency-Key"] = "method-" + op
            res = client.post("/api/b3/workbench/methods/" + op, json=data, headers=headers)
            assert res.status_code == 200, (op, res.status_code, res.json().get("error"))
            return res.json()

        doc = post("save", confirm(body, lambda data: post("check", data)))
        assert not doc["issues"], doc["issues"]
        key = ProfessionalRef(AssetKind.B32_METHOD, doc["draft_id"])
        local.lookup_method = lambda: providers.assets.find_by_professional_ref(token, key)
        local.method = doc["draft_id"]
        assert not local.lookup_method()
        try:
            released = post("publish", dict(kind="B32_METHOD", draft_id=local.method, expected_draft_revision=1))
            local.method_asset = local.lookup_method()
            assert local.method_asset == released["base"]["asset_id"]
            print("method published", local.method_asset, flush=True)
            return self.consume(build(), local, released["base"], first["base"], rule)
        finally:
            asset = local.lookup_method()
            if asset:
                lifecycle = providers.method_workbench.lifecycle
                head = lifecycle.get_lifecycle(token, asset)
                if head and head.status.name == "EFFECTIVE":
                    lifecycle.deactivate(token, asset, expected_revision=head.revision, reason="P7-3 test complete")
                    assert lifecycle.get_lifecycle(token, asset).status.name == "INACTIVE"
                    print("method stopped", asset, flush=True)
