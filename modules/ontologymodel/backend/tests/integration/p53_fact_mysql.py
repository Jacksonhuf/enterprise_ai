"""DEV_ONLY independent FACTS publication through ABC. No bootstrap, DDL or component startup."""

from datetime import UTC, datetime
from decimal import Decimal
import json
from secrets import token_hex
from time import monotonic
from types import SimpleNamespace

from fastapi.testclient import TestClient

from backend.tests.integration.p42_mapping_mysql import exercise, unused
from backend.tests.integration.p52_metric_mysql import TestAuthority
from cognitive_platform import abc_provider as abc
from cognitive_platform.a5_publish_enable import PublicationConfirmations
from cognitive_platform.composition import TrustedHttpRuntime, compose_api
from cognitive_platform.domains.a_assets.a123_model import AssetKind, ProfessionalRef
from cognitive_platform.domains.a_assets.a5_model import Candidate
from cognitive_platform.domains.a_assets.a5_service import C1StructureReader
from cognitive_platform.domains.b_cognition.b2_model import MetricFactSet, MetricResourceRef
from cognitive_platform.domains.b_cognition.metric_drafts import MetricForm
from cognitive_platform.domains.b_cognition.metric_facts import FactProof, CollectionProof
from cognitive_platform.domains.b_cognition.metric_reviews import canonical, checksum
from cognitive_platform.domains.c_resources import c2_fact_evidence as f, c2_model as c, c2_reviewed as projection
from cognitive_platform.domains.c_resources.c2_dependencies import C1Readiness
from cognitive_platform.domains.c_resources.c2_fact_ports import FactPortProviders
from cognitive_platform.domains.c_resources.c2_ontop import OntopAdapter
from cognitive_platform.domains.c_resources.c2_query import CompiledQuery
from cognitive_platform.domains.g_governance.access_control import Grant
from scripts.initialization.supply_chain import local_02_collections as sets, local_02_stock as stock


def form_for(name, model, mapping):
    def ref(key, kind="DATATYPE_PROPERTY"):
        return dict(model, source="B1", kind=kind, iri="urn:enterprise-cognitive-platform:supply-chain#" + key)

    route = dict(relation=ref("in_transit_details", "OBJECT_PROPERTY"), direction="OUTGOING",
                 target=ref("InTransitItem", "CLASS"))

    def term(name, key, *steps):
        return dict(op="SUM", id=name, unit="EA", field=dict(field=ref(key), steps=list(steps)),
                    collection="INDEPENDENT")

    left = dict(op="SUB", left=term("on_hand", "inventory_on_hand"), right=term("reserved", "inventory_reserved"))
    last = term("inbound", "in_transit_detail_quantity", route)
    last["where"] = dict(op="LE", field=dict(steps=[route], field=ref("expected_arrival")),
                         value=dict(parameter="need-date", datatype="date"))
    return dict(name=name, kind="B2_METRIC", domain=model["domain"], subject=ref("Inventory", "CLASS"),
                definition="按同一观察点计算现货减他单预留，加需求日前（含当日）已发运或已确认的在途余额。",
                unit="EA", scale=4, date_policy="NONE",
                source=dict(mode="FACTS", mappings=[mapping], expression=dict(op="ADD", left=left, right=last)))


def audit(channels):
    _, data, _ = stock.mg.inputs()
    owner = SimpleNamespace(data=data, sources=stock.Stock.sources, channels=lambda role: channels[role](role),
                            ready=lambda: None,
                            base="SC-02", mapping_body="independent", release=SimpleNamespace(approval_ref="test"))
    return stock.Stock.audit(owner)


