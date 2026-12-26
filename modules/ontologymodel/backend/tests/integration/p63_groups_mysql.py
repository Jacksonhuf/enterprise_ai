"""DEV_ONLY cross-module count and child rule on an independently authorized FACTS slice."""

import json

from fastapi.testclient import TestClient

from backend.tests.integration.p62_rule_mysql import RuleOwner
from cognitive_platform.composition import compose_api
from cognitive_platform.domains.a_assets.a123_model import AssetKind, ProfessionalRef
from cognitive_platform.domains.b_cognition.metric_reviews import checksum
from cognitive_platform.domains.c_resources.rule_collections import digest
from cognitive_platform.domains.g_governance.access_control import Grant


class Owner(RuleOwner):
    child_asset = child = None

    def grant(self, principal, request):
        if (self.child and self.authenticate(self.operator.evidence)
                and principal in (self.operator.user, self.operator.app)):
            if ((request.action == "b2.read" and "b2/rule/" + self.child in request.scope)
                    or (request.action == "a1.read" and any(self.child in k for k in request.scope))
                    or (request.action in ("a123.read", "a6.read", "a6.deactivate")
                        and "a1/asset/" + self.child_asset in request.scope)):
                return Grant(principal, request.action, request.resource, request.scope)
        return super().grant(principal, request)

    def authorized(self, evidence, event):
        ref = event.grant.reference
        if ref.kind != "RULE":
            return super().authorized(evidence, event)
        body = json.loads(event.form_json)
        return bool(self.authenticate(evidence) and ref.revision == 1 and ref.object_id in self.allowed
                    and event.grant.reviewer == checksum(self.operator.user.subject)
                    and event.grant.client == checksum(self.operator.app.subject)
                    and event.grant.expires == self.operator.expiry
                    and body["form"]["name"] == self.allowed[ref.object_id])


class Verification:
    owner = Owner

    def __init__(self, support, execute):
        self.support, self.execute, self.rows = support, execute, self

    def project(self, pairs):
        return [dict(key={"inventory_id": k}, values={self.field: v}) for k, v in sorted(pairs)]

    def plan(self, evidence, form, deps):
        assert self.local.authenticate(evidence) and self.local.current(evidence, self.local.proof)
        assert form.name == self.local.run + "-count" and form.groups[0].test.left.field.iri == self.field
        rows = self.project((key, self.local.row("on_hand", key, v).value)
                            for key, v in self.local.groups["on_hand"].items())
        return dict(source_ref=self.local.proof.config_digest, snapshot=self.local.proof.snapshot,
                    context=digest(self.local.requested.model_dump(mode="json")), content=digest(rows),
                    count=len(rows), keys={form.subject.iri: ["inventory_id"]}, parameters={})

    def read(self, evidence, binding, call_id):
        assert binding["source_ref"] == self.local.proof.config_digest
        request = self.request.model_copy(update={"call_id": call_id})
        verified = self.providers.c2_facts(evidence, request)
        part, = (c for c in verified.collections if c.name == "on_hand")
        rows = self.project((dict(r.key)["inventory_id"], r.value) for r in part.rows)
        return dict(rows=rows, evidence_ref=verified.evidence_ref, complete=True,
                    binding_digest=digest(binding), call_id=call_id)

    def verify(self, build, local, http, session, metric, first):
        self.local = local
        local.allowed = {}
        auth = local.operator
        self.providers = build()
        self.request = self.providers.metric_workbench.fact_task(auth.evidence, first["base"], "prepare")["request"]
        field = metric["source"]["expression"]["left"]["left"]["field"]["field"]
        self.field = field["iri"]
        keys = []

        def submit(form):
            with TestClient(compose_api(self.providers, http)) as client:
                def post(path, data):
                    headers = {"Authorization": "Bearer " + session, "Idempotency-Key": path + form["name"]}
                    response = client.post("/api/b2/workbench/rules/" + path, json=data, headers=headers)
                    body = response.json()
                    assert response.status_code == 200, (path, response.status_code, body.get("error"))
                    return body

                doc = post("save", form)
                assert not doc["issues"], doc["issues"]
                local.rule, local.rule_asset = doc["draft_id"], None
                local.allowed[local.rule] = form["name"]
                key = ProfessionalRef(AssetKind.B2_RULE, local.rule)
                keys.append(key)
                local.lookup_rule = lambda: self.providers.assets.find_by_professional_ref(auth.evidence, key)
                assert local.lookup_rule() is None
                published = post("publish", dict(draft_id=local.rule, expected_draft_revision=1))
                local.rule_asset = local.lookup_rule()
                assert local.rule_asset == published["base"]["asset_id"]
                for action in ("summary", "standard", "execution_context"):
                    auth.allow("a4.context." + action, "a4.asset", "a1/asset/" + local.rule_asset)
                auth.allow("execute", "asset", "a1/asset/" + local.rule_asset)
                print("published", form["name"], local.rule_asset, flush=True)
                return published

        base = dict(kind="B2_RULE", domain=metric["domain"], subject=metric["subject"], constraint="HARD",
                    combination=dict(op="GROUP", id="C1"))
        test = dict(op="GE", left=dict(source="FIELD", field=field, quantifier="ANY"),
                    right=dict(source="VALUE", datatype="decimal", scale=4, value="60.0000"))
        try:
            child = submit(dict(base, name=local.run+"-count",
                                groups=[dict(id="C1", mode="COUNT", count=1, count_op="EQ", test=test)]))
            local.child, local.child_asset = local.rule, local.rule_asset
            use = dict(op="RULE", expected="SATISFIED", reference=dict(kind="RULE", object_id=local.child,
                       revision=1, digest=child["base"]["digest"]))
            parent = submit(dict(base, name=local.run+"-parent", groups=[dict(id="C1", test=use)]))
            self.providers = build()
            result = self.execute(self.providers, local, parent["base"], {}, capability="BASIC_RULE", expected="SATISFIED")
            assert result["child"] == "SATISFIED"
            return dict(child=child["base"], parent=parent["base"], judgment=result)
        finally:
            life = self.providers.resolve_effective.__self__
            for key in reversed(keys):
                asset = self.providers.assets.find_by_professional_ref(auth.evidence, key)
                if asset:
                    head = life.get_lifecycle(auth.evidence, asset)
                    if head and head.status.name == "EFFECTIVE":
                        life.deactivate(auth.evidence, asset, expected_revision=head.revision, reason="P6-3 complete")
                        assert life.get_lifecycle(auth.evidence, asset).status.name == "INACTIVE"
                        print("stopped", asset, flush=True)
