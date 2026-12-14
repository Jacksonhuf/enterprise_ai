"""DEV_ONLY. Two approved seed definitions, immutable local consents and owning services only."""

import argparse
from datetime import datetime, timedelta

from cognitive_platform.domains.a_assets import a123_mysql, a6_mysql
from cognitive_platform.domains.a_assets.a123_model import Responsibility
from cognitive_platform.domains.a_assets.a123_service import AssetService
from cognitive_platform.domains.a_assets.a123_sources import ProfessionalSources
from cognitive_platform.domains.a_assets.a4_model import ContextReference, ExactReference, KnowledgeQuery, View
from cognitive_platform.domains.a_assets.a4_search import SearchSources
from cognitive_platform.domains.a_assets.a4_service import A4Service
from cognitive_platform.domains.a_assets.a6_model import ProfessionalVersion
from cognitive_platform.domains.a_assets.a6_service import LifecycleService
from cognitive_platform.domains.a_assets.be11_professional import EffectiveVersions
from cognitive_platform.domains.a_assets.be13_professional import (
    AnalysisApprovals, B3Approval, FormalReferences, ReferenceReader, binding,
)
from cognitive_platform.domains.b_cognition import b3_model, b3_mysql
from cognitive_platform.domains.b_cognition.b1_search import B1Search
from cognitive_platform.domains.b_cognition.b3_service import B3Service
from cognitive_platform.domains.b_cognition.b32_model import B3Reference, ReferenceUse
from cognitive_platform.domains.b_cognition.b32_service import professional_scope
from cognitive_platform.domains.g_governance.access_control import AccessControl
from cognitive_platform.shared.errors import AuthorizationDenied

from . import local_02_daily as daily, local_02_metrics as mg
from .knowledge.payloads import b3_payload
from .local_02_accounts import METADATA, STORE
from .local_02_activation import ASSET, DIGEST, check_serial, grants, now, persist, read_record, sealed_bytes
from .local_02_dev import Connections
from .local_02_result import Local, checksum, insert, stamp
from .validation.checks import require


APPROVED = {
    "supply-risk": "5ae6f4ea973e85a3b88f30f4eeabfc25109ecf22f3514388a3cba84f286bef99",
    "follow-up": "712aa820ef8eab468a4ac0e8359262cf179664b8a8c29d55fc24b80fed1f8df9",
}


def candidates(data):
    seeds = data["knowledge/seeds"]
    entries = {item["id"]: item for item in seeds["assets"]}
    refs, values = {}, {}
    for name, expected in APPROVED.items():
        entry = entries[name]
        require(entry["version"] == "1.0.0" and entry["approval"] == "PENDING", "Seed changed")
        value = b3_payload(entry, mg.ap.candidate().b1, seeds["dependencies"], refs)
        if name == "follow-up":
            link = ReferenceUse(target=refs["supply-risk"], position="risks", mode="EXACT",
                                purpose="参考供应延期风险经验，不作为行动准入依据。", necessity="OPTIONAL")
            value = value.model_copy(update={"references": (*value.references, link)})
        kind = entry["category"]
        require(b3_model.fingerprint(kind, value) == expected, "Review revised definition")
        refs[name] = B3Reference(kind=kind, object_id=name, revision=1, digest=expected)
        values[name] = value
    return refs, values


class Channels(Connections):
    domains = {"b3": (METADATA, {"b3_version": ("SELECT",)})}


