"""DEV_ONLY local OTD composition. No implicit review, data loading or fallback calculation."""

import argparse
from contextlib import contextmanager
from dataclasses import asdict
from datetime import datetime, timedelta
import json
from uuid import uuid4

from cognitive_platform.domains.a_assets import a123_mysql, a6_mysql
from cognitive_platform.domains.a_assets.a123_model import Responsibility
from cognitive_platform.domains.a_assets.a123_service import AssetService
from cognitive_platform.domains.a_assets.a123_sources import ProfessionalSources
from cognitive_platform.domains.a_assets.a6_model import ProfessionalVersion
from cognitive_platform.domains.a_assets.a6_service import LifecycleService
from cognitive_platform.domains.a_assets.be11_professional import B2Approval, EffectiveVersions, ProfessionalApprovals
from cognitive_platform.domains.b_cognition import b2_model as b
from cognitive_platform.domains.b_cognition.b2_reviews import ReviewAuthority, ReviewDecision, ReviewGrant
from cognitive_platform.domains.c_resources import c2_model as c, c2_reviewed as projection
from cognitive_platform.domains.c_resources.c2_query import CompiledQuery
from cognitive_platform.domains.g_governance.access_control import AccessControl, AccessRequest
from cognitive_platform.shared.errors import AuthorizationDenied

from . import local_02_daily as daily, local_02_mapping as ap, local_02_metrics as mg
from . import local_02_runtime as rt, local_02_ontop as host
from .local_02_accounts import HOST, METADATA, STORE, account, admin
from .local_02_activation import check_serial, fingerprint, grants, now, persist, read_record, sealed_bytes
from .local_02_dev import DevelopmentAuthority
from .validation.checks import require


OTD = "d86144c8caa436e78a63cea4755698af47858f7c8c3cbb6da4f1098550a65ee0"


def checksum(value):
    return fingerprint(json.dumps(value, sort_keys=True, separators=(",", ":")))


def path(name):
    return STORE / ("05i-" + name + ".dpapi")


def live(name):
    return not path(name).with_suffix(".revoked").exists()


def stamp(obj):
    return obj.model_dump(mode="json")


class Policy:
    """Only scoped, explicitly confirmed short actions supplement the original daily policy."""

    def __init__(self, auth):
        self.auth = auth
        self.extra = ()
        self.reads = {}

    def grant(self, principal, request):
        if request.action in self.extra:
            if not self.valid():
                return None
        elif request.action in self.reads:
            if not self.reads[request.action]():
                return None
        else:
            return self.auth.grant(principal, request)
        return DevelopmentAuthority.grant(self.auth, principal, request)

    @contextmanager
    def window(self, actions, valid):
        require(not self.extra and valid(), "No current consent")
        self.extra, self.valid = actions, valid
        try:
            yield
        finally:
            self.extra = ()
            for policy in self.auth.policy.values():
                for key in tuple(policy):
                    if key[0] in actions:
                        policy.pop(key)


@contextmanager
def insert(db, domain, tables):
    check_serial(db.config["uuid"])
    before = grants(db, domain)
    expected = set(before)
    principal = f"'{account(domain)}'@'{HOST}'"
    for table in tables:
        target = f"ON {METADATA}.{table} TO {account(domain)}@{HOST}"
        expected.remove("GRANT SELECT " + target)
        expected.add("GRANT SELECT, INSERT " + target)
    attempted = []
    try:
        for table in tables:
            attempted.append(table)
            admin(f"GRANT INSERT ON {METADATA}.{table} TO {principal};", "05I short permission")
        require(grants(db, domain) == expected, "Different grant set")
        yield
    finally:
        failures = []
        for table in reversed(attempted):
            try:
                admin(f"REVOKE INSERT ON {METADATA}.{table} FROM {principal};", "05I cleanup")
            except Exception:
                failures.append(table)
        require(grants(db, domain) == before and not failures, "Verify temporary grants before proceeding")
        print(domain, "grants restored")


