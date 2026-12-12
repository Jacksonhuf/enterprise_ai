"""05M local composition. No execution of the professional definitions."""

import argparse
from contextlib import contextmanager
from datetime import datetime
import json

from cognitive_platform.domains.a_assets.be13_professional import MethodApproval
from cognitive_platform.domains.b_cognition import b2_model as b
from cognitive_platform.domains.b_cognition.b2_rules import validate_rule

from . import local_02_knowledge as k, local_02_metrics as mg, local_02_result as r
from .knowledge.payloads import b2_payload, b3_payload
from .local_02_activation import check_serial, grants, now, persist, read_record, sealed_bytes
from .validation.checks import require


STOCK = "t04-stock-facts"
TABLES = ("inventory", "inventory_inbound")
BATCH = "t04-sc-20260601-v1"
REVISE = ("projected-availability", "alt-equivalent", "cr03")
NEW = ("bom-demand", "shortfall", "bom-validity", "stock-sufficient")
KNOWLEDGE = ("root-cause", "select-alternative", "readiness-method")
READ = dict(batch=BATCH, mapping=STOCK, tables=list(TABLES), graph=["SO-001", "BL-02", "ALT-01",
            "M005", "QUAL-01", "CERT-01", "CT-01", "CV-01"], items=["M002", "M005"], plant="P-N",
            observation="2026-06-01T00:00:00Z", demand="2026-06-10", unit="EA")


def definitions(data, values):
    entries = {i["id"]: i for i in data["knowledge/seeds"]["assets"]}
    anchor = mg.ap.candidate().b1
    prior = mg.rule_candidates(data, values)
    refs, bodies = k.candidates(data)
    for name in ("projected-availability", "alt-equivalent", *NEW, "cert-validity", "contract-allows", "cr03"):
        value = prior.get(name) or b2_payload(entries[name], anchor)
        if value.kind == "METRIC":
            op, operands = {
                "projected-availability": ("SUM_DIFFERENCE_PLUS_SUM", ("on_hand", "reserved", "inbound")),
                "alt-equivalent": ("CONVERT_NET", ("net", "ratio")),
                "bom-demand": ("SUM_PATH_PRODUCTS", ("quantity", "usage", "loss")),
                "shortfall": ("POSITIVE_DIFFERENCE", ("demand", "available")),
            }[name]
            calc = b.QuantityCalculation(operation=op, operands=operands, scale=4)
            value = value.model_copy(update={"calculation": calc})
        elif name in NEW:
            units = dict(datatype="decimal", scale=4, unit="EA")
            keys = ("item", "plant", "at")
            inputs = tuple(b.RuleInput(name=n, datatype="date" if n == "at" else "string") for n in keys)

            def flag(label):
                return b.Comparison(name=label, left=b.RuleFact(name=label, datatype="boolean", scope_inputs=keys),
                                    operator="EQ", right=b.RuleLiteral(datatype="boolean", value=True))

            if name == "stock-sufficient":
                inputs += (b.RuleInput(name="demand", **units),)
                applies = flag("complete-authorized-evidence")
                test = b.Comparison(name="sufficient", operator="GE", right=b.Parameter(name="demand"),
                                    left=b.RuleMetric(reference=refs["projected-availability"], scope_inputs=keys, **units))
            else:
                applies = flag("production-in-scope")
                test = b.Comparison(name="unique", operator="EQ", right=b.RuleLiteral(datatype="integer", value=1),
                                    left=b.RuleFact(name="released-count-half-open", datatype="integer", scope_inputs=keys))
            expr = b.EvidenceRule(schema_version=2, constraint="HARD", inputs=inputs, subject=value.references[0],
                                  applies=(applies,), decision=(test,))
            value = value.model_copy(update={"expression": expr})
        elif name == "cr03":
            expr = value.expression
            nodes = tuple(n.model_copy(update={"left": n.left.model_copy(update={"reference": refs["alt-equivalent"]})})
                          if n.name == "enough" else n for n in expr.decision)
            value = value.model_copy(update={"expression": expr.model_copy(update={"decision": nodes})})
        bodies[name] = type(value).model_validate(value)
        refs[name] = mg.reference(name, value).model_copy(update={"revision": 2 if name in REVISE else 1})
    for name in KNOWLEDGE:
        entry = entries[name]
        value = b3_payload(entry, anchor, data["knowledge/seeds"]["dependencies"], refs)
        if name == "select-alternative":
            edge = k.ReferenceUse(target=refs["cr03"], position="asset", necessity="REQUIRED", mode="EXACT",
                                  purpose="四项硬约束获证后才比较方案，未知不准入。")
            value = value.model_copy(update={"references": (*value.references, edge)})
        kind = entry["category"]
        bodies[name] = type(value).model_validate(value)
        refs[name] = k.B3Reference(kind=kind, object_id=name, revision=1, digest=k.b3_model.fingerprint(kind, value))
    return prior, refs, bodies


