"""Reviewed P2 metric installation. Read only the fixed, keyed demo windows over private C2."""
import argparse
from datetime import date, timedelta
from decimal import Decimal
import json
from types import SimpleNamespace
from uuid import uuid4

from app import metric_program
from cognitive_platform import abc_provider as abc
from cognitive_platform.a5_publish_enable import PublicationConfirmations
from cognitive_platform.domains.a_assets.a4_model import ContextReference
from cognitive_platform.domains.a_assets.a5_service import C1StructureReader
from cognitive_platform.domains.b_cognition.b2_model import MetricSlice
from cognitive_platform.domains.b_cognition.b2_reviews import ReviewGrant
from cognitive_platform.domains.b_cognition.metric_drafts import MetricBase, MetricForm, MetricSave
from cognitive_platform.domains.b_cognition.metric_program import MetricResourceRef, WindowProof, Part
from cognitive_platform.domains.b_cognition.metric_reviews import canonical, checksum
from cognitive_platform.domains.b_cognition.workbench_input import Publish
from cognitive_platform.domains.c_resources.c1_inputs import Selection
from cognitive_platform.domains.c_resources.c2_query import compile_query, normalize
from cognitive_platform.shared.errors import AuthorizationDenied

from . import initialize as init, v2
from .local_v2_assets import WorkbenchHost, STORE, DOMAIN, unavailable
from .local_v2_runtime import Release, ac, rt, ot, TARGETS
from .validation.checks import require

LIMITS = rt.Limits(15, 64, 131072, 10, 64)
LABELS = dict(plant_id="工厂", item_id="物料", storage_location="库位", po_id="采购行",
              prod_order_id="工单", order_id="客户订单", customer_grade="客户等级")