class Local:
    def __init__(self):
        self.active, self.mappings, _ = daily.setup(include_shift=False)
        active = self.active
        self.auth, self.e = active.authority, active.evidence
        self.policy = Policy(self.auth)
        self.providers = dict(identity_provider=self.auth, policy_provider=self.policy)
        self.manifest, self.data, values = mg.inputs()
        self.ref = mg.reference("otd", values["otd"])
        require(self.ref.digest == OTD, "Definition changed")
        self.identity = mg.identity(self.ref)
        self.key = ProfessionalVersion(self.identity, str(self.ref.revision))
        self.db = mg.connections(active, False, rules=True)
        self.scope = mg.LocalScope(active, values, False)
        self.b2 = mg.service(active, self.db, self.scope)
        self.subject = dict(reviewer=fingerprint(self.auth.user.subject), client=fingerprint(self.auth.app.subject),
                            client_kind=self.auth.app.kind.value)
        self.base = dict(instance=fingerprint(active.instance), daily=self.auth.grant_id, **self.subject)
        self.seals = {}
        self.definition()
        self.reviews = ReviewAuthority(latest=self.latest, authorized=self.authorized, approval=B2Approval,
                                       clock=now, commit=self.commit_review)
        self.approvals = ProfessionalApprovals(active.approval, self.b2, b2_reviews=self.reviews)
        self.assets = self.asset_service(active.read)
        self.life = self.lifecycle(active.read)
        self.versions = EffectiveVersions(self.assets, self.life, self.approvals)

    def definition(self):
        self.scope.check()
        row = self.b2.get(self.e, self.ref.key())
        require(row.revision == self.ref.revision and row.digest == OTD == b.fingerprint(row.definition)
                and row.validation == "STATIC_PASSED", "Stored definition changed")

    def asset_service(self, db):
        return AssetService(a123_mysql.MySQLRepository(lambda: db("a123")),
                            ProfessionalSources(b1=self.active.b1, c1=None, a5=None, b2=self.b2),
                            directory=self.auth, **self.providers)

    def lifecycle(self, db):
        return LifecycleService(a6_mysql.MySQLRepository(lambda: db("a6")), self.assets, self.approvals,
                                **self.providers)

    def record(self, name):
        require(live(name), "Withdrawn local record")
        seal = sealed_bytes(path(name))
        if name not in self.seals:
            self.seals[name] = (seal, read_record(path(name)))
        prior, data = self.seals[name]
        require(seal == prior == sealed_bytes(path(name)), "Local proof changed")
        return data

    def confirm(self, name, body, message):
        require(not path(name).exists() and live(name), "Inspect existing decision before proceeding")
        daily.confirm("05I · " + name, message + "\nSHA-256 " + checksum(body)
                      + "\n仅限本机本期授权。变更窗口最长 30 分钟。")
        issued = now()
        require(self.auth.authenticate(self.e) is not None, "Expired development grant")
        record = dict(base=self.base, body=body, issued=issued.isoformat(),
                      deadline=min(issued + timedelta(minutes=30), self.auth.expiry).isoformat(),
                      expires=self.auth.expiry.isoformat())
        persist(path(name), record)
        require(self.record(name) == record, "Confirmation unavailable")
        return record

    def accepted(self, name, body, *, writing=False):
        data = self.record(name)
        issued, deadline, expires = (datetime.fromisoformat(data[k]) for k in ("issued", "deadline", "expires"))
        require(data["base"] == self.base and data["body"] == body and expires == self.auth.expiry
                and issued < deadline <= min(issued + timedelta(minutes=30), expires)
                and issued <= now() < (deadline if writing else expires)
                and self.auth.authenticate(self.e) is not None, "Approval missing or expired")
        return True

    def review_scope(self):
        return dict(reference=stamp(self.ref), role="B2_PROFESSIONAL", outcome="APPROVED",
                    actions=["b2.review", "a1.register", "a3.assign", "a6.activate"])

    def grant_record(self):
        self.accepted("definition", self.review_scope())
        consent = self.record("definition")
        return ReviewGrant(reference=self.ref, scope=checksum(self.review_scope()), **self.subject,
                           **{k: datetime.fromisoformat(consent[k]) for k in ("issued", "deadline", "expires")})

    def latest(self, evidence, ref):
        if evidence is not self.e or ref != self.ref:
            raise AuthorizationDenied()
        # This adapter supports one immutable revision only. An incomplete pair cannot approve anything.
        grant = self.grant_record()
        decision = ReviewDecision.model_validate_json(json.dumps(self.record("decision")))
        return grant, decision, self.record("head")["digest"]

    def authorized(self, evidence, grant, decision):
        return (evidence is self.e and grant == self.grant_record() and decision.revision == 1
                and decision.evidence_ref == "dev.review." + b.fingerprint(grant)[:48]
                and live("decision") and live("head"))

    def commit_review(self, evidence, grant, decision):
        self.definition()
        require(self.authorized(evidence, grant, decision) and self.accepted("definition", self.review_scope(), writing=True)
                and not path("decision").exists() and not path("head").exists(), "Inspect review history")
        persist(path("decision"), stamp(decision))
        persist(path("head"), {"digest": b.fingerprint(decision)})

    def state(self):
        asset = self.assets.find_by_professional_ref(self.e, self.identity)
        if not asset:
            return None, None
        scope = "a1/asset/" + asset
        self.auth.allow("a123.read", "a123.asset", scope)
        for action in ("read", "history"):
            self.auth.allow("a6." + action, "a6.lifecycle", scope)
        row = self.assets.get_asset(self.e, asset)
        events = list(self.life.history(self.e, asset, after_revision=0, limit=2))
        require(row.snapshot.ref == self.identity and len(events) <= 1
                and self.life.get_lifecycle(self.e, asset) == (events[0] if events else None), "Conflicting A1/A6")
        return asset, events[0] if events else None

    def effective(self, evidence, ref):
        if evidence is not self.e or ref != self.ref:
            raise AuthorizationDenied()
        self.definition()
        version = self.versions.resolve(evidence, self.identity)
        require(version.key == self.key and version.digest == OTD
                and version.lifecycle_revision == version.review_revision == 1, "Different effective version")
        return b.EffectiveMetric(reference=ref, asset_id=version.asset_id, lifecycle_revision=version.lifecycle_revision,
                                 review_revision=version.review_revision, review_ref=version.review_ref)

    def review(self):
        asset, event = self.state()
        print("OTD", self.ref.digest, "A1", asset, "A6", event.revision if event else None)
        if event:
            return self.verify()
        body = self.review_scope()
        if not path("definition").exists():
            require(not asset and not path("decision").exists() and not path("head").exists(), "Check history")
            self.confirm("definition", body, f"本人担任本机 B2 专业审核负责人。批准 otd@1\n{OTD}\n"
                         "同订单最大承诺版本和 ID，按承诺日筛选，排除未交付，准时比例 %。\n"
                         "仅该定义审核、A1 登记、本人负责及 A6 生效，A6 事件表临时 INSERT。无 B2 SQL 写入。")
            grant = self.grant_record()
            self.reviews.issue_first(self.e, grant, "dev.review." + b.fingerprint(grant)[:48])
        proof = self.approvals.read_approval(self.e, self.key)
        require(proof[0] == OTD, "Invalid approval")
        actions = body["actions"]
        with self.policy.window(actions, lambda: self.accepted("definition", body, writing=True)):
            check_serial(self.active.instance)
            if not asset:
                self.auth.allow("a1.register", "a1.binding", self.identity.scope())
                self.auth.allow("a3.assign", "a1.binding", self.identity.scope(), self.auth.owner.scope())
                asset = self.asset_service(self.active.write).register_asset(
                    self.e, self.identity, responsibility=Responsibility(self.auth.owner))
            require(self.state() == (asset, None), "A1/A6 changed")
            print("A1 registered", asset)
            self.auth.allow("a6.activate", "a6.lifecycle", "a1/asset/" + asset, self.approvals.scope(self.key))
            with insert(self.active.read, "a6", ("a6_asset_lifecycle_event",)):
                require(self.state() == (asset, None), "Check event history")
                self.lifecycle(self.active.write).activate(self.e, asset, self.key, expected_revision=0,
                                                          reason="05I OTD " + proof[2])
        self.verify()

    def verify(self):
        asset, event = self.state()
        metric = self.effective(self.e, self.ref)
        require(asset == metric.asset_id and event.reason == "05I OTD " + metric.review_ref, "Different event")
        print("effective", metric.asset_id, metric.lifecycle_revision, metric.review_revision, metric.review_ref)
        print("B2", sorted(grants(self.db, "b2")))



SOURCES = {"erp": "t04-erp-result-source", "facts": "t04-facts-result-source"}
RESOURCES = {"erp": "t04-erp-metric-results", "facts": "t04-facts-metric-results"}
TARGET = ap.RESULT_TARGET


class ResultConnections(mg.Connections):
    domains = {key + "_result_ro": (db, {"metric_results": ("SELECT",)})
               for key, db in (("erp", "ontology_demo_database"), ("facts", "cognitive_platform_data"))}


