"""Explicit local P6-2 verification. Run only inside the isolated P5-3 mapping lifetime."""

from datetime import UTC, datetime, timedelta
import json

from fastapi.testclient import TestClient

from backend.tests.integration.p53_fact_mysql import Owner
from cognitive_platform.composition import compose_api
from cognitive_platform.domains.a_assets.a123_model import AssetKind, ProfessionalRef
from cognitive_platform.domains.b_cognition.b2_reviews import ReviewGrant
from cognitive_platform.domains.b_cognition.metric_reviews import checksum
from cognitive_platform.domains.g_governance.access_control import Grant


class RuleOwner(Owner):
    rule = rule_asset = None

    def grant(self, principal, request):
        if (self.rule and principal in (self.operator.user, self.operator.app)
                and self.authenticate(self.operator.evidence)):
            action, scope = request.action, request.scope
            if action.startswith("b2.") and any(k.startswith("b2/rule/") for k in scope):
                if (action in ("b2.read", "b2.review", "b2.create", "b2.edit")
                        and all(k.split("/")[2] == self.rule for k in scope if k.startswith("b2/rule/"))):
                    return Grant(principal, action, request.resource, scope)
                return None
            if action in ("a1.read", "a1.register", "a3.assign") and any(self.rule in k for k in scope):
                return Grant(principal, action, request.resource, scope)
            if action in ("a123.read", "a6.read", "a6.history", "a6.activate", "a6.deactivate"):
                if not self.rule_asset and getattr(self, "lookup_rule", None):
                    self.rule_asset = self.lookup_rule()
                if self.rule_asset and "a1/asset/" + self.rule_asset in scope:
                    return Grant(principal, action, request.resource, scope)
        return super().grant(principal, request)

    def grant_for(self, evidence, ref, purpose, scope):
        if ref.kind != "RULE":
            return super().grant_for(evidence, ref, purpose, scope)
        assert self.authenticate(evidence) and ref.object_id == self.rule and ref.revision in (1, 2)
        assert purpose == "DEFINITION"
        now = datetime.now(UTC)
        return ReviewGrant(reference=ref, reviewer=checksum(self.operator.user.subject),
                           client=checksum(self.operator.app.subject), client_kind="application", scope=scope,
                           issued=now, deadline=now + timedelta(seconds=90), expires=self.operator.expiry)

    def authorized(self, evidence, event):
        if event.grant.reference.kind != "RULE":
            return super().authorized(evidence, event)
        body = json.loads(event.form_json)
        ref = event.grant.reference
        return bool(self.authenticate(evidence) and ref.object_id == self.rule and ref.revision in (1, 2)
                    and event.grant.reviewer == checksum(self.operator.user.subject)
                    and event.grant.client == checksum(self.operator.app.subject)
                    and event.grant.expires == self.operator.expiry and body["form"]["name"] == self.run + "-rule"
                    and body["metrics"][self.uid]["base"]["asset_id"] == self.asset
                    and body["form"]["groups"][0]["test"]["op"] == {1: "GE", 2: "GT"}[ref.revision])


class Verification:
    owner = RuleOwner

    def __init__(self, support, execute):
        self.support, self.execute = support, execute

    def verify(self, build, local, http, session, metric, first):
        auth = local.operator
        ref = dict(kind="METRIC", object_id=first["object_id"], revision=1, digest=first["base"]["digest"])
        form = dict(kind="B2_RULE", name=local.run + "-rule", domain=metric["domain"], subject=metric["subject"],
                    constraint="HARD", definition="比较已审核切片的供给量与本次需求数量",
                    inputs=[dict(name="quantity", datatype="decimal", scale=4, unit="EA", purpose="需求数量")],
                    groups=[dict(id="C1", test=dict(op="GE", left=dict(source="METRIC", reference=ref),
                                                    right=dict(source="INPUT", name="quantity")))],
                    combination=dict(op="GROUP", id="C1"))

        def post(route, data, key=None, status=200):
            headers = {"Authorization": "Bearer " + session}
            if key:
                headers["Idempotency-Key"] = key
            response = client.post("/api/b2/workbench/rules/" + route, json=data, headers=headers)
            body = response.json()
            assert response.status_code == status, (route, response.status_code, body.get("error"))
            return body

        def publish(doc, key):
            body = dict(draft_id=doc["draft_id"], expected_draft_revision=doc["draft_revision"])
            result = post("publish", body, key)
            assert post("publish", body, key) == result
            return result["base"]

        def execute(base, quantity, expected):
            inputs = dict(quantity=f"{quantity}.0000")
            result = self.execute(providers, local, base, inputs, capability="BASIC_RULE", expected=expected)
            print("rule", base["revision"], quantity, result["outcome"], result["evidence_id"], flush=True)
            return result

        providers = build()
        try:
            with TestClient(compose_api(providers, http)) as client:
                draft = post("save", form, "rule-save")
                assert not draft["issues"], draft["issues"]
                local.rule = draft["draft_id"]
                key = ProfessionalRef(AssetKind.B2_RULE, local.rule)
                local.lookup_rule = lambda: providers.assets.find_by_professional_ref(auth.evidence, key)
                assert not local.lookup_rule()
                v1 = publish(draft, "rule-publish")
                local.rule_asset = local.lookup_rule()
                assert local.rule_asset == v1["asset_id"]
                print("rule published", local.rule, v1["asset_id"], flush=True)
            for action in ("summary", "standard", "execution_context"):
                auth.allow("a4.context." + action, "a4.asset", "a1/asset/" + v1["asset_id"])
            auth.allow("execute", "asset", "a1/asset/" + v1["asset_id"])
            providers = build()
            with TestClient(compose_api(providers, http)) as client:
                view = post("read", v1)
                assert view["metrics"][local.uid]["base"] == first["base"] and view["executable"]
                if hasattr(self, "check_method"):
                    return self.check_method(build, local, client, session, first, v1)
                runs = [execute(v1, 180, "UNSATISFIED"), execute(v1, 160, "SATISFIED"),
                        execute(v1, 150, "SATISFIED")]
                edit = view["form"]
                edit["groups"][0]["test"]["op"] = "GT"
                next_doc = post("save", dict(edit, base=v1), "rule-edit")
                assert post("read", v1)["executable"]
                v2 = publish(next_doc, "rule-publish-2")
            providers = build()
            with TestClient(compose_api(providers, http)) as client:
                assert post("read", v2)["original"]["expression"]["decision"][0]["operator"] == "GT"
                post("read", v1, status=409)
                history = post("versions", dict(asset_id=v2["asset_id"]))
                assert [v["display_status"] for v in history["items"]] == ["INACTIVE", "EFFECTIVE"]
                runs.append(execute(v2, 160, "UNSATISFIED"))
                return dict(rule=local.rule, first=v1, second=v2, runs=runs)
        finally:
            if getattr(local, "lookup_rule", None):
                local.rule_asset = local.lookup_rule()
                if local.rule_asset:
                    lifecycle = providers.resolve_effective.__self__
                    head = lifecycle.get_lifecycle(auth.evidence, local.rule_asset)
                    if head and head.status.name == "EFFECTIVE":
                        lifecycle.deactivate(auth.evidence, local.rule_asset, expected_revision=head.revision,
                                             reason="P6-2 verification complete")
                        assert lifecycle.get_lifecycle(auth.evidence, local.rule_asset).status.name != "EFFECTIVE"
                        print("test rule stopped", local.rule_asset, flush=True)