class Consent(r.Local):
    def file(self, name):
        return r.STORE / f"05m-{self.auth.grant_id}-{name}.dpapi"

    def record(self, name):
        file = self.file(name)
        require(not file.with_suffix(".revoked").exists(), "Withdrawn confirmation")
        seal = sealed_bytes(file)
        if name not in self.seals:
            self.seals[name] = (seal, read_record(file))
        prior, value = self.seals[name]
        require(prior == seal == sealed_bytes(file), "Confirmation changed")
        return value

    def confirm(self, name, body, message):
        file = self.file(name)
        require(not file.exists() and not file.with_suffix(".revoked").exists(), "Inspect prior decision")
        k.daily.confirm("05M · " + name, message + "\n" + r.checksum(body)
                        + "\n本机限定，操作窗口30分钟。截止 " + self.auth.expiry.isoformat())
        issued = now()
        require(self.auth.authenticate(self.e) is not None, "Expired session")
        persist(file, dict(base=self.base, body=body, issued=issued.isoformat(),
                           deadline=min(issued + r.timedelta(minutes=30), self.auth.expiry).isoformat(),
                           expires=self.auth.expiry.isoformat()))
        self.accepted(name, body, writing=True)
        return self.record(name)

    def consent(self, name, body, message):
        if not self.file(name).exists():
            self.confirm(name, body, message)
        return self.accepted(name, body, writing=True)


def summary(refs):
    return "\n".join(f"{n}@{v.revision} {v.digest}" for n, v in refs.items())