class Resources(Local):
    mapping_id = TARGET
    required_mappings = {ap.TARGET, ap.GRAPH_TARGET}
    label, prefix, channel_type = "result", "05i-", ResultConnections
    sources, resource_sets = SOURCES, {"metric_results": RESOURCES}
    field_summary = "键 result_id 和 14 项语义属性。"

    def slice_id(self):
        return self.data["scenarios/scenarios"]["SC-01"]["direct"]

    def __init__(self):
        super().__init__()
        self.ids = [*("c1/source/" + v for v in SOURCES.values()), *("c1/resource/" + v for v in RESOURCES.values())]
        self.auth.allow("c1.read", "c1.metadata", *self.ids)
        self.auth.allow("c1.structure.read", "c1.metadata", *self.ids, *(s + "/revision/1" for s in self.ids))
        self.range = dict(sources=SOURCES, resources=RESOURCES, table="metric_results",
                          accounts=[account(k) for k in ResultConnections.domains], mapping=TARGET,
                          metric=stamp(self.ref), batch=self.manifest["observation"]["batch"])

    def ready(self):
        return self.accepted("read", self.range)

    def prepare_reads(self):
        self.verify()
        if not path("read").exists():
            self.confirm("read", self.range,
                         "仅本机新建 t04r1_erp_result_ro 和 t04r1_facts_result_ro，分别仅 SELECT 原始库及平台事实库 metric_results。\n"
                         "仅核实初始化结果、来源和结构、C1/A5 目录及 OTD 独立运行槽。\n"
                         "05G 对账身份仅用于独立封存订单/承诺贡献。原账号和数据不变。")
        self.ready()
        self.channels = mg.readonly_channels(self.active, self.accepted("read", self.range, writing=True),
                                             ResultConnections, "05i-")
        for key in SOURCES:
            with self.channels(key + "_result_ro") as conn, conn.cursor() as cursor:
                seed = mg.build_rows(self.manifest["observation"])
                result = mg.read_new_rows(cursor, ResultConnections.domains[key + "_result_ro"][0],
                                          seed, ("metric_results",))
                row, = result["metric_results"]
                print(key, row["result_id"], row["metric_revision"], row["observation_batch"], checksum(row))
        self.ready()


    def catalog(self, register=False):
        self.ready()
        self.channels = mg.readonly_channels(self.active, False, self.channel_type, self.prefix)
        self.relations = {}
        for table, resources in self.resource_sets.items():
            self._catalog_table(table, resources, register)

    def _catalog_table(self, table, ids, register):
        from .local_02_dev import DataSource, c1_relational, optional
        from .local_02_accounts import PORT

        records = {r["key"]: r for r in self.data["metadata/resources"]["resources"]}
        sources, resources, native = {}, {}, {}
        for key, sid in self.sources.items():
            source = DataSource(sid, "MYSQL", "T04 " + self.label + " " + key, HOST, PORT, "T04R1." + key.upper() + "_" + self.label.upper() + "_RO")
            source.validate()
            sources[key] = source
            record = records[key + "." + table]
            observation = mg.native_structure(self.channels, key + "_" + self.label, record)
            native[key] = observation["structure_sha256"]
            resources[key] = c1_relational(
                record, resource_id=ids[key], source_id=sid,
                origins={name: (ids["erp"], self.range["batch"]) for name in record["origins"]},
                observation={**observation, "columns": {n: c for n, _, _, c in observation["columns"]}})

        def connect(source, database):
            self.ready()
            for key, approved in sources.items():
                domain = key + "_" + self.label + "_ro"
                if source == approved and database == self.channels.domains[domain][0]:
                    return self.channels(domain)
            raise AuthorizationDenied()

        self.c1 = ap.C1Service(ap.c1_mysql.MySQLRepository(lambda: self.active.read("c1")),
                               relation_reader=ap.MySQLRelationReader(connect), **self.providers)

        def stored(key):
            source, item = sources[key], resources[key]
            first = optional(lambda: self.c1.get_source(self.e, source.source_id))
            require(first is None or first == {**asdict(source), "revision": 1}, "Source conflict")
            row = optional(lambda: self.c1.get_resource(self.e, item.resource_id, source_ids=(source.source_id,),
                                                        related_ids=tuple(o.resource_id for o in item.origins)))
            if row:
                location = json.loads(json.dumps(asdict(item.location)))
                mode = location.pop("supply_mode")
                location["comments_observed_at"] = row["location"]["comments_observed_at"]
                require(first and row["source_id"] == source.source_id and row["revision"] == 1
                        and row["kind"] == item.kind and row["title"] == item.title and row["supply_mode"] == mode
                        and row["location"] == location and row["origins"] == [asdict(o) for o in item.origins]
                        and datetime.fromisoformat(location["comments_observed_at"]).utcoffset() is not None,
                        "Resource conflict")
            return bool(first), bool(row)

        inventory = {key: stored(key) for key in self.sources}
        if not all(all(v) for v in inventory.values()):
            require(register, "C1 missing")
            body = dict(scope=self.range, native=native, existing={k: list(v) for k, v in inventory.items()})
            stage = "catalog" if self.label == "result" else "catalog-" + table
            self.confirm(stage, body, "C1 仅登记缺失项，初始修订 1，无其他写者。\n"
                         + "\n".join(f"{self.sources[k]} → {ids[k]} {native[k]}" for k in self.sources)
                         + "\n原始 REFERENCED → 平台 HELD，血缘批次 " + self.range["batch"]
                         + "。仅插入 C1 元数据，不更改数据或共享权限。")
            writer = ap.C1Service(ap.c1_mysql.MySQLRepository(lambda: self.active.write("c1")), **self.providers)
            with self.policy.window(("c1.register",), lambda: self.ready() and self.accepted(stage, body, writing=True)):
                self.auth.allow("c1.register", "c1.metadata", *self.ids)
                for key, (first, second) in inventory.items():
                    check_serial(self.active.instance)
                    require(stored(key) == (first, second), "Concurrent registration")
                    if not first:
                        writer.register_source(self.e, sources[key])
                    if not second:
                        writer.register_resource(self.e, resources[key])
        for key in self.sources:
            require(stored(key) == (True, True), "No C1 resource")
            resource = ap.Resource(source_id=self.sources[key], source_revision=1, resource_id=ids[key], revision=1)
            ready = self.c1.relation_readiness(self.e, **stamp(resource))
            self.relations[key if self.label == "result" else (table, key)] = resource
            print("C1", resource.resource_id, resource.revision, ready.relation.native.digest, ready.availability_ref)
        self.ready()

    def mapping(self):
        self.catalog()
        self.resource = self.relations["facts"]
        self.fields = self.data["mappings/catalog"]["fulfilment"]["tables"]["metric_results"]
        root = ap.ClassItem(item_id="result", resource_id=self.resource.resource_id, iri=self.fields["iri"],
                            keys=(self.fields["key"],), template=self.fields["template"])
        items = tuple(ap.DataItem(item_id="result-" + f["column"].replace("_", "-"), subject=root.item_id, **f)
                      for f in self.fields["fields"])
        self.value = ap.Candidate(name="T04 OTD result", kind="RELATIONAL", b1=ap.candidate().b1,
                                  resources=(self.resource,), items=(root, *items))
        self.structure = ap.C1StructureReader(self.c1)
        self.reader = self.a5(self.mappings)
        self.mapping_scopes = ("a5/mapping/" + TARGET, "c1/resource/" + self.resource.resource_id)
        for action in ("read", "validate", "derive"):
            self.auth.allow("a5." + action, "a5.mapping", *self.mapping_scopes)
        errors = self.reader.validate(self.e, TARGET, self.value)
        require(not errors, f"Invalid mapping {errors}")
        relation = self.structure.read(self.e, self.resource)
        self.mapping_body = dict(mapping=TARGET, candidate=ap.candidate_digest(self.value), resource=stamp(self.resource),
                                 model=stamp(self.value.b1), asset=ap.ASSET, review=ap.REVIEW_REF,
                                 structure=ap.structure_digest({self.resource.resource_id: relation}),
                                 native=relation.native_digest, template=root.template)
        print("candidate", self.mapping_body["candidate"], self.mapping_body["structure"])
        self.inspect_mapping()

    def a5(self, db):
        active = self.active
        provider = EffectiveVersions(active.assets, active.life, active.approval)
        return ap.A5Service(ap.a5_mysql.MySQLRepository(lambda: db("a5")), b1=active.b1, c1=self.c1,
                            structure=self.structure, publication_version=provider.resolve, **self.providers)

    def inspect_mapping(self):
        self.ready()
        ids = set(ap.catalog_ids(self.mappings))
        require(self.required_mappings <= ids <= {ap.TARGET, ap.GRAPH_TARGET, ap.RESULT_TARGET, ap.STOCK_TARGET, ap.EVIDENCE_TARGET}, "Different Mapping inventory")
        rows = self.reader.list(self.e, (self.mapping_id,))
        require(len(rows) == int(self.mapping_id in ids), "A5 directory changed")
        snapshot = rows[0] if rows else None
        if snapshot:
            require(snapshot.revision == 1 and snapshot.candidate == self.value
                    and snapshot.structure_digest == self.mapping_body["structure"]
                    and snapshot == self.reader.get(self.e, self.mapping_id, revision=1), "A5 revision conflict")
        release = self.reader.get_formal_revision(self.e, self.mapping_id)
        require(ap.release_generation(release, snapshot) in (0, 1), "Unexpected A5 generation")
        return snapshot, release

    def register(self):
        self.verify()
        self.catalog(register=True)
        self.mapping()

    def published(self):
        snapshot, release = self.inspect_mapping()
        require(snapshot and release and release.generation == 1 and release.revision == snapshot.revision,
                "No active release")
        self.accepted("publish", dict(self.mapping_body, revision=snapshot.revision, expected_generation=0))
        return release

    def publish(self):
        self.verify()
        self.mapping()
        for action in ("create", "publish"):
            snapshot, release = self.inspect_mapping()
            if release or (action == "create" and snapshot):
                continue
            body = dict(self.mapping_body, revision=snapshot.revision if snapshot else None, expected_generation=0)
            tables = ap.TABLES[:2] if not snapshot else ap.TABLES[2:]
            self.confirm(action, body, ("批准正式发布，修订 1、预期代 0 → 1" if snapshot else "仅登记 A5 候选")
                         + f"\n{self.mapping_id} · {', '.join(i.resource_id for i in self.value.resources)}@1 · B1 1.2.0\n{body['template']}"
                         + f"\n{self.field_summary}\n候选 {body['candidate']}\n结构 {body['structure']}"
                         + "\n仅临时 INSERT " + ", ".join(tables) + "，确认无其他写者。")
            ap.check_upstream(self.active)
            writer = self.a5(ap.MappingConnections(self.mappings.config, readonly=False))
            with self.policy.window(("a5." + action,), lambda: self.ready() and self.accepted(action, body, writing=True)):
                self.auth.allow("a5." + action, "a5.mapping", *self.mapping_scopes)
                with insert(self.mappings, "a5", tables):
                    require(self.inspect_mapping() == (snapshot, release), "A5 state changed")
                    if not snapshot:
                        writer.create(self.e, self.mapping_id, self.value)
                    else:
                        writer.publish(self.e, self.mapping_id, snapshot.revision, expected_generation=0,
                                       expected_candidate_digest=body["candidate"], expected_asset_id=ap.ASSET)
        print("published", self.published().approval_ref)