class Runner:
    def __init__(self, enroll, *, local=None):
        self.local = obj = local if local is not None else Local()
        self.auth, self.e = obj.auth, obj.e
        self.refs, self.values = candidates(obj.data)
        self.base = dict(identity=obj.base, b1=DIGEST, seeds=obj.manifest["files"]["knowledge/seeds.json"],
                         references=[stamp(r) for r in self.refs.values()])
        self.seals = {}
        self.catalog = dict(account="t04r1_b3", table="b3_version", operations=["read", "validate", "history"])
        if enroll:
            self.confirm("catalog", self.catalog, "仅核对上述两项版本、A1/A6、历史和引用。新建回环 t04r1_b3，"
                         "常态仅 SELECT b3_version。无业务写入或执行权。")
        self.check("catalog", self.catalog, short=enroll)
        self.db = mg.readonly_channels(obj.active, enroll, Channels, "05l-")
        self.access = AccessControl(self.auth, obj.policy)
        self.semantic = B1Search(obj.active.b1)
        self.targets = ReferenceReader(b1=obj.active.b1, semantic=self.semantic, b2=obj.b2, c1=None,
                                       b3_category=lambda kind: self.b3.for_kind(kind))
        self.b3 = self.service(self.db)
        self.assets = self.asset_service(obj.active.read)
        self.approvals = AnalysisApprovals(obj.active.approval, obj.b2, b3=self.b3, b3_reviews=self,
                                           formal=lambda e, use: self.formal.resolve(e, use))
        self.life = self.lifecycle(obj.active.read)
        self.versions = EffectiveVersions(self.assets, self.life, self.approvals)
        self.formal = FormalReferences(self.assets, self.versions, self.targets)
        for action in ("read", "validate", "history"):
            obj.policy.reads["b3." + action] = lambda: self.check("catalog", self.catalog)
            for ref in self.refs.values():
                self.allow(action, ref)
                self.auth.allow("a1.read", "a1.binding", binding(ref).scope())

    def path(self, stage):
        return STORE / f"05l-{self.auth.grant_id}-{stage}.dpapi"

    def confirm(self, stage, body, message):
        path = self.path(stage)
        require(not path.exists() and not path.with_suffix(".revoked").exists(), "Inspect prior decision")
        lines = "\n".join(name + "@1 " + value for name, value in APPROVED.items())
        daily.confirm("05L · " + stage, f"{message}\n{lines}\nfollow-up.risks → supply-risk 仅 OPTIONAL。\n"
                      f"至 {self.auth.expiry.isoformat()} UTC，可撤销，写操作窗口最多 30 分钟。\n"
                      f"SHA-256 {checksum([self.base, body])}")
        issued = now()
        require(self.auth.authenticate(self.e) is not None and not path.with_suffix(".revoked").exists(),
                "Authorization withdrawn")
        persist(path, dict(base=self.base, stage=stage, body=body, issued=issued.isoformat(),
                           expires=self.auth.expiry.isoformat()))
        self.check(stage, body, short=True)

    def record(self, stage):
        path = self.path(stage)
        require(not path.with_suffix(".revoked").exists() and self.auth.authenticate(self.e) is not None,
                "Local authorization unavailable")
        seal = sealed_bytes(path)
        if stage not in self.seals:
            self.seals[stage] = (seal, read_record(path))
        before, value = self.seals[stage]
        require(before == seal == sealed_bytes(path) and value["base"] == self.base and value["stage"] == stage
                and datetime.fromisoformat(value["issued"]) <= now() < datetime.fromisoformat(value["expires"])
                == self.auth.expiry, "Invalid scope")
        return value

    def check(self, stage, body, *, short=False):
        value = self.record(stage)
        require(value["body"] == body and (not short or now() < datetime.fromisoformat(value["issued"])
                + timedelta(minutes=30)), "Different or expired approval")
        return True

    def service(self, db):
        return B3Service(b3_mysql.MySQLRepository(lambda: db("b3")), access=self.access, references=self.targets)

    def asset_service(self, db):
        obj = self.local
        return AssetService(a123_mysql.MySQLRepository(lambda: db("a123")),
                            ProfessionalSources(b1=obj.active.b1, c1=None, a5=None, b3=self.b3),
                            directory=self.auth, **obj.providers)

    def lifecycle(self, db):
        return LifecycleService(a6_mysql.MySQLRepository(lambda: db("a6")), self.assets, self.approvals,
                                **self.local.providers)

    def allow(self, action, ref):
        args = ref.kind, ref.object_id
        self.auth.allow("b3." + action, "b3.knowledge", professional_scope(*args), professional_scope(*args, 1),
                        "b3/domain/" + self.values[ref.object_id].domain)

    def state(self, ref):
        asset = self.assets.find_by_professional_ref(self.e, binding(ref))
        if asset is None:
            return None, None
        scope = "a1/asset/" + asset
        self.auth.allow("a123.read", "a123.asset", scope)
        for action in ("read", "history"):
            self.auth.allow("a6." + action, "a6.lifecycle", scope)
        row = self.assets.get_asset(self.e, asset)
        history = self.life.history(self.e, asset, after_revision=0, limit=2)
        event = self.life.get_lifecycle(self.e, asset)
        require(row.snapshot.ref == binding(ref) and len(history) <= 1
                and event == (history[0] if history else None), "Conflicting binding or history")
        return asset, event

    def inventory(self):
        self.check("catalog", self.catalog)
        with self.db("b3") as conn, conn.cursor() as cursor:
            rows = mg.query(cursor, "SELECT kind,object_id,revision,digest FROM b3_version "
                            "WHERE object_id IN ('supply-risk','follow-up') ORDER BY object_id,revision LIMIT 3")
        require(set(rows) <= {(r.kind, r.object_id, 1, r.digest) for r in self.refs.values()}, "Check B3 conflicts")
        return {row[1] for row in rows}

    def inspect(self, *, complete=False):
        found = self.inventory()
        for name, ref in self.refs.items():
            asset, event = self.state(ref)
            require(name in found or asset is None, "Binding without candidate")
            if name in found:
                service = self.b3.for_kind(ref.kind)
                row = service.exact(self.e, name, 1, ref.digest)
                history, more = service.history(self.e, name)
                require(row.definition == self.values[name] and history == (row,) and not more, "Snapshot differs")
                require(service.validate(self.e, name, row.definition) == ref.digest, "Static check failed")
            print(name, name in found, asset, event.revision if event else None)
        require(not complete or found == set(self.refs), "Missing professional version")
        print("grants", sorted(grants(self.db, "b3")), sorted(grants(self.local.active.read, "a6")))
        return found

    def register(self):
        require(not self.inspect(), "Inspect existing candidates")
        body = dict(operation="b3.create", table="b3_version", temporary="INSERT")
        self.confirm("register", body, "仅经 B3Service 登记两项 DEMO 候选，临时 INSERT b3_version 后回收。")
        with self.local.policy.window(("b3.create",), lambda: self.check("register", body, short=True)):
            db = Channels(self.db.config, readonly=False)
            with insert(self.db, "b3", ("b3_version",)):
                writer = self.service(db)
                created = set()
                for name, ref in self.refs.items():
                    require(self.inventory() == created and self.state(ref) == (None, None), "Inventory changed")
                    self.allow("create", ref)
                    row = writer.for_kind(ref.kind).create(self.e, name, self.values[name])
                    require(row.revision == 1 and row.digest == ref.digest, "Unexpected revision")
                    created.add(name)
        self.inspect(complete=True)

    def review_body(self):
        return dict(role="B3_PROFESSIONAL", outcome="APPROVED", revision=1, purpose="knowledge-only",
                    definitions=APPROVED, approval="Windows CurrentUser + Application")

    def review(self):
        self.inspect(complete=True)
        require(all(self.state(ref) == (None, None) for ref in self.refs.values()), "Check existing A1")
        body = self.review_body()
        text = "\n".join(v.name + " · " + v.definition for v in self.values.values())
        self.confirm("review", body, "本人作为本机 B3 专业负责人，批准两份精确定义供知识阅读。"
                     "不授予行动执行权，不作业务准入。\n" + text)
        for ref in self.refs.values():
            print("approved", self.read(self.e, ref).evidence_ref)

    def read(self, evidence, reference):
        """AnalysisApprovals port. One immutable decision per exact reference, no B1/B2 substitution."""
        if evidence is not self.e or self.refs.get(reference.object_id) != reference:
            raise AuthorizationDenied()
        self.check("review", self.review_body())
        proof = checksum([self.record("review"), stamp(reference)])
        return B3Approval(reference, 1, "dev.b3." + proof)

    def proofs(self):
        self.inspect(complete=True)
        result = {}
        for name, ref in self.refs.items():
            key = ProfessionalVersion(binding(ref), "1")
            proof = self.approvals.read_approval(self.e, key)
            require(proof == (ref.digest, 1, self.read(self.e, ref).evidence_ref), "Review unavailable")
            self.approvals.validate_activation(self.e, key, ref.digest)
            result[name] = proof[2]
        return result

    def bind(self):
        body = dict(proofs=self.proofs(), owner=self.local.subject["reviewer"])
        require(all(self.state(r) == (None, None) for r in self.refs.values()), "Check prior registration")
        self.confirm("bind", body, "经 A1 登记两项精确资产并将本人绑定为本机 Owner。仅使用现有 A123 权限。")
        check_serial(self.local.active.instance)
        with self.local.policy.window(("a1.register", "a3.assign"), lambda: self.check("bind", body, short=True)):
            for name, ref in self.refs.items():
                identity = binding(ref)
                self.auth.allow("a1.register", "a1.binding", identity.scope())
                self.auth.allow("a3.assign", "a1.binding", identity.scope(), self.auth.owner.scope())
                require(self.state(ref) == (None, None) and self.read(self.e, ref).evidence_ref == body["proofs"][name],
                        "Registration changed")
                asset = self.asset_service(self.local.active.write).register_asset(
                    self.e, identity, responsibility=Responsibility(self.auth.owner))
                require(self.state(ref) == (asset, None), "Check A1 history")
                print(name, "registered", asset)

    def bindings(self):
        proofs = self.proofs()
        self.check("bind", dict(proofs=proofs, owner=self.local.subject["reviewer"]))
        assets = {}
        for name, ref in self.refs.items():
            asset, _ = self.state(ref)
            require(asset and self.assets.get_asset(self.e, asset).responsibility.owner == self.auth.owner,
                    "Binding differs")
            assets[name] = asset
        return dict(assets=assets, proofs=proofs)

    def activate(self):
        body = self.bindings()
        require(all(self.state(r)[1] is None for r in self.refs.values()), "Inspect existing events")
        self.confirm("activate", body, "A6 按审核摘要生效，修订 0 → 1。仅临时 INSERT 生命周期事件后回收。\n"
                     + str(body["assets"]))
        with self.local.policy.window(("a6.activate",), lambda: self.check("activate", body, short=True)):
            with insert(self.local.active.read, "a6", ("a6_asset_lifecycle_event",)):
                for name, ref in self.refs.items():
                    asset, key = body["assets"][name], ProfessionalVersion(binding(ref), "1")
                    self.auth.allow("a6.activate", "a6.lifecycle", "a1/asset/" + asset, self.approvals.scope(key))
                    require(self.state(ref) == (asset, None), "Recheck prior event")
                    self.lifecycle(self.local.active.write).activate(
                        self.e, asset, key, expected_revision=0, reason="05L " + body["proofs"][name])
                    print(name, "effective", self.versions.get(self.e, asset).lifecycle_revision)
        self.effective()

    def effective(self):
        body = self.bindings()
        self.check("activate", body)
        for name, ref in self.refs.items():
            asset, event = self.state(ref)
            version = self.versions.resolve(self.e, binding(ref))
            require(event.version == version and event.reason == "05L " + body["proofs"][name]
                    and version.review_revision == version.lifecycle_revision == 1
                    and version.digest == ref.digest and version.key.version == "1", "Unverified A6")
        return body

    def asset_ids(self, evidence, view):
        if evidence is not self.e or view is not View.CONSUMER or not self.check("context", self.context):
            raise AuthorizationDenied()
        return ASSET, *self.context["assets"].values()

    def prepare_context(self, *, issue=False):
        body = self.effective()
        assets = body["assets"]
        edges = [(key, ASSET) for key in assets.values()] + [(assets["follow-up"], assets["supply-risk"])]
        self.context = dict(body, edges=[list(edge) for edge in edges], model=ASSET)
        if issue:
            self.confirm("context", self.context, "A4 双身份只读发现、单根及多根，精确引用 ItemSupplier、"
                         "PurchaseOrder 和可选风险经验。无执行权。\n" + str(assets))
        self.check("context", self.context)
        scopes = ["a1/asset/" + asset for asset in self.asset_ids(self.e, View.CONSUMER)]
        actions = ("a4.context.summary", "a4.context.standard", "a4.projection.read", "a4.associations.read")
        for action in (*actions, "a4.discover"):
            self.local.policy.reads[action] = lambda: self.check("context", self.context)
        self.auth.allow("a4.discover", "a4.catalog", "a4/catalog/consumer", *scopes)
        for action in actions:
            self.auth.allow(action, "a4.asset", *scopes)
        for source, target in edges:
            self.auth.allow("a4.associations.read", "a4.asset", f"a4/link/{source}/PROFESSIONAL_REFERENCE/{target}")
        sources = SearchSources(b1=self.semantic, b2=None, b3=self.b3, effective_versions=self.versions,
                                access=self.access, formal=self.formal)
        return A4Service(self.assets, self.life, self.local.active.b1, self.approvals, access=self.access,
                         discovery_scope=self, b3=self.b3, identity_provider=self.auth, search_sources=sources,
                         formal_references=self.formal)

    def grant(self):
        self.prepare_context(issue=True)
        print("scope", checksum(self.context))

    def verify(self):
        service = self.prepare_context()
        page = service.discover(self.e)
        assets = self.context["assets"]
        require({i["asset_id"] for i in page["items"] if i["status"] == "EFFECTIVE"}
                == {ASSET, *assets.values()}, "Missing effective B3 candidates")
        print("discover", [(item["kind"], item["asset_id"]) for item in page["items"]])
        risk, action = (ContextReference(assets[name], ExactReference("1", digest, 1))
                        for name, digest in APPROVED.items())
        for root in (risk, action):
            result = service.read_context(self.e, root)
            edge, = result["relations"]
            require(len(result["contents"]) == 2 and edge["necessity"] == "REQUIRED" and edge["included"]
                    and edge["target"]["asset_id"] == ASSET and edge["target"]["exact_reference"]["digest"] == DIGEST
                    and result["dependency_coverage"] == "COVERED" and result["execution_readiness"] == "UNKNOWN",
                    "Mandatory dependencies not covered")
            print("single", root.asset_id, edge["target"]["exact_reference"]["iri"], result["limits"])
        for roots in ((action,), (action, risk)):
            result = service.get_context_bundle(self.e, KnowledgeQuery(roots, depth=2, include_optional=True))
            rows = {item["reference"]["asset_id"]: item for item in result["contents"]}
            optional, = [r for r in result["relations"] if r["necessity"] == "OPTIONAL"]
            require(len(result["contents"]) == 4 and len(result["relations"]) == 3 and optional["included"]
                    and optional["target"]["asset_id"] == risk.asset_id and optional["position"] == "risks"
                    and optional["source"]["asset_id"] == action.asset_id
                    and result["dependency_coverage"] == "COVERED" and result["execution_readiness"] == "UNKNOWN"
                    and rows[action.asset_id]["professional"]["definition"]["constraints"]
                    and rows[risk.asset_id]["professional"]["definition"]["insights"]
                    and ("PRIMARY" in rows[risk.asset_id]["roles"]) == (len(roots) == 2), "Incomplete B3 composition")
            print("joined", len(roots), result["limits"], result["projection"], result["dependency_coverage"],
                  result["execution_readiness"], checksum([result["contents"], result["relations"]]))
        for principal in (self.auth.user, self.auth.app):
            policy = self.auth.policy[principal]
            key = ("a4.associations.read", "a4.asset")
            original = policy[key]
            policy[key] = original - {f"a4/link/{action.asset_id}/PROFESSIONAL_REFERENCE/{ASSET}"}
            try:
                service.read_context(self.e, action)
            except AuthorizationDenied:
                pass
            else:
                raise AssertionError("Unauthorized reference")
            finally:
                policy[key] = original
        print("dual denials verified", checksum(self.context))
        for stage in ("catalog", "register", "review", "bind", "activate", "context"):
            print(stage, self.record(stage)["issued"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("enroll", "inspect", "register", "review", "bind", "activate", "effective", "grant", "verify"))
    parser.add_argument("--confirm-local-development", action="store_true", required=True)
    mode = parser.parse_args().mode
    with daily.serialized():
        runner = Runner(mode == "enroll")
        if mode == "enroll":
            runner.inspect()
        else:
            getattr(runner, mode)()


if __name__ == "__main__":
    main()
