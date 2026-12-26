"""Opt-in DEV_ONLY SC-01. No DDL, grants, component startup or production defaults."""

from datetime import UTC, datetime, timedelta
import json
from secrets import token_hex
from types import SimpleNamespace

from fastapi.testclient import TestClient

from backend.tests.integration.p42_mapping_mysql import exercise, unused
from cognitive_platform import abc_provider as abc
from cognitive_platform.a5_publish_enable import PublicationConfirmations
from cognitive_platform.composition import TrustedHttpRuntime, compose_api
from cognitive_platform.domains.a_assets.a123_model import AssetKind, ProfessionalRef
from cognitive_platform.domains.a_assets.a5_model import Candidate
from cognitive_platform.domains.a_assets.a5_service import C1StructureReader
from cognitive_platform.domains.b_cognition.b2_reviews import ReviewGrant
from cognitive_platform.domains.b_cognition.metric_drafts import MetricForm
from cognitive_platform.domains.b_cognition.metric_reviews import ResultProof, checksum, canonical
from cognitive_platform.domains.c_resources import c2_model as c, c2_reviewed as projection
from cognitive_platform.domains.c_resources.c2_dependencies import C1Readiness
from cognitive_platform.domains.c_resources.c2_ontop import OntopAdapter
from cognitive_platform.domains.g_governance.access_control import Grant
from cognitive_platform.domains.c_resources.c2_query import CompiledQuery
from scripts.initialization.supply_chain import local_02_activation as ac, local_02_result as res, local_02_runtime as rt


def oracle(metrics_db, channels):
    mg = res.mg
    manifest, data, _ = mg.inputs()
    seed = mg.build_rows(manifest["observation"])
    with metrics_db("metrics_ro") as db, db.cursor() as cur:
        db.start_transaction(consistent_snapshot=True, isolation_level="REPEATABLE READ", readonly=True)
        rows = mg.read_new_rows(cur, "cognitive_platform_data", seed,
                                ("customer_orders", "atp_commitments", "metric_results"))
    with channels["facts_result_ro"]("erp_result_ro") as db, db.cursor() as cur:
        original = mg.read_new_rows(cur, "ontology_demo_database", seed, ("metric_results",))
        assert original["metric_results"] == rows["metric_results"]
    req = data["scenarios/scenarios"]["SC-01"]
    row, = rows["metric_results"]
    detail = mg.scenarios.delivered_otd(rows, req)
    direct = mg.scenarios.direct_otd(rows["metric_results"], req, authorized_scope=row["contributor_scope"])
    expected = data["scenarios/independent-oracle"]["SC-01"]
    assert detail == {k: v for k, v in expected.items() if k != "detail_reads_for_direct"}
    assert detail["value"] == direct and detail["denominator"] == row["eligible_count"]
    assert len(detail["late"]) == row["eligible_count"] - row["qualified_count"]
    _, requested, _ = mg.proposal(SimpleNamespace(object_id=mg.METRICS[0]), data)
    arguments = tuple(sorted(requested.arguments, key=lambda a: a.name))
    return row, detail, requested.model_copy(update={"arguments": arguments}), res.checksum(rows)