class Runtime(Resources):
    def runtime(self):
        self.verify()
        self.mapping()
        self.release = self.published()
        active = self.active
        self.upstream = rt.PublicDependencies(a5=self.reader, b1=active.b1, c1=self.c1, a6=active.life,
                                              approvals=active.approval, readiness=rt.C1Readiness(self.c1))
        self.slot = c.RuntimeKey(asset_id=ap.ASSET, mapping_id=self.mapping_id)
        self.targets = ("a1/asset/" + ap.ASSET, "a5/mapping/" + self.mapping_id)
        self.actor = c.result_context_digest(self.auth.authenticate(self.e))
        self.runtime_db = rt.connect_runtime(active.instance)
        self.allow("read", "audit")
        self.c2 = self.service()
        pointer = self.c2.get_runtime_pointer(self.e, self.slot)
        require(pointer.last_revision in (0, 1), "Inspect other runtime revisions")
        self.config = rt.compile_config(self.observe(self.e, self.slot), pointer.last_revision or 1)
        self.prepare_body = dict(config=stamp(self.config.ref), release=self.release.approval_ref,
                                 obda=self.config.obda_digest, ontology=self.config.ontology_digest,
                                 account=account(host.reader(self.config)), expected_current=None,
                                 result=self.slice_id())
        print("runtime", self.prepare_body, "last", pointer.last_revision, "active", pointer.current is not None)

    def observe(self, evidence, key):
        require(evidence is self.e and key == self.slot and self.published() == self.release, "Wrong release")
        current = self.upstream.observe(evidence, key)
        require(current.derivation.snapshot.candidate == self.value
                and current.dependencies.mapping_approval_ref == self.release.approval_ref
                and current.dependencies.structure_digest == self.mapping_body["structure"], "Dependency drift")
        return current

    def allow(self, *actions):
        for action in actions:
            self.auth.allow("c2." + action, "c2.runtime", *self.targets)

    def service(self, adapter=None, results=None):
        return rt.C2Service(rt.MySQLRuntimeRepository(lambda: self.runtime_db("c2")), dependencies=self,
                            access=AccessControl(self.auth, self.policy), identities=self.auth,
                            confirmations=Activation(self), scopes=None, audit=Activation(self), limits=rt.LIMITS,
                            ontop=adapter, reviewed_results=results)

    def status(self):
        pointer = self.c2.get_runtime_pointer(self.e, self.slot)
        require(pointer.last_revision in (0, 1) and pointer.current in (None, self.config.ref), "Conflicting pointer")
        if not pointer.last_revision:
            require(pointer.current is None, "Unknown pointer")
            return None
        status = self.c2.get_runtime_status(self.e, self.slot, ref=self.config.ref)
        require(status.dependencies == self.config.dependencies and status.obda_digest == self.config.obda_digest
                and status.ontology_digest == self.config.ontology_digest and status.publication is None
                and (status.status == "ACTIVE") == (pointer.current is not None), "Runtime mismatch")
        return status

    @contextmanager
    def preparing(self):
        actions = ("c2.provision", "c2.prepare", "c2.validate")
        with self.policy.window(actions, lambda: self.accepted("prepare", self.prepare_body, writing=True)):
            self.allow("provision", "prepare", "validate")
            yield

    def prepare(self):
        self.runtime()
        status = self.status()
        if not status and not path("prepare").exists():
            self.confirm("prepare", self.prepare_body,
                         f"准备独立 C2 槽 {TARGET}，B1 A1 {ap.ASSET}，代 1，指针空 → 候选修订 1。\n"
                         f"配置 {self.config.ref.digest}\nOBDA {self.config.obda_digest}\n"
                         "仅临时授予 C2 配置 INSERT 与槽 last_revision 更新，随后回收。\n"
                         "启动单独私有 Ontop 5.5.0，使用 t04r1_facts_result_ro。仅核验 OTD-JUNE-N 和固定批次下推，"
                         "不披露业务值。保留班次运行，激活另批。")
        with self.preparing():
            if not status:
                check_serial(self.active.instance)
                with self.runtime_db.preparation():
                    require(self.status() is None, "Slot changed")
                    created = self.c2.prepare_runtime_config(self.e, self.slot)
                status = self.status()
                require(created == status, "Check uncertain C2 commit")
            require(status.status == "PREPARED" and self.c2.export_candidate(self.e, status.ref) == self.config,
                    "Different candidate")
        self.runtime_db.check()
        print("PREPARED", status.ref.digest, "C2 grants restored")

    def serve(self):
        self.runtime()
        with self.preparing():
            require(self.status().status == "PREPARED"
                    and self.c2.export_candidate(self.e, self.config.ref) == self.config, "No candidate")
        revoked = self.auth.revoked
        self.auth.revoked = lambda: revoked() or any(not live(k) for k in (
            "read", "definition", "decision", "head", "publish", "prepare", "activate"))
        host.serve(self.config, self.active, connections=self.channels)


