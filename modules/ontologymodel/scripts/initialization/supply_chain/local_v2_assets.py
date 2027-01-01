"""T04 local publication with enrolled Windows identity and the existing domain accounts."""
import argparse
from datetime import datetime, timedelta
import json
from pathlib import Path
import sys
from types import SimpleNamespace

from cognitive_platform import abc_provider as abc
from cognitive_platform.domains.a_assets.a6_service import B1LifecycleAdapter, ReviewerAuthorization, ReviewDecision
from cognitive_platform.domains.a_assets.be11_professional import B2Approval
from cognitive_platform.domains.b_cognition.b2_reviews import ReviewGrant
from cognitive_platform.domains.b_cognition.term_reviews import MySQLTermReviews
from cognitive_platform.domains.c_resources.c2_model import Limits
from cognitive_platform.domains.g_governance.access_control import Grant
from cognitive_platform.shared.errors import AuthorizationDenied

from . import initialize as init, local_02_activation as ac, local_02_daily as daily, v2
from .local_02_dev import Connections, DevelopmentAuthority
from .local_v2 import INSTANCE, preflight
from .validation.checks import require


from uuid import uuid4

from cognitive_platform.domains.b_cognition import knowledge_drafts as kd, method_drafts as md, term_drafts as td
from cognitive_platform.domains.b_cognition.metric_drafts import MetricBase
from cognitive_platform.shared.security_context import CallMode, SecurityContext

from .knowledge.v2_forms import TERMS

STORE = Path(sys.prefix) / "t04-05a-r1"
PROOF = STORE / "p2-b1-1.3.0.dpapi"
DOMAIN = "supply-chain"
VERSION = ac.Version(ac.VERSION.model, "1.3.0")
KEY = ac.ProfessionalVersion(ac.REF, VERSION.version)
DIGEST = "0de51b2b82e1882ee44ef6cf4954d559ce7facea4f7f96803529f3006c99624d"
RELEASE = "t04-p2-" + DIGEST[:16]


def unavailable(*args, **kwargs):
    raise AuthorizationDenied()