class Supply:
    def __init__(self, enroll=False, *, local=None):
        self.old = k.Runner(False, local=local if local is not None else Consent())
        self.obj = obj = self.old.local
        self.e, self.auth = obj.e, obj.auth
        _, data, values = mg.inputs()
        self.prior, self.refs, self.values = definitions(data, values)
        self.b2refs = {n: v for n, v in self.refs.items() if isinstance(v, b.B2Reference)}
        self.new = {n: self.refs[n] for n in KNOWLEDGE}
        self.scope = dict(READ, seeds=obj.manifest["files"]["knowledge/seeds.json"],
                          refs=[r.stamp(v) for v in self.refs.values()])
        if enroll:
            obj.consent("scope", self.scope, "仅授权下列知识查重、校验、历史读回及原双身份独立来源核实。\n"
                        + summary({**self.b2refs, **self.new}) + "\n" + str(READ) + "\n无登记、发布、生效、执行。")
        self.live()
        for op in ("b2.read", "b3.read", "b3.validate", "b3.history", "b32.read", "b32.history", "b32.validate"):
            obj.policy.reads[op] = self.live
        for name, ref in self.refs.items():
            self.auth.allow("a1.read", "a1.binding", k.binding(ref).scope())
            if name in self.b2refs:
                key = ref.key().scope()
                self.auth.allow("b2.read", "b2.definition", key, key + "/version/1",
                                key + "/version/" + str(ref.revision), "b2/domain/" + self.values[name].domain)
            elif name in self.new:
                self.old.values[name] = self.values[name]
                for op in ("read", "history", "validate"):
                    self.allow(op, ref)
        self.b2 = mg.service(obj.active, obj.db, self.old)
        self.old.targets = k.ReferenceReader(b1=obj.active.b1, semantic=self.old.semantic, b2=self.b2, c1=None,
                                             b3_category=lambda kind: self.b3.for_kind(kind))
        self.b3 = self.old.service(self.old.db)

    def allow(self, op, ref):
        if ref.kind == "B3.2":
            self.auth.allow("b32." + op, "b32.method", k.professional_scope(ref.kind, ref.object_id),
                            k.professional_scope(ref.kind, ref.object_id, 1), "b32/domain/" + self.values[ref.object_id].domain)
        else:
            self.old.allow(op, ref)

    def live(self):
        return self.obj.accepted("scope", self.scope)

    def inspect(self):
        self.old.effective()
        with self.obj.db("b2") as conn, conn.cursor() as cur:
            rows = mg.query(cur, "SELECT kind,object_id,current_revision FROM b2_object WHERE kind IN ('METRIC','RULE') LIMIT 12")
        current = {i[1]: (i[0], i[2]) for i in rows}
        require(self.prior.keys() <= current.keys() <= self.prior.keys() | set(NEW), "Unexpected B2 inventory")
        for name, ref in self.b2refs.items():
            if name in self.prior:
                require(self.b2.get(self.e, ref.key(), revision=1).digest == b.fingerprint(self.prior[name]), "Old version differs")
            if name in current:
                row = self.b2.get(self.e, ref.key())
                require((row.key.kind, row.revision) == current[name] and
                        (row.digest == ref.digest and row.revision == ref.revision or name in REVISE and row.revision == 1),
                        "Unexpected revision")
            print(name, current.get(name), self.old.state(ref)[0])
        with self.old.db("b3") as conn, conn.cursor() as cur:
            rows = mg.query(cur, "SELECT kind,object_id,revision,digest FROM b3_version WHERE object_id IN (%s,%s,%s)",
                            KNOWLEDGE)
        require(set(rows) <= {(v.kind, n, 1, v.digest) for n, v in self.new.items()}, "B3 conflict")
        self.present = {row[1] for row in rows}
        for name, ref in self.new.items():
            if name in self.present:
                self.b3.for_kind(ref.kind).exact(self.e, name, 1, ref.digest)
            print(name, name in self.present, self.old.state(ref)[0])
        self.live()
        return current

    def validate(self):
        for n, ref in self.b2refs.items():
            value = self.values[n]
            lookup = lambda term: self.old.semantic.unit(self.e, term)
            if ref.kind == "RULE":
                validate_rule(value, lookup, lambda dep: b.Snapshot(dep.key(), dep.revision, dep.digest,
                                                                    self.values[dep.object_id]))
            else:
                for term in value.references:
                    lookup(term)
        print(summary({**self.b2refs, **self.new}))

    @contextmanager
    def writer(self, missing):
        obj = self.obj
        db = obj.db
        original = grants(db, "b2")
        user = f"{mg.account('b2')}@{mg.HOST}"
        principal = f"'{mg.account('b2')}'@'{mg.HOST}'"
        require(original == {f"GRANT USAGE ON *.* TO {user}",
                             *(f"GRANT SELECT ON {mg.METADATA}.{t} TO {user}" for t in mg.TABLES)}, "Unexpected grants")
        rights = {t: ["INSERT"] for t in mg.TABLES}
        if any(n in REVISE for n in missing):
            rights["b2_object"].extend(("UPDATE (domain_key)", "UPDATE (current_revision)"))
        else:
            rights["b2_object"].append("UPDATE (object_id)")
        body = dict(refs=[r.stamp(v) for v in missing.values()], rights=rights)
        obj.consent("b2-write", body, "仅 B2 专业服务登记或追加下列候选，保留旧版，无审核生效。\n" + summary(missing)
                    + "\n临时授权，分项回收。\n" + str(rights))
        attempted = []
        check_serial(obj.active.instance)
        print("before", sorted(original), flush=True)
        try:
            for table, permissions in rights.items():
                for permission in permissions:
                    attempted.append((table, permission))
                    mg.admin(f"GRANT {permission} ON {mg.METADATA}.{table} TO {principal}", "05M temporary")
            fresh = grants(db, "b2")
            print("temporary", sorted(fresh), flush=True)
            cols = sorted(p[8:-1] for p in rights["b2_object"][1:])
            normalized = {line.replace("UPDATE (domain_key, current_revision)", "UPDATE (current_revision, domain_key)")
                          for line in fresh}
            require(normalized == {f"GRANT USAGE ON *.* TO {user}",
                              f"GRANT SELECT, INSERT ON {mg.METADATA}.b2_version TO {user}",
                              f"GRANT SELECT, INSERT, UPDATE ({', '.join(cols)}) ON {mg.METADATA}.b2_object TO {user}"},
                    "Unexpected temporary grants")
            with obj.policy.window(("b2.create", "b2.edit"),
                                   lambda: self.live() and obj.accepted("b2-write", body, writing=True)):
                for n, ref in missing.items():
                    self.auth.allow("b2.edit" if n in REVISE else "b2.create", "b2.definition", ref.key().scope(),
                                    "b2/domain/" + self.values[n].domain)
                yield mg.service(obj.active, mg.Channels(db.config, readonly=False), self.old)
        finally:
            errors = []
            for table, permission in reversed(attempted):
                try:
                    mg.admin(f"REVOKE {permission} ON {mg.METADATA}.{table} FROM {principal}", "05M restore")
                except Exception:
                    errors.append((table, permission))
            restored = grants(db, "b2")
            print("restored", sorted(restored), "errors", errors, flush=True)
            require(restored == original and not errors, "Check actual permissions")
            mg.verify_connection(db, "b2", "")

    def register(self):
        current = self.inspect()
        self.validate()
        missing = {n: v for n, v in self.b2refs.items() if current.get(n) != (v.kind, v.revision)}
        require(missing and all(self.old.state(v) == (None, None) for v in missing.values()), "Check bindings")
        with self.writer(missing) as writer:
            for n, ref in missing.items():
                check_serial(self.obj.active.instance)
                require(self.old.state(ref) == (None, None), "Binding changed")
                args = self.e, ref.key(), self.values[n]
                row = writer.edit(*args, expected_revision=1) if n in REVISE else writer.create(*args)
                require((row.digest, row.revision) == (ref.digest, ref.revision) and self.b2.get(self.e, ref.key()) == row,
                        "Reconcile history")
                print("stored", n, ref.revision, ref.digest, flush=True)
        self.inspect()

    def prepare_b3(self):
        current = self.inspect()
        require(all(current[n] == (v.kind, v.revision) for n, v in self.b2refs.items()), "Incomplete B2")
        for n, v in self.b2refs.items():
            if v.kind == "RULE":
                self.b2.rule_contract(self.e, v)
        missing = {n: ref for n, ref in self.new.items() if n not in self.present}
        if not missing:
            return
        body = [r.stamp(v) for v in missing.values()]
        self.obj.consent("b3-write", body, "仅通过 B3Service 写候选，临时 b3_version INSERT。\n"
                         + summary(missing) + "\n决策 asset REQUIRED → cr03@2，方法保留种子全部原位置。")
        with self.obj.policy.window(("b3.create", "b32.create"), lambda: self.live() and self.obj.accepted("b3-write", body, writing=True)):
            with r.insert(self.old.db, "b3", ("b3_version",)):
                writer = self.old.service(k.Channels(self.old.db.config, readonly=False))
                for name, ref in missing.items():
                    check_serial(self.obj.active.instance)
                    require(self.old.state(ref) == (None, None), "A1 changed")
                    self.allow("create", ref)
                    row = writer.for_kind(ref.kind).create(self.e, name, self.values[name])
                    require(row.revision == 1 and row.digest == ref.digest, "Check B3 history")
                    print("stored", name, ref.digest, flush=True)

    def grant(self, ref):
        require(self.b2refs.get(ref.object_id) == ref, "Different B2")
        stage = "review-" + ref.kind.lower()
        body = [r.stamp(v) for v in self.b2refs.values() if v.kind == ref.kind]
        self.obj.accepted(stage, body)
        consent = self.obj.record(stage)
        return r.ReviewGrant(reference=ref, scope=r.checksum(body), **self.obj.subject,
                             **{n: datetime.fromisoformat(consent[n]) for n in ("issued", "deadline", "expires")})

    def authorized(self, e, grant, decision):
        return (self.live() and e is self.e and self.grant(grant.reference) == grant and decision.revision == 1
                and decision.evidence_ref == "dev.review." + b.fingerprint(grant)[:48])

    def latest(self, e, ref):
        require(e is self.e, "Invalid caller")
        data = self.obj.record("proof-" + ref.object_id)
        return self.grant(ref), r.ReviewDecision.model_validate_json(json.dumps(data["decision"])), data["head"]

    def commit(self, e, grant, decision):
        dest = self.obj.file("proof-" + grant.reference.object_id)
        require(self.authorized(e, grant, decision) and not dest.exists() and now() < grant.deadline, "Check history")
        persist(dest, dict(decision=r.stamp(decision), head=b.fingerprint(decision)))

    def read(self, e, ref, revision=None, digest=None):
        if revision is not None:
            reference = k.B3Reference(kind="B3.2", object_id=ref, revision=revision, digest=digest)
            proof = self.read(e, reference)
            return MethodApproval(ref, revision, digest, 1, proof.evidence_ref)
        if ref.object_id in k.APPROVED:
            return self.old.read(e, ref)
        require(e is self.e and self.new.get(ref.object_id) == ref and self.live(), "Wrong knowledge")
        self.obj.accepted("review-b3", [r.stamp(v) for v in self.new.values()])
        return k.B3Approval(ref, 1, "dev.b3." + r.checksum([self.obj.record("review-b3"), r.stamp(ref)]))

    def setup(self):
        obj = self.obj
        self.all = {**self.b2refs, **self.new}
        self.reviews = r.ReviewAuthority(latest=self.latest, authorized=self.authorized, commit=self.commit,
                                         approval=r.B2Approval, clock=now)
        self.approvals = k.AnalysisApprovals(obj.active.approval, self.b2, b2_reviews=self.reviews,
                                            b3=self.b3, b3_reviews=self, b32_reviews=self,
                                            formal=lambda e, use: self.formal.resolve(e, use))
        self.assets = self.assets_with(obj.active.read)
        self.life = self.lifecycle(obj.active.read)
        self.versions = k.EffectiveVersions(self.assets, self.life, self.approvals)
        self.formal = k.FormalReferences(self.assets, self.versions, self.old.targets)

    def assets_with(self, db):
        return k.AssetService(k.a123_mysql.MySQLRepository(lambda: db("a123")),
                              k.ProfessionalSources(b1=self.obj.active.b1, c1=None, a5=None, b2=self.b2, b3=self.b3),
                              directory=self.auth, **self.obj.providers)

    def lifecycle(self, db):
        return k.LifecycleService(k.a6_mysql.MySQLRepository(lambda: db("a6")), self.assets, self.approvals,
                                  **self.obj.providers)

    def key(self, ref):
        return k.ProfessionalVersion(k.binding(ref), str(ref.revision))

    def review(self):
        self.setup()
        for group, reason in (("METRIC", "独立键分别求和，现货减预留加有效在途。净量换算、路径乘积求和、非负缺口。"),
                              ("RULE", "HARD / Strong Kleene，半开区间，合同唯一且许可，认证有效，四证齐备。"),
                              ("B3", "决策必要依赖 cr03@2，方法保留 S01–06，判断依赖预计可用。")):
            selected = self.new if group == "B3" else {n: v for n, v in self.b2refs.items() if v.kind == group}
            stage = "review-" + group.lower()
            for n, v in selected.items():
                if group == "B3":
                    service = self.b3.for_kind(v.kind)
                    row = service.exact(self.e, n, 1, v.digest)
                    require(service.validate(self.e, n, row.definition) == v.digest, "Invalid knowledge")
                else:
                    row = self.b2.get(self.e, v.key())
                    if group == "RULE":
                        self.b2.rule_contract(self.e, v)
                require(row.digest == v.digest and row.revision == v.revision, "Version changed")
            body = [r.stamp(v) for v in selected.values()]
            if not self.obj.file(stage).exists():
                self.obj.confirm(stage, body, "本人担任本机 " + group + " 专业负责人，批准精确定义。\n" +
                                 reason + "\n" + summary(selected) + "\n不代替数据授权、D 计算或行动许可。")
            self.obj.accepted(stage, body)
            for n, v in selected.items():
                if group != "B3" and not self.obj.file("proof-" + n).exists():
                    grant = self.grant(v)
                    self.reviews.issue_first(self.e, grant, "dev.review." + b.fingerprint(grant)[:48])
                print("approved", n, self.approvals.read_approval(self.e, self.key(v))[2], flush=True)

    def proofs(self):
        self.setup()
        result = {}
        for n, ref in self.all.items():
            digest, rev, proof = self.approvals.read_approval(self.e, self.key(ref))
            require(digest == ref.digest and rev == 1, "Wrong approval")
            result[n] = proof
        return {"proofs": result, "owner": self.obj.subject["reviewer"]}

    def bind(self):
        body = self.proofs()
        obj = self.obj
        obj.consent("bind", body, "A1 登记及本人负责，仅下列获审版本。\n" + summary(self.all))
        with obj.policy.window(("a1.register", "a3.assign"), lambda: self.live() and obj.accepted("bind", body, writing=True)):
            for n, v in self.all.items():
                identity = k.binding(v)
                asset, event = self.old.state(v)
                if asset:
                    require(not event and self.assets.get_asset(self.e, asset).responsibility.owner == self.auth.owner,
                            "Check existing asset")
                    continue
                check_serial(obj.active.instance)
                self.auth.allow("a1.register", "a1.binding", identity.scope())
                self.auth.allow("a3.assign", "a1.binding", identity.scope(), self.auth.owner.scope())
                require(self.approvals.read_approval(self.e, self.key(v))[2] == body["proofs"][n], "Review changed")
                asset = self.assets_with(obj.active.write).register_asset(
                    self.e, identity, responsibility=k.Responsibility(self.auth.owner))
                require(self.old.state(v) == (asset, None), "Binding changed")
                print("bound", n, asset, flush=True)

    def bindings(self):
        body = self.proofs()
        self.obj.accepted("bind", body)
        assets = {}
        for n, v in self.all.items():
            asset, _ = self.old.state(v)
            require(asset and self.assets.get_asset(self.e, asset).responsibility.owner == self.auth.owner, "Wrong owner")
            assets[n] = asset
        return dict(body, assets=assets)

    def activate(self):
        body = self.bindings()
        obj = self.obj
        obj.consent("activate", body, "A6 首次生效，预期事件 0 → 1。临时事件表 INSERT。\n" +
                    "\n".join(n + " " + v for n, v in body["assets"].items()) + "\n仅已核验专业版本，不授执行权。")
        with obj.policy.window(("a6.activate",), lambda: self.live() and obj.accepted("activate", body, writing=True)):
            with r.insert(obj.active.read, "a6", ("a6_asset_lifecycle_event",)):
                for n, v in self.all.items():
                    check_serial(obj.active.instance)
                    key = self.key(v)
                    asset, event = self.old.state(v)
                    require(asset == body["assets"][n], "Binding changed")
                    if n in self.b2refs and v.kind == "RULE":
                        for dep in self.b2.rule_contract(self.e, v).dependencies:
                            require(self.versions.resolve(self.e, k.binding(dep)).digest == dep.digest, "B2 dependency changed")
                    if not event:
                        self.auth.allow("a6.activate", "a6.lifecycle", "a1/asset/" + asset, self.approvals.scope(key))
                        self.lifecycle(obj.active.write).activate(self.e, asset, key, expected_revision=0,
                                                                  reason="05M " + body["proofs"][n])
                    actual = self.versions.get(self.e, asset)
                    require(actual.digest == v.digest and actual.key == key, "Wrong version")
                    print("effective", n, asset, flush=True)

    def effective(self):
        body = self.bindings()
        self.obj.accepted("activate", body)
        for n, v in self.all.items():
            version = self.versions.get(self.e, body["assets"][n])
            require(version.key == self.key(v) and version.digest == v.digest and version.lifecycle_revision == 1
                    and version.review_revision == 1 and version.review_ref == body["proofs"][n], "Wrong version")
            print("verified", n, v.revision, v.digest, version.asset_id, version.review_ref)
        return body

    def promote(self):
        self.prepare_b3()
        self.review()
        self.bind()
        self.activate()

    def asset_ids(self, e, view):
        if e is not self.e or view is not k.View.CONSUMER or not self.obj.accepted("context", self.context):
            raise k.AuthorizationDenied()
        return k.ASSET, *self.context["assets"].values()

    def context_reader(self, issue):
        obj = self.obj
        body = self.effective()
        self.old.effective()
        assets = dict(body["assets"], **self.old.bindings()["assets"])
        edges = set()
        for n, ref in self.refs.items():
            if n in self.b2refs:
                deps = self.b2.dependencies(self.e, ref.key(), ref.revision)
            else:
                deps = [u.target for u in self.b3.for_kind(ref.kind).dependencies(self.e, n, 1, ref.digest)]
            for dep in deps:
                if hasattr(dep, "object_id"):
                    require(self.refs[dep.object_id] == dep, "Different professional dependency")
                    target = assets[dep.object_id]
                else:
                    require(dep.digest == k.DIGEST, "Wrong model")
                    target = k.ASSET
                edges.add((assets[n], target))
        self.context = dict(assets=assets, edges=[list(x) for x in sorted(edges)], identity=obj.base,
                            refs=[r.stamp(x) for x in self.refs.values()], model=k.DIGEST)
        if issue:
            obj.consent("context", self.context, "原双身份仅获 A4 发现、精确读与这些版本声明的依赖。"
                        "\nB1 1.2.0 及以下知识，无执行权。\n" + summary(self.refs))
        scopes = ["a1/asset/" + i for i in self.asset_ids(self.e, k.View.CONSUMER)]
        self.auth.allow("a4.discover", "a4.catalog", "a4/catalog/consumer", *scopes)
        for action in ("a4.context.summary", "a4.context.standard", "a4.projection.read", "a4.associations.read",
                       "a4.discover"):
            obj.policy.reads[action] = lambda: self.live() and obj.accepted("context", self.context)
            if action != "a4.discover":
                self.auth.allow(action, "a4.asset", *scopes)
        for source, target in edges:
            self.auth.allow("a4.associations.read", "a4.asset", f"a4/link/{source}/PROFESSIONAL_REFERENCE/{target}")
        sources = k.SearchSources(b1=self.old.semantic, b2=self.b2, b3=self.b3, effective_versions=self.versions,
                                  access=self.old.access, formal=self.formal)
        return k.A4Service(self.assets, self.life, obj.active.b1, self.approvals, access=self.old.access, b2=self.b2,
                           b3=self.b3, discovery_scope=self, identity_provider=self.auth, search_sources=sources,
                           formal_references=self.formal)

    def authorize(self):
        self.verify(True)

    def verify(self, issue=False):
        reader = self.context_reader(issue)
        ids = self.context["assets"]
        method = "readiness-method"
        from cognitive_platform.domains.a_assets.a4_model import DiscoverQuery
        page = reader.discover(self.e, DiscoverQuery(kind="B32_METHOD"))
        found = {i["asset_id"] for i in page["items"] if i["status"] == "EFFECTIVE"}
        print("discover", len(found), r.checksum(self.context))
        require(found == {ids[method]}, "Incomplete discovery")

        def root(n, *steps):
            ref = self.refs[n]
            return k.ContextReference(ids[n], k.ExactReference(str(ref.revision), ref.digest, 1), steps=steps)

        def check(label, doc):
            rows = doc["contents"]
            require(len(rows) == len({r.checksum(v["reference"]) for v in rows})
                    and doc["execution_readiness"] == "UNKNOWN" and doc["projection"] == "AUTHORIZED_ONLY", "Bad projection")
            print(label, len(rows), len(doc["relations"]), doc["dependency_coverage"], doc["limits"],
                  r.checksum([rows, doc["relations"]]), flush=True)
            return {x["reference"]["asset_id"]: x["professional"]["definition"] for x in rows}

        first = root(method, "S04")
        doc = reader.read_context(self.e, first, depth=2)
        rows = check("S04", doc)
        expected = ("bom-validity", "bom-demand", "projected-availability", "shortfall", "stock-sufficient")
        require({ids[n] for n in expected} <= rows.keys() and k.ASSET in rows
                and [s["id"] for s in rows[ids[method]]["steps"]] == ["S01", "S02", "S03", "S04"]
                and [v["id"] for v in rows[ids[method]]["perspectives"]] == ["supply"]
                and all(e["included"] for e in doc["relations"] if e["necessity"] == "REQUIRED")
                and any(e.get("condition_state") == "PENDING" and e["target"]["asset_id"] == ids["cr03"]
                        for e in doc["relations"]) and doc["dependency_coverage"] == "PENDING", "Bad S04 scope")
        for n in ("root-cause", "select-alternative"):
            check(n, reader.read_context(self.e, root(n), depth=2))
        joint = reader.get_context_bundle(self.e, k.KnowledgeQuery(
            (root("select-alternative"), root("cr03")), depth=2))
        check("decision+rule", joint)
        require(joint["dependency_coverage"] == "COVERED", "Uncovered rule dependency")
        for step, extra in (("S05", "supply-risk"), ("S06", "follow-up")):
            doc = reader.get_context_bundle(self.e, k.KnowledgeQuery((root(method, step), root(extra)),
                                                                      depth=2, include_optional=True))
            rows = check(step, doc)
            require(ids[extra] in rows and any(e["position"] == step and e["necessity"] == "OPTIONAL" and e["included"]
                                              for e in doc["relations"]), "Missing optional dependency")
        for principal in (self.auth.user, self.auth.app):
            policy = self.auth.policy[principal]
            key = ("a4.associations.read", "a4.asset")
            saved = policy[key]
            policy[key] = saved - {f"a4/link/{ids[method]}/PROFESSIONAL_REFERENCE/{ids['bom-demand']}"}
            try:
                reader.read_context(self.e, first)
            except k.AuthorizationDenied:
                pass
            else:
                raise AssertionError("Missing edge allowed")
            finally:
                policy[key] = saved
        print("both mandatory edge denials verified")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("enroll", "inspect", "validate", "register", "prepare_b3", "review", "bind", "activate", "effective", "promote", "authorize", "verify"))
    parser.add_argument("--confirm-local-development", action="store_true", required=True)
    mode = parser.parse_args().mode
    with k.daily.serialized():
        runner = Supply(mode == "enroll")
        runner.inspect() if mode in ("enroll", "inspect") else getattr(runner, mode)()


if __name__ == "__main__":
    main()