class Owner(TestAuthority):
    def grant(self, principal, request):
        if request.action == "c2.fact.read":
            if principal == getattr(self, "restricted", None) and "inbound.IN-03" in request.scope:
                return None
            if (principal in (self.operator.user, self.operator.app) and self.authenticate(self.operator.evidence)
                    and self.proof and any(request.scope == set(p.scopes) | {f"c2/plan/b2.facts.{self.uid}/version/1"}
                                           for p in self.proof.collections)):
                return Grant(principal, request.action, request.resource, request.scope)
            return None
        if request.action == "c2.result.read":
            return None
        return super().grant(principal, request)

    def row(self, name, key, amount):
        _, pk, _ = sets.FIELDS[name]
        sl = self.requested
        return f.FactRow(key=((pk, key),), dimensions=tuple((a.name, a.value) for a in sl.arguments),
                         unit=sl.unit, grain=sl.grain, time_role=sl.date_role, effective_at=sl.observed_at,
                         business_date=datetime.fromisoformat(stock.READ["demand"]).date(),
                         value=format(Decimal(amount), ".4f"), scope=name + "." + key)

    def prove(self, evidence, form, config):
        assert self.authenticate(evidence) and config == self.host.cfg.ref and self.expected == canonical(form)
        mapping, = form.source.mappings
        parts = []
        for name, (table, pk, column) in sets.FIELDS.items():
            resource_id = stock.Stock.resource_sets[table]["facts"]
            resource, = (r for r in self.candidate.resources if r.resource_id == resource_id)
            resource = MetricResourceRef(source_id=resource.source_id, source_revision=resource.source_revision,
                                         resource_id=resource_id, resource_revision=resource.revision,
                                         mapping_id=mapping.mapping_id, mapping_revision=mapping.revision)
            root, = (i for i in self.candidate.items if i.kind == "CLASS" and i.resource_id == resource_id)
            field, = (i for i in self.candidate.items if i.kind == "DATA_PROPERTY" and i.subject == root.item_id
                      and i.column == column)
            rows = [self.row(name, k, v) for k, v in sorted(self.groups[name].items())]
            sl = self.requested
            item = MetricFactSet(name=name, resource=resource, unit=sl.unit, grain=sl.grain, time_role=sl.date_role,
                                 keys=(pk,), dimensions=tuple(a.name for a in sl.arguments))
            content = c.digest([row.model_dump(mode="json") for row in rows])
            parts.append(CollectionProof(declaration=item, item_id=field.item_id, scopes=tuple(r.scope for r in rows),
                                         coverage=c.digest([name, content]), count=len(rows), content_digest=content,
                                         keys_digest=c.digest(tuple(row.key for row in rows))))
        self.proof = FactProof(form_digest=checksum(self.expected), config_asset=config.key.asset_id,
                               config_revision=config.revision, config_digest=config.digest, requested=self.requested,
                               observation=stock.BATCH, snapshot=self.facts["content"], captured_at=self.captured,
                               valid_until=self.operator.expiry, collections=tuple(parts))
        return self.proof

    def current(self, evidence, proof):
        return bool(self.authenticate(evidence) and proof == self.proof and self.host.alive()
                    and audit(self.channels) == self.facts)

    def read(self, evidence, context, request, approval, binding, *, timeout, limits):
        assert self.authenticate(evidence) == context and binding == self.host.deployment.binding
        assert request.call_id not in self.seen
        self.seen.add(request.call_id)
        end = monotonic() + timeout
        adapter = OntopAdapter(self.host, limits, transport=self.host.transport)
        cfg, reads, checks = self.host.cfg, [], []
        cache = {}
        for plan in approval.collections:
            table, pk, column = sets.FIELDS[plan.name]
            rows = []
            for key in sorted(self.groups[plan.name]):
                if (table, key) not in cache:
                    part, iri, sparql = projection.fact_projection(
                        cfg, self.candidate, plan.resource.resource_id, key, "plant_id", stock.READ["plant"])
                    if monotonic() >= end:
                        raise TimeoutError
                    payload = adapter.execute(cfg, self.host.connection, binding, CompiledQuery(sparql, (), 2),
                                              timeout=end - monotonic())
                    actual = projection.row_values(payload, part, iri)
                    expected, = (r for r in self.facts["rows"][table] if r[pk] == key)
                    assert actual.keys() == expected.keys()
                    for field in part.items[1:]:
                        cast = {"decimal": Decimal, "dateTime": datetime.fromisoformat}.get(field.datatype, str)
                        assert cast(actual[field.column]) == cast(expected[field.column])
                    checks.append(c.digest([key, actual]))
                    cache[table, key] = actual
                rows.append(self.row(plan.name, key, cache[table, key][column]))
            reads.append(f.FactSetRead(name=plan.name, resource=plan.resource, observation=approval.observation,
                                       scope_ref=plan.scope_ref, coverage_ref=plan.coverage_ref,
                                       pages=sets.pages(plan.name, rows, request.call_id)))
        self.probes = checks
        return f.FactRead(request_digest=request.request_digest, context_digest=c.result_context_digest(context),
                          deployment_digest=projection.deployment_digest(cfg, binding), read_ref=c.digest(checks),
                          read_at=datetime.now(UTC), collections=tuple(reads))

    def record(self, evidence, context, event):
        assert self.authenticate(evidence) == context and event.call_id in self.seen
        assert event.read_ref == c.digest(self.probes)
        receipt = sets.make_receipt(event)
        self.host.receipt(receipt.ref, receipt)
        return receipt