class TestAuthority:
    """Enrolled Windows operator + local application. Only the fresh metric may be written."""
    def __init__(self, operator, run, host, facts):
        self.operator, self.run, self.host, self.facts = operator, run, host, facts
        self.authenticate, self.eligible = operator.authenticate, operator.eligible
        self.uid = self.asset = self.proof = None
        self.seen = set()

    def grant(self, principal, request):
        granted = self.operator.grant(principal, request)
        if granted:
            return granted
        if (principal not in (self.operator.user, self.operator.app)
                or not self.authenticate(self.operator.evidence)):
            return None
        if request.action.startswith("draft."):
            if "tenant/" + self.run not in request.scope:
                return None
        elif request.action in ("b2.read", "b2.create", "b2.list", "b2.source.read", "b2.review", "b2.source.review"):
            if any(s.startswith("b2/metric/") and s.split("/")[2] != self.uid for s in request.scope):
                return None
        elif request.action in ("a1.read", "a1.register", "a3.assign"):
            if not self.uid or not any(self.uid in s for s in request.scope):
                return None
        elif request.action in ("a123.read", "a6.read", "a6.activate", "a6.history", "a6.deactivate"):
            if not self.asset and self.uid and getattr(self, "lookup", None):
                self.asset = self.lookup()
            if not self.uid or not self.asset or "a1/asset/" + self.asset not in request.scope:
                return None
        elif request.action == "c2.result.read" and self.proof:
            if not request.scope <= set(self.proof.scopes) | {"b2/metric/" + self.uid + "/version/1"}:
                return None
        else:
            return None
        return Grant(principal, request.action, request.resource, request.scope)

    def grant_for(self, evidence, ref, purpose, scope):
        assert self.authenticate(evidence) and ref.object_id == self.uid and ref.revision == 1
        now = datetime.now(UTC)
        return ReviewGrant(reference=ref, reviewer=checksum(self.operator.user.subject),
                           client=checksum(self.operator.app.subject), client_kind="application", scope=scope,
                           issued=now, deadline=now+timedelta(seconds=90), expires=self.operator.expiry)

    def authorized(self, evidence, event):
        return bool(self.authenticate(evidence) and event.grant.reference.object_id == self.uid
                    and event.grant.reviewer == checksum(self.operator.user.subject)
                    and event.grant.client == checksum(self.operator.app.subject)
                    and event.form_json == self.expected and event.grant.expires == self.operator.expiry)

    def prove(self, evidence, form, config):
        row, detail, requested, coverage = self.facts
        assert (self.authenticate(evidence) and self.host.alive() and config == self.host.cfg.ref
                and self.expected == canonical(form) and row["unit"] == "PERCENT" and form.unit == "%"
                and row["metric_revision"] == "otd-be11-v1-candidate")
        scopes = tuple("contribution/" + order + "/" + winner for order, winner in
                       zip(detail["eligible"], detail["winning"], strict=True))
        assert len(set(scopes)) == row["eligible_count"] == 4
        self.proof = ResultProof(form_digest=checksum(self.expected), materialized_version=row["metric_revision"],
                                 result_key=row["result_id"], batch=row["observation_batch"], requested=requested,
                                 config_asset=config.key.asset_id, config_revision=config.revision,
                                 config_digest=config.digest, contribution_ref=coverage, scopes=scopes,
                                 value_digest=c.digest(row["value"]), valid_until=self.operator.expiry)
        return self.proof

    def current(self, evidence, proof):
        return bool(self.authenticate(evidence) and proof == self.proof and self.host.alive())

    def read(self, evidence, context, request, target, binding, *, timeout):
        assert self.current(evidence, self.proof) and binding == self.host.deployment.binding
        assert request.call_id not in self.seen
        self.seen.add(request.call_id)
        cfg = self.host.cfg
        iri, query = projection.projection(cfg, self.candidate, target.result_key, "observation_batch", target.batch_ref)
        adapter = OntopAdapter(self.host, rt.LIMITS, transport=self.host.transport)
        response = adapter.execute(cfg, self.host.connection, binding, CompiledQuery(query, (), 2), timeout=timeout)
        actual = projection.row_values(response, self.candidate, iri)
        value = projection.verify_row(actual, self.facts[0], amount="value", instant="observed_at", scale=2)
        row = c.MaterializedResultRow(target=target, metric=request.metric, slice_digest=request.slice_digest, value=value)
        return c.MaterializedResultRead(request_digest=request.request_digest,
                                        context_digest=c.result_context_digest(context),
                                        deployment_digest=projection.deployment_digest(cfg, binding),
                                        contribution_ref=self.proof.contribution_ref, read_ref=c.digest([request.call_id, actual]),
                                        observed_at=datetime.now(UTC), complete=True, rows=(row,))

    def record(self, evidence, context, event):
        assert self.authenticate(evidence) == context and event.call_id in self.seen
        ref = "p52." + c.digest(event.model_dump(mode="json"))
        self.host.receipt(ref, event)
        return c.ResultEvidenceReceipt(ref=ref, event=event)