class LocalHost(DevelopmentAuthority):
    model_asset = ac.ASSET
    receipt_dir = STORE

    def __init__(self, writing):
        preflight()
        sid, config = daily.enrollment(STORE)
        require(ac.fingerprint(config["uuid"]) == INSTANCE, "Different database")
        super().__init__(sid, ac.now() + timedelta(minutes=15),
                         lambda: any((STORE / f).exists() for f in ("revoked", "p2.revoked")))
        self.writing = writing
        self.instance = config["uuid"]
        self.roles = Connections(config, readonly=not writing)
        self.channels = {}
        self.ids = {ac.ASSET}
        self.actions = set()
        self.trace = []
        self.proof = None
        self.binding = dict(instance=INSTANCE, operator=ac.fingerprint(self.user.subject),
                            application=ac.fingerprint(self.app.subject), digest=DIGEST, version=VERSION.version)
        for action in ("read", "import") if writing else ("read",):
            self.allow("b1." + action, "b1.version", VERSION.scope())
        self.allow("b1.read", "b1.version", ac.VERSION.scope())
        self.allow("b1.read", "b1.model", VERSION.model.scope())
        self.allow("b1.list_versions", "b1.model", VERSION.model.scope())
        self.allow("a1.read", "a1.binding", ac.REF.scope())
        self.allow("a123.read", "a123.asset", ac.SCOPE)
        self.allow("a6.read", "a6.lifecycle", ac.SCOPE)
        self.allow("a6.history", "a6.lifecycle", ac.SCOPE)

    def connect(self, domain):
        if domain in ("b2", "b3", "a5", "c2"):
            if domain not in self.channels:
                prefix = {"b2": "05g-", "b3": "05l-", "a5": "05d-", "c2": "05e-"}[domain]
                entry = ac.read_record(STORE / (prefix + domain + ".dpapi"))
                require(entry["user"] == ac.account(domain) and entry["instance"] == INSTANCE, "Domain mismatch")

                class Channel(Connections):
                    domains = {domain: (ac.METADATA, {})}

                self.channels[domain] = Channel(dict(uuid=self.instance, passwords={
                    domain: dict(password=entry["password"], staged=False)}), readonly=not self.writing)
            return self.channels[domain](domain)
        return self.roles(domain)

    def verify(self, claim):
        if claim.key == KEY and claim.digest == DIGEST and self.authenticate(self.evidence):
            sealed = ac.sealed_bytes(PROOF)
            if self.proof is None:
                self.proof = sealed, json.loads(ac.protect(sealed, decrypt=True))
            require(self.proof[0] == sealed, "Review receipt changed")
            proof = self.proof[1]
            if (proof["binding"] == self.binding and proof["outcome"] == "APPROVED"
                    and proof["revision"] == claim.revision
                    and datetime.fromisoformat(proof["reviewed_at"]) == claim.reviewed_at):
                return ReviewerAuthorization(claim, ReviewDecision.ALLOW, RELEASE)
        return ReviewerAuthorization(claim, ReviewDecision.UNKNOWN)

    def model(self):
        evidence = self.evidence
        providers = dict(identity_provider=self, policy_provider=self)
        b1 = ac.B1Service(ac.b1_mysql.MySQLRepository(lambda: self.connect("b1")), **providers)
        assets = ac.AssetService(ac.a123_mysql.MySQLRepository(lambda: self.connect("a123")),
                                 ac.ProfessionalSources(b1=b1, c1=None, a5=None), **providers)
        reviews = B1LifecycleAdapter(b1, reviewer_verifier=self)
        lifecycle = ac.LifecycleService(ac.a6_mysql.MySQLRepository(lambda: self.connect("a6")), assets,
                                       reviews, **providers)
        current = lifecycle.get_lifecycle(evidence, ac.ASSET)
        require(current.version.key in (KEY, ac.KEY) and current.status == ac.LifecycleStatus.EFFECTIVE,
                "Unexpected active B1 version")
        print("model head", current.version.key.version, current.revision)
        if current.version.key != KEY:
            require(current.revision == 1 and current.version.digest == ac.DIGEST, "Unexpected B1 base")
            if not self.writing:
                return
            files, manifest, *_ = v2.compile_package()
            require(init.compare_output(v2.OUTPUT, files) and manifest["model"]["package_sha256"] == DIGEST,
                    "Wrong release")
            name = manifest["model"]["member"]
            member = ac.Member(name, files["ontology/" + name])
            require(b1.import_package(evidence, VERSION, (member,))["digest"] == DIGEST, "Import mismatch")
            record = b1.read_package(evidence, VERSION)
            require(record["digest"] == DIGEST and record["members"][0][1] == member.content, "Stored model differs")
            if not PROOF.exists():
                # record_review with expected_revision=0 verifies both original actors on a retry.
                require(len(record["reviews"]) <= 1, "Unexpected review history")
                original = ac.grants(self.roles, "b1")
                target = "cognitive_platform_metadata.b1_review"
                principal = "'t04r1_b1'@'127.0.0.1'"
                require(f"GRANT SELECT ON {target} TO t04r1_b1@127.0.0.1" in original, "Unexpected B1 access")
                ac.check_serial(self.instance)
                self.allow("b1.review", "b1.version", VERSION.scope())
                try:
                    ac.admin(f"GRANT INSERT ON {target} TO {principal}", "B1 temporary review grant")
                    receipt = b1.record_review(evidence, VERSION, "APPROVED", expected_revision=0, expected_digest=DIGEST)
                    ac.persist(PROOF, dict(binding=self.binding, **receipt))
                finally:
                    ac.admin(f"REVOKE INSERT ON {target} FROM {principal}", "B1 review cleanup")
                    require(ac.grants(self.roles, "b1") == original, "Check B1 grant cleanup")
            self.allow("a6.activate", "a6.lifecycle", ac.SCOPE, VERSION.scope())
            lifecycle.activate(evidence, ac.ASSET, KEY, expected_revision=1, expected_digest=DIGEST,
                               reason="供应链演示数据原位升级，启用四月和六月模型", request_id=DIGEST[:32])
        active = ac.EffectiveVersions(assets, lifecycle, reviews).resolve(evidence, ac.REF)
        self.b1 = b1
        self.lifecycle, self.reviews = lifecycle, reviews
        self.effective = ac.EffectiveVersions(assets, lifecycle, reviews)
        require(active.key == KEY and active.digest == DIGEST, "B1 not effective")
        print("B1 EFFECTIVE", VERSION.version, active.digest)