def verify(run, auth, verifier, readonly, mappings, runtime, channels, host, connect, support, execute, *, rules=None):
    facts = audit(channels)
    groups = facts["groups"]["M002"]
    assert {k: sum(map(Decimal, v.values())) for k, v in groups.items()} == dict(on_hand=120, reserved=30, inbound=70)
    assert set(groups["inbound"]) == {"IN-01", "IN-02", "IN-03"}
    _, data, _ = stock.mg.inputs()
    _, requested, _ = stock.mg.proposal(SimpleNamespace(object_id=stock.mg.METRICS[1]), data)
    requested = requested.model_copy(update={"arguments": tuple(sorted(requested.arguments, key=lambda a: a.name))})
    evidence = auth.evidence

    def check(deps, c1, saved, candidate, selections, state, ref):
        target = ref["key"]["mapping_id"]
        assert target == run + "-stock"
        form = form_for(run + "-availability", candidate["b1"], dict(
            mapping_id=target, revision=saved["revision"], mapping_digest=saved["mapping_digest"],
            generation=state["formal"]["generation"]))
        local = (rules.owner if rules else Owner)(auth, run, host, facts)
        local.candidate = Candidate.model_validate_json(json.dumps(candidate))
        local.captured = datetime.now(UTC)
        local.groups, local.requested, local.channels = groups, requested, channels
        local.expected = canonical(MetricForm.model_validate(form))
        events = []

        def build():
            def b2():
                return connect("b2")

            return abc.build_abc_providers(
                connections=abc.AbcConnections(lambda: connect("a123"), unused, lambda: mappings("a5"),
                                              lambda: connect("a6"), lambda: readonly("b1"),
                                              lambda: readonly("c1"), lambda: runtime("c2")),
                identity_provider=local, policy_provider=local, reviewer_verifier=verifier,
                responsibility_directory=local,
                discovery_scope=SimpleNamespace(asset_ids=lambda e, v: tuple(
                    asset for asset in (local.asset, getattr(local, "rule_asset", None)) if asset
                ) if local.authenticate(e) else ()),
                structure_reader=C1StructureReader(c1), resource_readiness=C1Readiness(c1),
                deployment_resolver=host, ontop_transport=host.transport,
                confirmation_authority=PublicationConfirmations(local), scope_authority=SimpleNamespace(resolve=unused),
                audit_port=SimpleNamespace(record=unused), c2_limits=stock.rt.LIMITS, resource_workbench=deps,
                mapping_workbench=abc.MappingDependencies(lambda _: (target,), SimpleNamespace(resolve=unused), host),
                b2=abc.B2Dependencies(b2, SimpleNamespace(read_approval=lambda *_: None)),
                model_workbench=abc.ModelWorkbenchDependencies(b2, lambda _: run, lambda *_: "test", events.append),
                metric_workbench=True, metric_authority=local, fact_support=support,
                fact_providers=FactPortProviders(reader=local, recorder=local),
                **(rules.method_options(local) if hasattr(rules, "method_options") else {}),
                **(dict(rule_workbench=True, rule_authority=local, rule_support=rules.support,
                        rule_rows=getattr(rules, "rows", None)) if rules else {}))

        session = token_hex(24)
        http = TrustedHttpRuntime(lambda _: None, lambda token: evidence if token == session else None)

        def post(route, data, key=None, status=200):
            headers = {"Authorization": "Bearer " + session}
            if key:
                headers["Idempotency-Key"] = key
            prefix = "/api/a5/workbench/" if route in ("facts", "bindings/check") else "/api/b2/workbench/metrics/"
            response = client.post(prefix + route, json=data, headers=headers)
            result = response.json()
            assert response.status_code == status, (route, response.status_code, result.get("error"))
            return result

        providers = build()
        ref_key = None
        try:
            with TestClient(compose_api(providers, http)) as client:
                inspected = post("check", form)
                assert not inspected["issues"], inspected["issues"]
                doc = post("save", form, "save")
                local.uid = doc["draft_id"]
                print("draft", local.uid, doc["check_status"], flush=True)
                ref_key = ProfessionalRef(AssetKind.B2_METRIC, local.uid)
                local.lookup = lambda: providers.assets.find_by_professional_ref(evidence, ref_key)
                assert local.lookup() is None
                pub = dict(draft_id=local.uid, expected_draft_revision=1)
                first = post("publish", pub, "release")
                assert first == post("publish", pub, "release") and first["base"]["asset_id"] == local.asset
                print("published", local.asset, flush=True)
            providers = build()
            for action in ("summary", "standard", "execution_context"):
                auth.allow("a4.context." + action, "a4.asset", "a1/asset/" + local.asset)
            auth.allow("execute", "asset", "a1/asset/" + local.asset)
            with TestClient(compose_api(providers, http)) as client:
                view = post("read", first["base"])
                assert view["executable"] and view["original"]["calculation"]["operands"] == list(sets.FIELDS)
                binding = view["binding"]
                selector = {k: binding[k] for k in ("metric", "selection", "requested_slice")}
                assert len(post("bindings/check", selector)["source"]["collections"]) == 3
                body = {k: binding[k] for k in ("config", "plan_ref", "plan_revision", "window", "dimensions")}
                post("facts", dict(body, plan_revision=2, call_id=token_hex(16)), status=403)
                for principal in (auth.user, auth.app):
                    local.restricted = principal
                    post("facts", dict(body, call_id=token_hex(16)), status=403)
                local.restricted = None
                assert not local.seen
                print("wrong version and both partial grants denied before read", flush=True)
                response = post("facts", dict(body, call_id=token_hex(16)))
                assert [len(i["rows"]) for i in response["collections"]] == [2, 2, 3]
                print("verified facts", response["evidence_ref"], flush=True)
            result = execute(providers, local, first["base"], dict(binding["dimensions"]))
            assert audit(channels) == facts and len(local.seen) == 2
            if rules:
                result = rules.verify(build, local, http, session, form, first)
                assert audit(channels) == facts
            return dict(metric=local.uid, asset=local.asset, proof=local.proof.snapshot, result=result,
                        facts=response["evidence_ref"], audit=len(events), pid=host.proc.pid)
        finally:
            if ref_key:
                local.asset = providers.assets.find_by_professional_ref(evidence, ref_key)
                if local.asset:
                    lifecycle = providers.resolve_effective.__self__
                    head = lifecycle.get_lifecycle(evidence, local.asset)
                    if head and head.status.name == "EFFECTIVE":
                        lifecycle.deactivate(evidence, local.asset, expected_revision=head.revision,
                                             reason="P5-3 verification complete")
                        assert lifecycle.get_lifecycle(evidence, local.asset).status.name != "EFFECTIVE"
                        print("test metric stopped", local.asset, flush=True)

    return exercise(run, "stock", "run", auth, verifier, readonly, mappings, runtime, channels,
                    host, result_check=check)