def verify(run, auth, verifier, readonly, mappings, runtime, channels, host, connect, metrics_db, *, execute=None):
    facts = oracle(metrics_db, channels)
    evidence = auth.evidence

    def approved(deps, c1, saved, candidate, selections, state, ref):
        local = TestAuthority(auth, run, host, facts)
        local.candidate = Candidate.model_validate_json(json.dumps(candidate))
        resource, = candidate["resources"]
        target = ref["key"]["mapping_id"]
        assert target == run + "-result" and ref["key"]["asset_id"] == ac.ASSET
        events = []
        def b2():
            return connect("b2")

        def build():
            return abc.build_abc_providers(
                connections=abc.AbcConnections(lambda: connect("a123"), unused, lambda: mappings("a5"),
                                              lambda: connect("a6"), lambda: readonly("b1"),
                                              lambda: readonly("c1"), lambda: runtime("c2")),
                identity_provider=local, policy_provider=local, reviewer_verifier=verifier,
                responsibility_directory=local,
                discovery_scope=SimpleNamespace(asset_ids=lambda e, v: (local.asset,) if local.authenticate(e) else ()),
                structure_reader=C1StructureReader(c1), resource_readiness=C1Readiness(c1),
                deployment_resolver=host, ontop_transport=host.transport,
                confirmation_authority=PublicationConfirmations(local), scope_authority=SimpleNamespace(resolve=unused),
                audit_port=SimpleNamespace(record=unused), c2_limits=rt.LIMITS, resource_workbench=deps,
                mapping_workbench=abc.MappingDependencies(lambda _: (target,), SimpleNamespace(resolve=unused), host),
                b2=abc.B2Dependencies(b2, SimpleNamespace(read_approval=lambda *_: None)),
                model_workbench=abc.ModelWorkbenchDependencies(b2, lambda _: run, lambda *_: "test", events.append),
                metric_workbench=True, metric_authority=local)

        row = facts[0]
        form = dict(kind="B2_METRIC", name=run+"-otd", domain=candidate["b1"]["domain"],
                    definition="按有效承诺日期统计已交付订单的准时比例", unit="%", scale=2, date_policy="FIELD",
                    subject=dict(candidate["b1"], source="B1", kind="CLASS",
                                 iri="urn:enterprise-cognitive-platform:supply-chain#CustomerOrder"),
                    source=dict(mode="RESULT", resource=dict(
                        source_id=resource["source_id"], source_revision=resource["source_revision"],
                        resource_id=resource["resource_id"], resource_revision=resource["revision"],
                        digest=selections[resource["resource_id"]]),
                        mapping=dict(mapping_id=target, revision=saved["revision"], mapping_digest=saved["mapping_digest"],
                                     generation=state["formal"]["generation"]), measure="value",
                        dimensions=["plant_id", "customer_grade"], grain=["plant_id", "customer_grade", "period_start"],
                        row_key=["result_id"], fixed={k: row[k] for k in ("plant_id","customer_grade","period_start","period_end")},
                        date_column="period_start", time_role=row["time_role"], batch=row["observation_batch"],
                        merge="RATIO", numerator="qualified_count", denominator="eligible_count"))
        local.expected = canonical(MetricForm.model_validate(form))
        session = token_hex(24)
        http = TrustedHttpRuntime(lambda _: None, lambda token: evidence if token == session else None)

        def post(route, data, key=None, status=200):
            headers = {"Authorization": "Bearer " + session}
            if key:
                headers["Idempotency-Key"] = key
            prefix = "/api/a5/workbench/" if route in ("result", "bindings/check") else "/api/b2/workbench/metrics/"
            response = client.post(prefix + route, json=data, headers=headers)
            result = response.json()
            assert response.status_code == status, (route, response.status_code, result.get("error"))
            return result

        providers = build()
        ref_key = None
        try:
            with TestClient(compose_api(providers, http)) as client:
                doc = post("save", form, "save")
                local.uid = doc["draft_id"]
                print("draft", local.uid, doc["check_status"], flush=True)
                assert not doc["issues"]
                ref_key = ProfessionalRef(AssetKind.B2_METRIC, local.uid)
                local.lookup = lambda: providers.assets.find_by_professional_ref(evidence, ref_key)
                assert local.lookup() is None
                pub = dict(draft_id=local.uid, expected_draft_revision=1)
                first = post("publish", pub, "release")
                assert first == post("publish", pub, "release")
                assert first["base"]["asset_id"] == local.asset
                print("published", local.asset, flush=True)
            # Rebuild the host from independent facts. Do not reuse its in-memory binding or proof.
            previous = local
            local = TestAuthority(auth, run, host, oracle(metrics_db, channels))
            local.uid, local.asset, local.candidate = previous.uid, previous.asset, previous.candidate
            local.expected = canonical(MetricForm.model_validate(form))
            local.prove(evidence, MetricForm.model_validate(form), c.ConfigRef.model_validate(ref))
            providers = build()
            with TestClient(compose_api(providers, http)) as client:
                view = post("read", first["base"])
                assert view["executable"]
                binding = view["binding"]
                assert view["form"] == MetricForm.model_validate(form).model_dump(exclude_none=True)
                assert post("versions", dict(asset_id=local.asset))["items"][0]["base"] == first["base"]
                assert post("search", dict(domain=form["domain"], query=run))["items"][0]["base"] == first["base"]
                check = {k: binding[k] for k in ("metric", "selection", "requested_slice")}
                assert post("bindings/check", check)["source"]["contribution_proof_ref"] == facts[3]
                request = dict(config=binding["config"], metric=binding["metric"], call_id=token_hex(16),
                               binding_id=binding["selection"]["binding_id"], requested_slice=binding["requested_slice"])
                post("result", dict(request, requested_slice=dict(request["requested_slice"], unit="EA")), status=403)
                assert not local.seen
                result = post("result", request)
                assert result["value"] == "75.00" and result["evidence_ref"].startswith("p52.")
                if execute:
                    for action in ("summary", "standard", "execution_context"):
                        auth.allow("a4.context." + action, "a4.asset", "a1/asset/" + local.asset)
                    auth.allow("execute", "asset", "a1/asset/" + local.asset)
                    parameters = {arg["name"]: arg["value"] for arg in binding["requested_slice"]["arguments"]}
                    result = execute(providers, local, first["base"], parameters)
                    assert result["value"] == "75.00"
                assert oracle(metrics_db, channels) == facts
                return dict(asset=local.asset, metric=local.uid, proof=facts[3], result=result, count=len(local.seen),
                            pid=host.proc.pid, contribution_count=len(local.proof.scopes), audit=len(events))
        finally:
            if ref_key:
                local.asset = providers.assets.find_by_professional_ref(evidence, ref_key)
                if local.asset:
                    lifecycle = providers.resolve_effective.__self__
                    head = lifecycle.get_lifecycle(evidence, local.asset)
                    if head and head.status.name == "EFFECTIVE":
                        lifecycle.deactivate(evidence, local.asset, expected_revision=head.revision,
                                             reason="P5-2 verification complete")
                        assert lifecycle.get_lifecycle(evidence, local.asset).status.name != "EFFECTIVE"
                        print("test metric stopped", local.asset, flush=True)

    return exercise(run, "result", "run", auth, verifier, readonly, mappings, runtime, channels,
                    host, result_check=approved)