class WorkbenchHost(LocalHost):
    direct = False

    def authenticate(self, evidence):
        context = super().authenticate(evidence)
        if context and self.direct:
            return SecurityContext(CallMode.DIRECT, self.user, source="T04-P2-term")
        return context

    def grant(self, principal, request):
        grant = super().grant(principal, request)
        if grant:
            return grant
        if principal not in (self.user, self.app) or not self.authenticate(self.evidence):
            return None
        read = {"draft.read", "draft.reference", "draft.formal.read", "a123.read", "a1.read", "a6.read",
                "a6.history", "b2.list", "b2.read", "b2.check_conflicts", "b3.read", "b3.list", "b32.read", "b32.list",
                "a4.context.summary", "a4.context.standard", "a4.associations.read", "a4.projection.read"}
        write = {"draft.create", "draft.save", "draft.publish", "a1.register", "a3.assign", "a6.activate",
                 "b2.create", "b2.review", "b3.create", "b3.review", "b32.create", "b32.review"}
        if request.action not in read and not (self.writing and request.action in write):
            return None
        if request.action.startswith("draft.") and "tenant/" + DOMAIN not in request.scope:
            return None
        if any(s.startswith(("b2/domain/", "b3/domain/", "b32/domain/")) and not s.endswith("/" + DOMAIN)
               for s in request.scope):
            return None
        return Grant(principal, request.action, request.resource, request.scope)

    def grant_for(self, evidence, ref, purpose=None, scope=None):
        if not self.authenticate(evidence) or (ref.kind != "TERM" and not (
                ref.kind == "RULE" and purpose == "DEFINITION" and scope and self.writing)):
            raise AuthorizationDenied()
        now = ac.now()
        return ReviewGrant(reference=ref, reviewer=self.binding["operator"], client=self.binding["application"],
                           client_kind="application", scope=scope or ac.fingerprint(RELEASE + "/" + ref.digest),
                           issued=now, deadline=now + timedelta(minutes=3), expires=now + timedelta(days=365))

    def authorized(self, evidence, grant, decision=None):
        if decision is None:
            from cognitive_platform.domains.b_cognition.rule_drafts import RuleForm

            event = grant
            return bool(self.authenticate(evidence) and event.grant.reference.kind == "RULE"
                        and event.grant.client == self.binding["application"]
                        and event.grant.reviewer == self.binding["operator"]
                        and event.grant.client_kind == "application" and event.grant.reference.revision == 1
                        and RuleForm.model_validate(json.loads(event.form_json)["form"]) in self.reviewed)
        expected = self.grant_for(evidence, grant.reference)
        return (grant.reviewer == expected.reviewer and grant.client == expected.client
                and grant.client_kind == expected.client_kind and grant.scope == expected.scope
                and decision.evidence_ref == grant.reference.digest and decision.outcome == "APPROVED")

    def asset_ids(self, evidence, view):
        return tuple(sorted(self.ids)) if self.authenticate(evidence) else ()

    def verify_catalog(self, providers):
        self.allow("a4.discover", "a4.catalog", "a4/catalog/consumer",
                   *("a1/asset/" + uid for uid in self.ids))
        found, after = set(), None
        while True:
            page = providers.a4.discover(self.evidence, abc.DiscoverQuery(after=after, limit=10))
            ids = [row["asset_id"] for row in page["items"]]
            require(not found.intersection(ids) and len(set(ids)) == len(ids), "Repeated asset")
            found.update(ids)
            after = page["next_after"]
            if not after:
                break
        require(found == self.ids, "Incomplete A4 catalog")
        print("A4 discovered including B1", len(found), flush=True)

    def providers(self, *, rule_support=None):
        def b2():
            return self.connect("b2")

        owner = dict(identity_provider=self, policy_provider=self)
        deps = (b2, lambda _: DOMAIN, lambda *_: "供应链演示负责人", self.trace.append)
        terms = MySQLTermReviews(b2, authorized=self.authorized, approval=B2Approval, **owner)
        empty = SimpleNamespace(read=lambda *_: None, read_approval=lambda *_: None)
        closed = SimpleNamespace(read=unavailable, resource=unavailable, resolve=unavailable, verify=unavailable,
                                 record=unavailable)
        return abc.build_abc_providers(
            connections=abc.AbcConnections(lambda: self.connect("a123"), unavailable, unavailable,
                                           lambda: self.connect("a6"), lambda: self.connect("b1"), unavailable, unavailable),
            reviewer_verifier=self, responsibility_directory=self, b2=abc.B2Dependencies(b2, terms),
            rule_workbench=bool(rule_support), rule_authority=self if rule_support else None, rule_support=rule_support,
            b3=abc.B3Dependencies(lambda: self.connect("b3"), empty, empty),
            model_workbench=abc.ModelWorkbenchDependencies(*deps),
            term_workbench=abc.TermWorkbenchDependencies(*deps, grant_for=self.grant_for),
            knowledge_workbench=True, method_workbench=True, c2_limits=Limits(1, 1, 1024, 1, 1), discovery_scope=self,
            structure_reader=closed, resource_readiness=closed, deployment_resolver=closed,
            confirmation_authority=closed, scope_authority=closed, audit_port=closed, **owner)

    def publish_rules(self):
        from app import b2_execution
        from cognitive_platform.domains.b_cognition.rule_drafts import RuleForm, RuleSave
        from cognitive_platform.domains.b_cognition.metric_drafts import MetricQuery
        from cognitive_platform.domains.b_cognition.workbench_input import Publish
        from cognitive_platform.domains.a_assets.a4_model import ContextReference

        files = v2.compile_package()[0]
        require(init.compare_output(v2.OUTPUT, files), "Package changed")
        payload = json.loads(files["knowledge/rules.json"])
        self.reviewed = [RuleForm.model_validate(f) for f in payload.values()]
        p = self.providers(rule_support=b2_execution)
        wb, e = p.rule_workbench, self.evidence
        for code, form in zip(payload, self.reviewed, strict=True):
            require(not (issues := wb.check(e, form)["issues"]), str(issues))
            if self.writing:
                key = "p2-rule-" + code
                doc = wb.save(e, RuleSave.model_validate(payload[code]), key=key+"-save", rid=uuid4().hex)
                receipt = wb.publish(e, Publish(draft_id=doc["draft_id"],
                                     expected_draft_revision=doc["draft_revision"]), key=key+"-publish")
                base = receipt["base"]
            else:
                found = wb.search(e, MetricQuery(domain=DOMAIN, query=form.name))["items"]
                require(len(found) == 1, "Rule not found " + code)
                base = found[0]["base"]
            view = wb.read(e, MetricBase.model_validate(base))
            require(RuleForm.model_validate(view["form"]) == form and view["executable"], "Check " + code)
            self.ids.add(base["asset_id"])
            bundle = p.a4.get_context_bundle(e, abc.ContextQuery((ContextReference(base["asset_id"]),)))
            require(base["asset_id"] in str(bundle), "Missing rule")
            print(code, base["asset_id"], "EFFECTIVE", flush=True)
        self.verify_catalog(p)

    def publish(self):
        from cognitive_platform.domains.a_assets.a4_model import ContextReference

        files = v2.compile_package()[0]
        require(init.compare_output(v2.OUTPUT, files), "Package changed")
        payload = json.loads(files["knowledge/workbench.json"])
        p, e = self.providers(), self.evidence
        for code, form in payload.items():
            self.direct = code in TERMS
            method = code == "B32_METHOD"
            key = "p2-" + code
            if self.direct:
                wb, data = p.term_workbench, td.TermSave.model_validate(form)
            else:
                wb, api = (p.method_workbench, md) if method else (p.knowledge_workbench, kd)
                if method:
                    report = wb.check(e, api.Form.model_validate(form))
                    first = report["steps"][0]
                    require(not first["blocked"], "Invalid step")
                    form["content"]["steps"][1]["method"][1]["prior"]["signature"] = first["signature"]
                issues = wb.check(e, api.Form.model_validate(form))["issues"]
                require(not issues, f"{code}: {issues}")
                data = api.Save.model_validate(form)
            if self.writing:
                doc = wb.save(e, data, key=key + "-save", rid=uuid4().hex)
                require(not doc.get("issues") and not doc.get("conflicts"), "Unresolved draft " + code)
                args = dict(draft_id=doc["draft_id"], expected_draft_revision=doc["draft_revision"])
                body = td.TermPublish(**args) if self.direct else api.Release(kind=code, **args)
                receipt = wb.publish(e, body, key=key + "-publish")
                base = receipt["base"]
            else:
                if self.direct:
                    query = td.TermQuery(domain=DOMAIN, query=form["aliases"][0])
                else:
                    query = api.Query(domain=DOMAIN, query=form["name"], kind=code)
                matched = wb.search(e, query)["items"]
                require(len(matched) == 1, "Expected exactly one match " + code)
                base = matched[0]["base"]
            view = wb.read(e, (td.TermBase if self.direct else MetricBase).model_validate(base))
            if self.direct:
                require(view["aliases"] == form["aliases"] and view["definition"] == form["definition"], code)
            else:
                require(view["content"]["definition"] == form["content"]["definition"], code)
            self.ids.add(base["asset_id"])
            print(code, base["asset_id"], base["revision"], flush=True)
        self.direct = False
        for asset_id in sorted(self.ids - {self.model_asset}):
            result = p.a4.get_context_bundle(e, abc.ContextQuery((ContextReference(asset_id),)))
            require(asset_id in str(result), "A4 context missing")
        print("A4 readback", len(self.ids)-1)
        self.verify_catalog(p)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("inspect", "model", "publish", "verify", "rules", "verify-rules"))
    command = parser.parse_args().command
    host = WorkbenchHost(command in ("model", "publish", "rules"))
    host.model()
    if command in ("publish", "verify"):
        host.publish()
    if command in ("rules", "verify-rules"):
        host.publish_rules()