class Metrics(WorkbenchHost):
    def setup(self, group, *, release=None, catalog=None):
        self.release = r = release or Release(self)
        r.run("verify", group)
        cfg = self.cfg = r.configs[group]
        e = self.evidence
        self.allow("c2.query", "c2.runtime", "a1/asset/" + self.model_asset, "a5/mapping/" + cfg.ref.key.mapping_id)
        closed = SimpleNamespace(resolve=unavailable, record=unavailable, load=unavailable)
        connect = self.connect
        b2 = lambda: connect("b2")
        p = self.p = abc.build_abc_providers(
            connections=abc.AbcConnections(lambda: connect("a123"), unavailable, lambda: connect("a5"),
                                           lambda: connect("a6"), lambda: connect("b1"),
                                           lambda: connect("c1"), lambda: connect("c2")),
            identity_provider=self, policy_provider=self, reviewer_verifier=self, responsibility_directory=self,
            discovery_scope=self, structure_reader=C1StructureReader(r.c1, selection_scope=r.editor.selection_scope),
            resource_readiness=rt.C1Readiness(r.c1), deployment_resolver=r, ontop_transport=ot.PrivateTransport(cfg),
            confirmation_authority=PublicationConfirmations(self), scope_authority=closed, audit_port=closed,
            c2_limits=LIMITS, resource_workbench=r.resources,
            mapping_workbench=abc.MappingDependencies(lambda _: (cfg.ref.key.mapping_id,), closed, closed),
            **(catalog or dict(b2=abc.B2Dependencies(b2, SimpleNamespace(read_approval=lambda *_: None)))),
            model_workbench=abc.ModelWorkbenchDependencies(b2, lambda _: DOMAIN, lambda *_: "供应链演示负责人",
                                                           self.trace.append),
            metric_workbench=True, metric_authority=self, program_support=metric_program, window_ports=self)
        self.wb = p.metric_workbench
        self.forms, self.specs, self.windows = {}, {}, {}
        files, _, self.data, _, catalog, _ = v2.compile_package()
        self.tables = catalog[group]["tables"]
        ref = cfg.ref.key.mapping_id
        snapshot = r.a5.get(e, ref, revision=1, check_structure=True)
        for code, spec in json.loads(files["knowledge/metrics.json"]).items():
            if spec["group"] != group:
                continue
            table = spec["table"]
            root, = (i for i in snapshot.candidate.items if i.item_id == table)
            resource, = (v for v in snapshot.candidate.resources if v.resource_id == root.resource_id)
            key = dict(resource_id=resource.resource_id, resource_revision=resource.revision,
                       source_id=resource.source_id, source_revision=resource.source_revision)
            spec["resource"] = MetricResourceRef(**key, mapping_id=ref, mapping_revision=1)
            mapping = dict(mapping_id=ref, revision=1, generation=1, mapping_digest=cfg.dependencies.mapping_digest)
            source = spec["form"]["source"]
            if source["mode"] == "FACTS":
                source.update(mappings=[mapping])
            else:
                structure = r.editor.structure(e, Selection(**key))
                source.update(mapping=mapping, resource=dict(**key, digest=structure["digest"]))
            form = MetricForm.model_validate(spec["form"])
            self.forms[code] = form
            self.specs[checksum(canonical(form))] = spec

    def grant(self, principal, request):
        grant = super().grant(principal, request)
        if grant:
            return grant
        if principal not in (self.user, self.app) or not self.authenticate(self.evidence):
            return None
        from cognitive_platform.domains.g_governance.access_control import Grant
        if request.action == "b2.source.read" or (self.writing and request.action == "b2.source.review"):
            if all(s.startswith(("b2/metric/", "b2/domain/supply-chain")) for s in request.scope):
                return Grant(principal, request.action, request.resource, request.scope)
        if request.action in ("c2.fact.read", "c2.result.read"):
            for proof in self.windows.values():
                if request.action != ("c2.fact.read" if proof.mode == "FACTS" else "c2.result.read"):
                    continue
                scopes = set(proof.collections[0].scopes)
                extra = request.scope - scopes
                if scopes <= request.scope and len(extra) == 1 and next(iter(extra)).startswith(("c2/plan/", "b2/metric/")):
                    return Grant(principal, request.action, request.resource, request.scope)
        return None

    def grant_for(self, evidence, ref, purpose, scope):
        if not (self.authenticate(evidence) and self.writing and ref.kind == "METRIC" and ref.revision == 1
                and purpose in ("DEFINITION", "RESULT", "FACTS") and scope):
            raise AuthorizationDenied()
        now = ac.now()
        return ReviewGrant(reference=ref, reviewer=checksum(self.user.subject), client=checksum(self.app.subject),
                           client_kind="application", scope=scope, issued=now, deadline=now + timedelta(minutes=5),
                           expires=now + timedelta(days=365))

    def authorized(self, evidence, event):
        grant = event.grant
        return bool(self.authenticate(evidence) and grant.reference.kind == "METRIC"
                    and grant.reference.revision == 1 and grant.reviewer == checksum(self.user.subject)
                    and grant.client_kind == "application" and grant.client == checksum(self.app.subject)
                    and checksum(event.form_json) in self.specs)


    def snapshot(self, evidence, spec, fields):
        table, cfg = spec["table"], self.cfg
        obj = self.tables[table]
        pk = obj["key"]
        context = self.authenticate(evidence)
        rt.AccessControl(self, self).authorize(evidence, rt.AccessRequest("c2.query", "c2.runtime", frozenset((
            "a1/asset/" + self.model_asset, "a5/mapping/" + cfg.ref.key.mapping_id))))
        stamp = {"inventory": "last_updated", "purchase_orders": "observed_at"}.get(table)
        keys = {obj["template"].format(**{pk: row[pk]}): row for row in self.data[table]
                if not stamp or row[stamp] in ("2026-04-02 08:00:00", "2026-06-01 00:00:00")}
        columns = {v.split(".")[1] for v in fields.values()} if fields else {
            "value", "period_start", "plant_id", "customer_grade", "qualified_count", "eligible_count",
            "observation_batch", "unit"}
        if stamp:
            columns.add(stamp)
        rows = {iri: {pk: row[pk]} for iri, row in sorted(keys.items())}
        deployment = self.release.deployments[cfg.ref.digest]
        adapter = ot.adapter(deployment, LIMITS)
        for col in sorted(columns):
            item = table + "." + col
            query = rt.Query(object_item=table, field_item=item)
            request = rt.QueryRequest(config=cfg.ref, call_id="p2.review", query=query)
            scope = rt.Scope(request, context, "p2.window", self.expiry, tuple(keys))
            compiled = compile_query(cfg, query, scope, LIMITS)
            payload = adapter._fetch(ot.endpoint(deployment.row), compiled.sparql, LIMITS.timeout)
            data = normalize(payload, compiled, edge=False)
            require(len(data) == len(keys) and {r["subject"].value for r in data} == keys.keys(), "Incomplete " + item)
            typ, = (field["datatype"] for field in obj["fields"] if field["column"] == col)
            for record in data:
                iri, value = record["subject"].value, record["value"].value
                expected = str(keys[iri][col])
                if typ in ("decimal", "integer"):
                    require(Decimal(value) == Decimal(expected), "Wrong " + item)
                else:
                    require(value.replace("T", " ", 1).split(".")[0] == expected if typ == "dateTime"
                            else value == expected, "Wrong " + item)
                rows[iri][item if fields else col] = value
        return list(rows.values())

    def prove(self, evidence, form, config):
        digest = checksum(canonical(form))
        require(config == self.cfg.ref and digest in self.specs, "Unapproved metric")
        if digest in self.windows:
            return self.windows[digest]
        spec = self.specs[digest]
        table = spec["table"]
        result = form.source.mode == "RESULT"
        fields = {}
        checks = self.wb.check(evidence, form)
        require(not checks["issues"], str(checks["issues"]))
        if not result:
            for f in checks["fields"]:
                match, = f["mapping_candidates"]
                fields[f["path"]] = match["item_id"]
        rows = self.snapshot(evidence, spec, fields)
        pk = self.tables[table]["key"]
        scopes = tuple(table + "/" + row[pk] for row in rows)
        part = Part(name=table, resource=spec["resource"], keys=(pk,), fields=fields, scopes=scopes,
                    count=len(rows), coverage=rt.digest([config.digest, scopes, rows]), content_digest=rt.digest(rows))
        labels = {"d" + str(i): LABELS[col] for i, col in enumerate(spec["axes"])}
        role = "COMMITTED_DATE" if result else "REQUESTED_DATE" if table == "customer_orders" else "SNAPSHOT"
        requested = MetricSlice(date_role=role, grain="month" if result else "row", unit=form.unit,
                                start=date(2026, 6 if result else 4, 1), end=date(2026, 7 if result else 9, 1))
        proof = WindowProof(form_digest=digest, mode=form.source.mode, config_asset=self.model_asset,
                            config_revision=1, config_digest=config.digest, requested=requested,
                            observation="t04-sc-p2-mixed-v2", batch=form.source.batch if result else table,
                            period="MONTH" if result else "WHOLE", labels=labels, collections=(part,),
                            groups=((), *((k,) for k in labels), tuple(labels)[:2], tuple(labels)) if len(labels) > 2
                            else ((), ("d0",), ("d1",), tuple(labels)), filters=tuple(labels),
                            valid_until=ac.now().replace(year=2027, month=12, day=26, hour=0, minute=0,
                                                         second=0, microsecond=0))
        self.windows[digest] = proof
        print("checked", form.name, len(rows), flush=True)
        return proof

    def current(self, evidence, proof):
        if not self.authenticate(evidence) or proof.form_digest not in self.specs or proof.valid_until <= ac.now():
            return False
        spec = self.specs[proof.form_digest]
        return self.prove(evidence, MetricForm.model_validate(spec["form"]), self.cfg.ref) == proof

    def read(self, evidence, request):
        from cognitive_platform.domains.b_cognition.b2_model import fingerprint
        proof, = (p for p in self.windows.values() if fingerprint(p) == request.review_ref)
        require(request.config == self.cfg.ref and self.current(evidence, proof), "Stale metric")
        part, = proof.collections
        rows = self.snapshot(evidence, self.specs[proof.form_digest], part.fields)
        return dict(request_digest=request.request_digest, complete=True, batch=proof.batch,
                    observation=proof.observation, collections={part.name: rows})

    def record(self, evidence, request, record):
        require(self.authenticate(evidence) and request.config == self.cfg.ref, "Unexpected request")
        ref = "p2.window." + uuid4().hex
        ac.persist(self.receipt_dir / (ref + ".dpapi"), dict(**record, operator=self.binding["operator"]))
        return dict(**record, evidence_ref=ref)

    def install(self, code, form, mode):
        e, wb = self.evidence, self.wb
        print("Inspect", code, flush=True)
        self.prove(e, form, self.cfg.ref)
        if mode == "check":
            return
        key = "p2-metric-" + code
        receipt = self.receipt_dir / (key + ".dpapi")
        if not receipt.exists() and self.writing:
            doc = wb.save(e, MetricSave.model_validate(form.model_dump(exclude_none=True)),
                          key=key + "-save", rid=uuid4().hex)
            result = wb.publish(e, Publish(draft_id=doc["draft_id"], expected_draft_revision=doc["draft_revision"]),
                                key=key + "-publish")
            ac.persist(receipt, result["base"])
        base = MetricBase.model_validate(ac.read_record(receipt))
        view = wb.read(e, base)
        require(view["executable"] and MetricForm.model_validate(view["form"]) == form, "Wrong definition")
        self.ids.add(base.asset_id)
        bundle = self.p.a4.get_context_bundle(e, abc.ContextQuery((ContextReference(base.asset_id),)))
        require(base.asset_id in str(bundle), "Missing A4 asset")
        print(code, base.asset_id, "EFFECTIVE", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("check", "publish", "verify"))
    parser.add_argument("group", choices=tuple(TARGETS) + ("all",))
    args = parser.parse_args()
    for group in TARGETS if args.group == "all" else (args.group,):
        host = Metrics(args.mode == "publish")
        host.setup(group)
        for code, form in host.forms.items():
            host.install(code, form, args.mode)
        if args.mode != "check":
            host.verify_catalog(host.p)