class Activation:
    def __init__(self, local):
        self.local = local

    def verify(self, evidence, config, expected, confirmation):
        obj = self.local
        require(evidence is obj.e and config == obj.config.ref and expected is None
                and confirmation == obj.confirmation, "Wrong activation")
        obj.accepted("activate", obj.activation_body, writing=True)
        return c.ActivationConfirmation(config=config, expected_current=None, actor_ref=obj.actor,
                                        confirmation_ref=confirmation,
                                        expires_at=datetime.fromisoformat(obj.record("activate")["deadline"]))

    def record(self, evidence, event):
        obj = self.local
        require(event.config == obj.config.ref, "Wrong audit config")
        AccessControl(obj.auth, obj.policy).authorize(
            evidence, AccessRequest("c2.audit", "c2.runtime", frozenset(obj.targets)))
        if event.kind == "ACTIVATION_AUTHORIZED":
            self.verify(evidence, event.config, None, event.reference)
        data = dict(actor=obj.actor, event=stamp(event), timestamp=now().isoformat())
        ref = "local.audit." + checksum(data)
        persist(rt.receipt_path(ref), data)
        require(read_record(rt.receipt_path(ref)) == data, "Lost activation audit")
        return c.AuditReceipt(ref=ref, event=event)



def sql_bounds(sql, key, batch):
    import re

    native = sql.split("\nSELECT ")
    require(len(native) == 2, "Unexpected SQL plan")
    body = native[1].replace(chr(96), "")
    select, sep, tail = body.partition("\nFROM ")
    require(sep and not re.search(r"(?i)\b(SELECT|JOIN|UNION|FROM|SUM|AVG|COUNT)\b|;", select)
            and "v1.value AS " in select, "No direct result projection")
    conditions = [f"'{key}' = v1.result_id", f"'{batch}' = v1.observation_batch"]
    require(any(tail == "metric_results v1\nWHERE (" + " AND ".join(order) + ")\nLIMIT 2"
                for order in (conditions, reversed(conditions))), "Different SQL restrictions")


class Run(Runtime):
    def independent(self):
        """One-time independent source audit. Never called by the result service."""
        self.scope.check()
        db = mg.connections(self.active, False)
        seed = mg.build_rows(self.manifest["observation"])
        names = ("customer_orders", "atp_commitments", "metric_results")
        with db("metrics_ro") as conn, conn.cursor() as cursor:
            conn.start_transaction(consistent_snapshot=True, isolation_level="REPEATABLE READ", readonly=True)
            rows = mg.read_new_rows(cursor, db.domains["metrics_ro"][0], seed, names)
        with self.channels("erp_result_ro") as conn, conn.cursor() as cursor:
            origin = mg.read_new_rows(cursor, self.channels.domains["erp_result_ro"][0], seed, ("metric_results",))
        require(origin["metric_results"] == rows["metric_results"], "Result lineage mismatch")
        request = self.data["scenarios/scenarios"]["SC-01"]
        row, = rows["metric_results"]
        detail = mg.scenarios.delivered_otd(rows, request)
        actual = mg.scenarios.direct_otd(rows["metric_results"], request, authorized_scope=row["contributor_scope"])
        expected = self.data["scenarios/independent-oracle"]["SC-01"]
        require(detail == {k: v for k, v in expected.items() if k != "detail_reads_for_direct"}
                and actual == detail["value"] and detail["denominator"] == row["eligible_count"]
                and row["qualified_count"] == detail["denominator"] - len(detail["late"])
                and row["observed_at"] == "2026-07-02 00:00:00"
                and row["observation_batch"] == "t04-otd-20260702-v1", "Different result observation")
        coverage = self.data["business_data/coverage"]["source_tables"]
        ledger = {}
        for name in names:
            require(coverage[name]["rows"] == len(rows[name]), "Incomplete coverage")
            ledger[name] = dict(count=len(rows[name]), content=checksum(rows[name]), coverage=checksum(coverage[name]))
        contributors = []
        for order, winner in zip(detail["eligible"], detail["winning"], strict=True):
            parents = [r for r in rows["customer_orders"] if r["order_id"] == order]
            versions = [r for r in rows["atp_commitments"] if r["order_id"] == order]
            require(len(parents) == 1 and any(r["commitment_id"] == winner for r in versions), "Contributor gap")
            contributors.append(dict(order=order, winner=winner, late=order in detail["late"],
                                     content=checksum([parents, versions])))
        self.scope.check()
        return dict(row=row, contributors=contributors, tables=ledger, metric=stamp(self.ref), timezone="UTC",
                    scope=self.mapping_body, release=self.release.approval_ref, authorization=self.base)

    def query(self, row):
        return projection.projection(self.config, self.value, row["result_id"], "observation_batch",
                                     row["observation_batch"])

    def parse(self, row, iri, response, before, session, submitted):
        sql = host.reformulation(session, submitted, before)
        sql_bounds(sql, row["result_id"], row["observation_batch"])
        values = projection.row_values(response, self.value, iri)
        scale = self.b2.get(self.e, self.ref.key(), revision=self.ref.revision).definition.expression.decimal_places
        value = projection.verify_row(values, row, amount="value", instant="observed_at", scale=scale)
        return value, dict(submitted=submitted, sql=fingerprint(sql), row=checksum(values))

    def validate(self):
        self.runtime()
        state = self.status()
        require(state.status == "PREPARED", "Inspect runtime before validation")
        with self.preparing():
            host.check_components()
            require(self.c2.export_candidate(self.e, self.config.ref) == self.config, "Candidate changed")
            audit = self.independent()
            if not path("snapshot").exists():
                persist(path("snapshot"), audit)
            require(self.record("snapshot") == audit, "Different source snapshot")
            row = audit["row"]
            session = host.session_for(self.config)
            iri, query = self.query(row)
            submitted = fingerprint(query)
            before = set(host.receipts(session["session"], submitted))
            response = host.adapter(None, rt.LIMITS, self.config)._fetch(host.endpoint(session), query, rt.LIMITS.timeout)
            _, proof = self.parse(row, iri, response, before, session, submitted)
            body = dict(config=stamp(self.config.ref), session=session["session"], snapshot=checksum(audit), probes=[proof])
            file = host.artifact(host.PROOF, self.config)
            if not file.exists():
                persist(file, body)
            require(read_record(file) == body, "Deployment probe differs")
            print("snapshot", checksum(audit), "probes", proof)
            adapter = host.adapter(host.LocalDeployment(self.config), rt.LIMITS)
            check_serial(self.active.instance)
            status = self.service(adapter).validate_runtime_config(self.e, self.config.ref)
            require(status.status == "VALIDATED" and status == self.status(), "Not validated")
            print("VALIDATED", status.binding.readonly_identity_ref, checksum(stamp(status.binding)))

    def deployed(self):
        self.runtime()
        self.deployment = host.LocalDeployment(self.config)
        self.adapter = host.adapter(self.deployment, rt.LIMITS)
        self.c2 = self.service(self.adapter)
        self.status_row = self.status()
        require(self.status_row.status in ("VALIDATED", "ACTIVE"), "Deployment unavailable")
        self.binding = self.status_row.binding
        self.connection = self.observe(self.e, self.slot).connection
        self.adapter.verify_binding(self.config, self.connection, self.binding)
        self.snapshot = self.record("snapshot")
        require(self.deployment.proof["snapshot"] == checksum(self.snapshot)
                and self.snapshot["authorization"] == self.base and self.snapshot["metric"] == stamp(self.ref)
                and self.snapshot["scope"] == self.mapping_body and self.snapshot["release"] == self.release.approval_ref,
                "Unverified source")
        self.activation_body = dict(self.prepare_body, deployment=stamp(self.binding), snapshot=checksum(self.snapshot))
        self.confirmation = "local.activate." + checksum(self.activation_body)

    def activated(self):
        self.accepted("activate", self.activation_body)
        ref = self.status_row.activation_event_ref
        data = read_record(rt.receipt_path(ref))
        event = data["event"]
        require(self.status_row.status == "ACTIVE" and "local.audit." + checksum(data) == ref
                and data["actor"] == self.actor == event["actor_ref"] and event["kind"] == "ACTIVATION_AUTHORIZED"
                and event["config"] == stamp(self.config.ref) and event["reference"] == self.confirmation
                and event["dependency_digest"] == checksum(stamp(self.config.dependencies)), "Wrong activation receipt")
        return True

    def activate(self):
        self.deployed()
        if self.status_row.status == "VALIDATED":
            body = self.activation_body
            self.confirm("activate", body, f"仅激活独立 {TARGET}，代 1、当前空 → 修订 1。\n"
                         f"配置 {self.config.ref.digest}\n部署 {checksum(stamp(self.binding))}\n"
                         f"身份 {self.binding.readonly_identity_ref}，已验证仅结果键和批次。\n"
                         "允许本机 C2 激活、记录持久回执和失效控制。无班次切换，正式来源和结果查询另批。")
            with self.policy.window(("c2.activate",), lambda: self.accepted("activate", body, writing=True)):
                check_serial(self.active.instance)
                self.allow("activate")
                require(self.status() == self.status_row, "Current changed")
                self.status_row = self.service(self.adapter).activate_runtime_config(
                    self.e, self.config.ref, expected_current=None, confirmation=self.confirmation)
                require(self.status() == self.status_row, "Activation needs readback")
        self.activated()
        print("ACTIVE", self.status_row.activation_event_ref)



class Result(Run):
    def source(self, issue=False):
        self.deployed()
        self.activated()
        self.row = self.snapshot["row"]
        selection, requested, _ = mg.proposal(self.ref, self.data)
        self.selection = selection
        self.requested = requested.model_copy(update={"arguments": tuple(sorted(requested.arguments, key=lambda x: x.name))})
        self.metric = self.effective(self.e, self.ref)
        self.resource_ref = b.MetricResourceRef(
            source_id=self.resource.source_id, source_revision=self.resource.source_revision,
            resource_id=self.resource.resource_id, resource_revision=self.resource.revision,
            mapping_id=TARGET, mapping_revision=self.release.revision)
        contributors = self.snapshot["contributors"]
        self.scopes = frozenset("contribution/" + item["order"] + "/" + item["winner"] for item in contributors)
        require(len(self.scopes) == len(contributors) == self.row["eligible_count"]
                and sum(not i["late"] for i in contributors) == self.row["qualified_count"], "Incomplete contributor set")
        self.proof = checksum(self.snapshot)
        self.metric_scope = f"{self.ref.key().scope()}/version/{self.ref.revision}"
        self.target = c.MaterializedResultTarget(resource=self.resource_ref, mapping_release_ref=self.release.approval_ref,
                                                  mapping_digest=self.config.dependencies.mapping_digest,
                                                  result_key=self.row["result_id"], batch_ref=self.row["observation_batch"])
        if issue and not path("source").exists():
            require(self.independent() == self.snapshot, "Different independent audit")
            issued = now()
            binding = self.binding_at(issued)
            body = self.source_body(binding)
            self.confirm("source", body, "本人担任本机数据及专业负责人，批准固定来源快照与完整贡献，唯一 RESULT。\n"
                         f"otd@1 {OTD}\n物化 otd-be11-v1-candidate 等价，PERCENT = %。\n"
                         f"{self.target.result_key} · {self.target.batch_ref} · 2026-07-02 00:00 UTC\n"
                         "P-N / STRATEGIC 2026 年 6 月承诺日。SO-001 至 004 全部贡献，004 延期。\n"
                         f"快照 {self.proof}\n{self.resource_ref.resource_id}@1 → {self.release.approval_ref}\n"
                         f"精确绑定 {b.fingerprint(binding)}\n有效至 {self.auth.expiry.isoformat()}，运行授权另批。")
            self.accepted("source", body, writing=True)
            persist(path("binding"), stamp(binding))
        self.bound = b.MetricSourceBinding.model_validate_json(json.dumps(self.record("binding")))
        require(self.bound == self.binding_at(self.bound.reviewed.valid_from), "Different binding")
        self.source_consent()
        self.permission = dict(activation=self.activation_body, source=b.fingerprint(self.bound),
                               scopes=sorted(self.scopes), metric=self.metric_scope, action="c2.result.read")
        if issue and not path("query").exists():
            self.confirm("query", self.permission, "仅向上列 Windows 用户和本机应用双身份授予本期结果直读及回执验证。\n"
                         f"{self.target.result_key} · {self.target.batch_ref}\n"
                         + "\n".join(sorted(self.scopes))
                         + f"\nC2 {self.config.ref.digest}\n仅此切片及全贡献，允许重复测试及拒绝验证。"
                         f"截至 {self.auth.expiry.isoformat()}，可用 05i-query.revoked 撤销。")
        self.permitted()
        self.auth.allow("b2.source.read", "b2.definition", self.metric_scope,
                        f"{self.metric_scope}/{self.ref.digest}/{selection.mode}/{selection.binding_id}")
        self.policy.reads["c2.result.read"] = self.permitted
        self.auth.allow("c2.result.read", "c2.result", self.metric_scope, *self.scopes)
        self.allow("query")
        from cognitive_platform.domains.b_cognition.b2_service import MetricSourceReader

        reader = MetricSourceReader(identities=self.auth, policy=self.scope, store=self.stored,
                                    effective=self.effective, approved_digest=self.approved, coverage=self.coverage)
        self.planner = mg.service(self.active, self.db, self.scope, reader)
        print("approved source", b.fingerprint(self.bound), self.proof, "contributors", len(self.scopes))

    def issue(self):
        self.source(issue=True)
        self.plan(self.e, self.requested)
        print("RESULT plan verified")

    def binding_at(self, start):
        definition = self.b2.get(self.e, self.ref.key(), revision=1).definition
        policy = b.MetricSlicePolicy(inputs=definition.expression.inputs, period_field=definition.expression.period.field,
                                     **self.requested.model_dump(exclude={"arguments", "observed_at"}))
        source = b.MetricResultSource(resource=self.resource_ref, result_slice=self.requested, contribution_proof_ref=self.proof)
        review = b.ReviewedMetricSource(reference=self.ref, selection=self.selection, policy=policy,
                                        review_ref="local.source." + self.proof[:48], valid_from=start,
                                        valid_until=self.auth.expiry, source=source)
        return b.MetricSourceBinding(metric=self.metric, reviewed=review, generations=((TARGET, self.release.generation),))

    def source_body(self, binding):
        return dict(binding=b.fingerprint(binding), snapshot=self.proof, target=stamp(self.target),
                    release=self.release.approval_ref, role="SOURCE_OWNER", time_role=self.row["time_role"],
                    source_version=self.row["metric_revision"], source_unit=self.row["unit"], unit=self.requested.unit)

    def source_consent(self):
        require(self.record("snapshot") == self.snapshot and self.proof == checksum(self.snapshot)
                and self.record("binding") == stamp(self.bound)
                and self.bound.reviewed.valid_from <= datetime.fromisoformat(self.record("source")["issued"]),
                "Invalid source record")
        return self.accepted("source", self.source_body(self.bound))

    def permitted(self):
        return self.source_consent() and self.accepted("query", self.permission)

    def stored(self, evidence, ref):
        if evidence is self.e and ref == self.ref and self.permitted():
            return self.bound
        raise AuthorizationDenied()

    def approved(self, evidence, review):
        if evidence is self.e and review == self.bound.reviewed.review_ref and self.source_consent():
            return self.record("source")["body"]["binding"]
        raise AuthorizationDenied()

    def coverage(self, evidence, context, binding, requested):
        if (evidence is not self.e or context != self.auth.authenticate(evidence) or binding != self.bound
                or requested != self.requested or not self.permitted()):
            raise AuthorizationDenied()
        self.authorize_contributors()
        release = self.published()
        ready = self.c1.relation_readiness(evidence, **stamp(self.resource))
        require(ready.availability_ref == self.config.dependencies.resources[0].availability_ref, "Resource unavailable")
        return b.MetricCoverage(binding_digest=b.fingerprint(binding), requested=requested, user=context.user.subject,
                                client=context.client.subject, client_kind=context.client.kind.value,
                                releases=((self.resource_ref, release.generation),), valid_until=self.auth.expiry,
                                contributions=self.proof)

    def authorize_contributors(self):
        AccessControl(self.auth, self.policy).authorize(self.e, AccessRequest(
            "c2.result.read", "c2.result", self.scopes | {self.metric_scope}))

    def plan(self, evidence, requested):
        plan = self.planner.plan_metric_acquisition(evidence, self.ref, self.selection, requested)
        require(plan.source == self.bound.reviewed.source and plan.snapshot.digest == OTD
                and plan.review_ref == self.bound.reviewed.review_ref and not plan.dependencies, "Not RESULT")
        return plan

    def request(self, call_id):
        plan = self.plan(self.e, self.requested)
        return c.ReviewedResultRequest(config=self.config.ref, call_id=call_id, metric=self.ref,
                                       binding_id=plan.selection.binding_id, requested_slice=plan.requested_slice)


    def execution(self):
        self.source()
        self.results = Ports(self)
        self.c2 = self.service(self.adapter, self.results)

    def query_result(self):
        self.execution()
        req = self.request("result." + uuid4().hex)
        print("request", req.call_id, req.request_digest, flush=True)
        result = self.c2.execute_reviewed_result(self.e, req)
        require(self.results.reads == self.results.saved == 1 and self.results.checked == 3,
                "Wrong execution counts")
        require(self.verify_receipt(req) == result.evidence_ref and result.value == self.row["value"],
                "Result and receipt differ")
        self.runtime_db.check()
        print("reads", self.results.reads, "receipts", self.results.saved, "checks", self.results.checked)
        return result

    def verify_receipt(self, request):
        self.activated()
        self.authorize_contributors()
        data = self.record(receipt_name(request.call_id))
        event = c.ResultEvidence.model_validate_json(json.dumps(data["event"]))
        proof = data["proof"]
        receipt = data["native"]
        require(receipt.startswith("05e-sql-" + fingerprint(self.deployment.row["session"] + proof["submitted"]) + "-")
                and receipt.endswith(".dpapi") and (STORE / receipt).parent == STORE, "Invalid receipt")
        raw = read_record(STORE / receipt)
        sql_bounds(raw["sql"], self.target.result_key, self.target.batch_ref)
        require(raw["session"] == self.deployment.row["session"] and raw["submitted"] == proof["submitted"]
                and fingerprint(raw["sql"]) == proof["sql"] and fingerprint(self.query(self.row)[1]) == proof["submitted"]
                and proof["row"] == self.deployment.proof["probes"][0]["row"], "Bad SQL evidence")
        approval = self.approval(request)
        require(event.approval_digest == checksum({**approval.model_dump(mode="json", exclude={"contribution_scopes"}),
                                                   "contribution_scopes": sorted(approval.contribution_scopes)})
                and data["request"] == stamp(request) and event.call_id == request.call_id
                and event.context_digest == self.actor and event.request_digest == request.request_digest
                and data["binding"] == stamp(self.binding) and event.config == self.config.ref
                and event.deployment_digest == projection.deployment_digest(self.config, self.binding)
                and event.review_ref == self.bound.reviewed.review_ref and event.contribution_ref == self.proof
                and event.value_digest == checksum(self.row["value"]) and data["permission"] == self.permission
                and event.read_ref == "read." + checksum([proof, receipt])
                and approval.valid_from <= event.observed_at <= now() < approval.valid_until, "Unverified receipt")
        return "local.result." + checksum(data)

    def approval(self, request):
        return c.ReviewedResultApproval(
            request_digest=request.request_digest, context_digest=self.actor, target=self.target,
            review_ref=self.bound.reviewed.review_ref, contribution_ref=self.proof,
            contribution_scopes=self.scopes, value_digest=checksum(self.row["value"]),
            valid_from=self.bound.reviewed.valid_from, valid_until=self.bound.reviewed.valid_until)

    def readback(self, call_id):
        self.execution()
        request = self.request(call_id)
        print("verified", call_id, self.verify_receipt(request))
        self.denied(request)
        print("duplicate call blocked without a read")

    def denied(self, request):
        try:
            self.c2.execute_reviewed_result(self.e, request)
        except (c.C2Error, AuthorizationDenied) as error:
            require(self.results.reads == self.results.saved == 0, "Unexpected read")
            return getattr(error, "code", type(error).__name__)
        raise ValueError("Unexpected disclosure")

    def negatives(self):
        self.execution()
        request = self.request("deny." + uuid4().hex)
        for principal in (self.auth.user, self.auth.app):
            policy = self.auth.policy[principal]
            key = ("c2.result.read", "c2.result")
            original = policy[key]
            policy[key] -= {sorted(self.scopes)[-1]}
            try:
                print("partial", principal.kind.value, self.denied(request))
                try:
                    self.plan(self.e, self.requested)
                except (b.B2Error, AuthorizationDenied):
                    pass
                else:
                    raise ValueError("Partial contribution plan")
            finally:
                policy[key] = original
        for label, value in (("metric", self.ref.model_copy(update={"revision": 2})),
                             ("binding_id", "unapproved"),
                             ("requested_slice", self.requested.model_copy(update={"unit": "ratio"}))):
            print(label, self.denied(request.model_copy(update={label: value})))
        require(self.status() == self.status_row, "Pointer changed")
        print("result reads", self.results.reads, "receipts", self.results.saved)


def receipt_name(call_id):
    return "result-" + fingerprint(call_id)


class Ports:
    """One invocation, three independent verification checkpoints. No access to detail credentials."""

    def __init__(self, local):
        self.local = local
        self.reads = self.saved = self.checked = 0

    def resolve(self, evidence, context, request):
        obj = self.local
        if (evidence is not obj.e or context != obj.auth.authenticate(evidence)
                or request.config != obj.config.ref or request.metric != obj.ref
                or request.binding_id != obj.selection.binding_id or request.requested_slice != obj.requested
                or not obj.permitted() or not obj.activated()):
            raise AuthorizationDenied()
        if path(receipt_name(request.call_id)).exists() and not self.saved:
            raise AuthorizationDenied()
        if self.checked and self.request != request:
            raise AuthorizationDenied()
        obj.plan(evidence, request.requested_slice)
        self.request = request
        self.checked += 1
        return obj.approval(request)

    def read(self, evidence, context, request, target, binding, *, timeout):
        obj = self.local
        require(request == self.request and target == obj.target and binding == obj.binding
                and context == obj.auth.authenticate(evidence) and not self.reads, "Unexpected result read")
        obj.authorize_contributors()
        iri, query = obj.query(obj.row)
        submitted = fingerprint(query)
        session = obj.deployment.row
        before = set(host.receipts(session["session"], submitted))
        self.reads += 1
        response = obj.adapter.execute(obj.config, obj.connection, binding, CompiledQuery(query, (), 2), timeout=timeout)
        observed = now()
        value, self.proof = obj.parse(obj.row, iri, response, before, session, submitted)
        native, = set(host.receipts(session["session"], submitted)) - before
        self.receipt = native.name
        require(self.proof["row"] == obj.deployment.proof["probes"][0]["row"], "Deployment drift")
        actual = c.MaterializedResultRow(target=target, metric=obj.ref, slice_digest=request.slice_digest, value=value)
        self.read_ref = "read." + checksum([self.proof, self.receipt])
        return c.MaterializedResultRead(request_digest=request.request_digest, context_digest=obj.actor,
                                        deployment_digest=projection.deployment_digest(obj.config, binding),
                                        contribution_ref=obj.proof, read_ref=self.read_ref, observed_at=observed,
                                        complete=True, rows=(actual,))

    def record(self, evidence, context, event):
        obj = self.local
        require(self.checked == 2 and not self.saved and context == obj.auth.authenticate(evidence)
                and event.request_digest == self.request.request_digest and event.read_ref == self.read_ref
                and event.call_id == self.request.call_id, "Different event")
        obj.authorize_contributors()
        data = dict(event=stamp(event), permission=obj.permission, proof=self.proof, binding=stamp(obj.binding),
                    native=self.receipt, request=stamp(self.request))
        file = path(receipt_name(event.call_id))
        require(not file.exists(), "Duplicate call")
        persist(file, data)
        ref = obj.verify_receipt(self.request)
        require(ref == "local.result." + checksum(data), "Different receipt")
        self.saved += 1
        return c.ResultEvidenceReceipt(ref=ref, event=event)


class ExecutionCounts:
    """Local acceptance instrumentation. Keep counts only, never record statements or parameters."""

    def __init__(self):
        self.details = self.recalculations = self.ontop = self.readiness = self.direct = 0

    def observe(self, frame, event, arg):
        if event != "call":
            return
        code = frame.f_code
        if code in (mg.scenarios.delivered_otd.__code__, mg.scenarios.direct_otd.__code__, Run.independent.__code__):
            self.recalculations += 1
        if code is host.OntopAdapter._fetch.__code__:
            self.ontop += 1
        if code.co_name == "execute" and frame.f_globals.get("__name__", "").startswith("mysql.connector."):
            sql = frame.f_locals.get("operation")
            if not isinstance(sql, str):
                return
            statement = sql.lower().replace(chr(96), "")
            if "customer_orders" in statement or "atp_commitments" in statement:
                self.details += 1
            if "from cognitive_platform_data.metric_results" in statement or "from metric_results" in statement:
                if statement.endswith(("limit 0", "limit 1")) and statement.startswith(("select 1 ", "select * ")):
                    self.readiness += 1
                else:
                    self.direct += 1


def measured_result():
    import sys

    counts = ExecutionCounts()
    previous = sys.getprofile()
    sys.setprofile(counts.observe)
    try:
        result = Result().query_result()
    finally:
        sys.setprofile(previous)
        print("runtime counters", vars(counts))
    require(counts.ontop == 1 and counts.details == counts.recalculations == counts.direct == 0
            and counts.readiness > 0, "Review observed access counts")
    print("RESULT", result.value, "%", result.evidence_ref)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("review", "verify", "inspect", "prepare_reads", "register", "publish", "mapping", "runtime", "prepare", "serve", "validate", "activate", "deployed", "issue", "source", "query_result", "negatives", "readback"))
    parser.add_argument("--confirm-local-development", action="store_true", required=True)
    parser.add_argument("--call-id")
    args = parser.parse_args()
    mode = args.mode
    if mode == "serve":
        Runtime().serve()
        return
    with daily.serialized():
        if mode == "query_result":
            return measured_result()
        local = Result()
        if mode == "readback":
            local.readback(args.call_id)
        elif mode == "inspect":
            asset, event = local.state()
            print("asset", asset, "event", event.revision if event else None,
                  "evidence", [name for name in ("definition", "decision", "head") if path(name).exists()])
            print("B2", sorted(grants(local.db, "b2")), "A6", sorted(grants(local.active.read, "a6")))
        else:
            getattr(local, mode)()


if __name__ == "__main__":
    main()
