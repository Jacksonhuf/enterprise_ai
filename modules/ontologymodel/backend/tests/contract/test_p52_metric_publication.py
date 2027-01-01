"""P5-2 HTTP, professional review, exact B2 bindings and A6 using isolated stores."""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta
from threading import Barrier
from types import SimpleNamespace
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient
import pytest

from backend.tests.contract.test_p51_metric_workbench import api, metrics, otd, post, storage, supply
from backend.tests.contract.test_so1002_publication import ProfessionalStore
from cognitive_platform import abc_provider as abc
from cognitive_platform.a5_publish_enable import PublicationConfirmations
from cognitive_platform.composition import TrustedHttpRuntime, compose_api
from cognitive_platform.domains.a_assets.a4_model import ConsumerContextQuery, ContextQuery, ContextReference, ExactReference
from cognitive_platform.domains.a_assets.be11_professional import B2Approval
from cognitive_platform.domains.b_cognition.metric_drafts import MetricForm
from cognitive_platform.term_sources import TermSources
from cognitive_platform.domains.b_cognition.b2_model import B2Reference, MetricSlice, MetricSourceSelection, fingerprint
from cognitive_platform.domains.b_cognition.b2_reviews import ReviewGrant
from cognitive_platform.domains.b_cognition.metric_reviews import ResultProof, canonical, checksum
from cognitive_platform.domains.c_resources.c2_model import digest
from cognitive_platform.shared.errors import AuthorizationDenied


class Store(ProfessionalStore):
    def __init__(self):
        super().__init__(lambda row: row.key)
        self.events, self.versions = {}, {}

    def append(self, row):
        self.versions[row.key, row.revision] = row
        super().append(row)

    def get(self, key, revision=None, *, lock=False):
        return self.versions.get((key, revision)) if revision else self.rows.get(key)

    def bound_revision(self, key, draft_key, draft_revision):
        for (ref, revision, role), row in self.events.items():
            if (ref == key and role in ("RESULT", "FACTS") and row["draft_key"] == draft_key
                    and row["draft_revision"] == draft_revision):
                return revision

    def rule_event(self, key, revision):
        return self.events.get((key, revision, "DEFINITION"))

    def rule_revision(self, key, draft_key, draft_revision):
        return next((rev for (k, rev, _), record in self.events.items()
                     if k == key and (record["draft_key"], record["draft_revision"]) == (draft_key, draft_revision)), None)

    def append_rule_event(self, event):
        self.append_metric_event(event)

    def metric_event(self, key, revision, purpose):
        return self.events.get((key, revision, purpose))

    def append_metric_event(self, event):
        ref = event.grant.reference
        key = ref.key(), ref.revision, event.purpose
        assert key not in self.events
        self.events[key] = dict(event_json=event.model_dump_json(), event_digest=fingerprint(event),
                                draft_key=event.draft_key, draft_revision=event.draft_revision,
                                version_digest=ref.digest)


class Authority:
    live = True
    until = datetime.now(UTC) + timedelta(hours=1)
    read = record = Mock()

    def grant_for(self, evidence, ref, purpose, scope):
        now = datetime.now(UTC)
        return ReviewGrant(reference=ref, reviewer=checksum("alice"), client=checksum("workbench"),
                           client_kind="application", scope=scope, issued=now,
                           deadline=now + timedelta(minutes=1), expires=self.until)

    def authorized(self, evidence, event):
        return event.grant.reviewer == checksum("alice")

    def prove(self, evidence, form, config):
        return ResultProof(form_digest=checksum(canonical(form)), materialized_version="v1",
                           result_key="OTD-JUNE-N", batch=form.source.batch,
                           config_asset=config.key.asset_id, config_revision=config.revision, config_digest=config.digest,
                           requested=MetricSlice(date_role=form.source.time_role, grain="month", unit="%",
                                                 start=date(2026, 6, 1), end=date(2026, 7, 1)),
                           contribution_ref="evidence", scopes=("one", "two"), value_digest=digest("75.00"),
                           valid_until=self.until)

    def current(self, evidence, proof):
        return self.live


class MethodStore(ProfessionalStore):
    """Isolated B3.2 versions and signed review records for joint execution tests."""

    def __init__(self):
        super().__init__(lambda row: (row.object_id, row.revision))
        self.reviews = {}

    def get(self, uid, revision=None, *, lock=False):
        rows = [row for (key, rev), row in self.rows.items() if key == uid and revision in (None, rev)]
        return max(rows, key=lambda row: row.revision, default=None)

    def review(self, uid, revision=None, *, draft=None):
        return next((r for (key, rev), r in self.reviews.items()
                     if key == uid and (rev == revision or r[2:4] == draft)), None)

    def append_review(self, row, key, number, raw, checksum):
        self.reviews[row.object_id, row.revision] = row.revision, row.digest, key, number, raw, checksum


@pytest.fixture
def published(api, metrics, supply, storage, monkeypatch, request):
    monkeypatch.setattr(type(api.host.b1), "search_index",
                        lambda self, n, iri: tuple(r for r in self.browse(n)["entities"]
                                                   if iri is None or r["iri"] == iri), raising=False)
    ledger, authority = Store(), Authority()
    tenant = lambda token: api.scene.tenant.get(token.removeprefix("m:"))
    deps = abc.ModelWorkbenchDependencies(lambda: storage, tenant, lambda *_: "user", api.events.append)
    auth = api.scene.providers["identity_provider"]
    resources = abc.C1WorkbenchDependencies(tenant, api.events.append, lambda *_: (), Mock())
    runtime = TrustedHttpRuntime(lambda _: None, lambda token: "m:" + token if tenant(token) else None)
    with patch.object(abc, "B2Repository", return_value=ledger):
        rules = dict(rule_workbench=True, rule_authority=authority,
                     rule_support=request.param) if hasattr(request, "param") else {}
        reviews = Mock()
        if getattr(getattr(request, "param", None), "methods", False):
            versions = MethodStore()
            monkeypatch.setattr(abc, "B3Repository", lambda _: SimpleNamespace(for_kind=lambda kind: versions))
            rules.update(b3=abc.B3Dependencies(lambda: None, Mock(), Mock()), method_workbench=True,
                         knowledge_support=lambda e, target: target.kind in ("METRIC", "RULE"))
        if getattr(getattr(request, "param", None), "program_support", None):
            runtime = TrustedHttpRuntime(lambda _: None, lambda token: "alice" if token == "direct" else
                                         "m:" + token if tenant(token) else None)
            rules.update(program_support=request.param.program_support, window_ports=authority,
                         term_workbench=abc.TermWorkbenchDependencies(lambda: storage, tenant,
                                                                     lambda *_: "user", api.events.append))
            reviews = SimpleNamespace(read_approval=lambda _, target: B2Approval(target, 1, "isolated"))
        issuer = getattr(getattr(request, "param", None), "issuer", lambda a: a)(authority)
        p = api.host.build(model_workbench=deps, metric_workbench=True, metric_authority=issuer, **rules,
                           b2=abc.B2Dependencies(lambda: None, reviews), resource_workbench=resources,
                           discovery_scope=SimpleNamespace(asset_ids=lambda token, view: tuple(api.scene.store.assets)),
                           mapping_workbench=abc.MappingDependencies(lambda _: (), Mock(), Mock()),
                           confirmation_authority=PublicationConfirmations(auth), reviewer_verifier=api.verifier,
                           responsibility_directory=SimpleNamespace(eligible=lambda *_: True), **api.scene.providers)
    wb = p.metric_workbench
    wb._resources, wb._mappings = metrics.resources, metrics.mappings
    metrics.mappings.read.return_value = dict(mapping_digest="b"*64, formal=dict(
        mapping_id="result", revision=1, generation=1, status="PUBLISHED"),
        candidate=dict(kind="RELATIONAL", b1=supply, items=[
            dict(kind="CLASS", item_id="result", resource_id="orders", keys=["result_id"]),
            *(dict(kind="DATA_PROPERTY", subject="result", column=c) for c in metrics.columns)
        ], resources=[dict(source_id="results", resource_id="orders", revision=1, source_revision=1)]))
    metrics.mappings.runtime.side_effect = lambda e, key: dict(current=dict(
        status="ACTIVE", mapping_revision=1, mapping_digest="b"*64, approval_ref="a5.release.result.1",
        config=dict(key=key.model_dump(), revision=1, digest="c"*64)))
    form = otd(supply)
    form["source"]["mapping"] = dict(mapping_id="result", revision=1, generation=1, mapping_digest="b"*64)
    with TestClient(compose_api(p, runtime)) as client:
        yield SimpleNamespace(client=client, ledger=ledger, form=form, authority=authority, wb=wb, providers=p,
                              blocked=metrics.scene.blocked, mappings=metrics.mappings)


def selector(receipt):
    return dict(draft_id=receipt["draft_id"], expected_draft_revision=receipt["draft_revision"])


def test_publish_reopen_supersede_precise_read_and_revoke(published):
    p = published
    key = selector(post(p, "save", p.form, "first"))
    first = post(p, "publish", key, "publish")
    assert first == post(p, "publish", key, "publish")
    assert len(p.ledger.events) == 2
    view = post(p, "read", first["base"])
    assert view["form"]["source"]["measure"] == "value"
    binding = view["binding"]
    ref = B2Reference(**binding["metric"])
    selection = MetricSourceSelection(**binding["selection"])
    requested = MetricSlice.model_validate_strings({k: v for k, v in binding["requested_slice"].items() if v and k != "arguments"})
    plan = p.wb._b2.plan_metric_acquisition
    assert plan("m:alice", ref, selection, requested).source.contribution_proof_ref == "evidence"
    p.authority.live = False
    with pytest.raises(AuthorizationDenied):
        plan("m:alice", ref, selection, requested)
    p.authority.live = True
    revised = dict(view["form"], name="新版本", base=first["base"])
    key2 = selector(post(p, "save", revised, "second"))
    p.blocked.add(("workbench", "b2.source.review"))
    post(p, "publish", key2, "failed", 403)
    assert post(p, "read", first["base"])["display_status"] == "EFFECTIVE"
    p.blocked.clear()
    second = post(p, "publish", key2, "retry")
    assert second["base"]["revision"] == 2 and len(p.ledger.events) == 4
    assert post(p, "search", dict(domain=p.form["domain"]))["items"][0]["name"] == "新版本"
    versions = post(p, "versions", dict(asset_id=second["base"]["asset_id"]))
    assert [v["display_status"] for v in versions["items"]] == ["INACTIVE", "EFFECTIVE"]
    with pytest.raises(AuthorizationDenied):
        plan("m:alice", ref, selection, requested)


def test_incomplete_and_missing_proof_do_not_activate(published):
    p = published
    data = dict(p.form, source=dict(mode="FACTS"))
    receipt = post(p, "save", data, "facts")
    assert "publish" not in receipt["allowed_actions"]
    key = selector(receipt)
    post(p, "publish", key, "bad", 422)
    assert not p.ledger.events
    p.authority.live = False
    key = selector(post(p, "save", p.form, "one"))
    post(p, "publish", key, "no-coverage", 422)
    assert len(p.ledger.events) == 1
    assert not post(p, "search", dict(domain=p.form["domain"]))["items"]
    p.authority.live = True
    first = post(p, "publish", key, "restore")
    assert first["base"]["revision"] == 1
    assert len(p.ledger.events) == 2


def test_recover_after_activation_without_repeating_review_or_consulting_runtime(published):
    p = published
    key = selector(post(p, "save", p.form, "save"))
    activate = p.wb._lifecycle.activate

    def lost(*args, **kwargs):
        activate(*args, **kwargs)
        raise TimeoutError

    with patch.object(p.wb._lifecycle, "activate", side_effect=lost):
        assert post(p, "publish", key, "same", 503)["error"]["code"] == "COMMIT_UNKNOWN"
    p.mappings.read.side_effect = TimeoutError
    p.authority.live = False
    post(p, "publish", key, "other", 503)
    receipt = post(p, "publish", key, "same")
    assert receipt["base"]["revision"] == 1 and len(p.ledger.events) == 2
    assert post(p, "publish", key, "same") == receipt


@pytest.mark.parametrize("reason", ["batch", "form_digest", "valid_until", "scopes"])
def test_wrong_or_expired_proof_is_not_activated(published, reason):
    p = published
    key = selector(post(p, "save", p.form, "save"))
    prove = p.authority.prove
    wrong = dict(batch="another", form_digest="0"*64, valid_until=datetime.now(UTC), scopes=("one", "one"))
    p.authority.prove = lambda *args: prove(*args).model_copy(update={reason: wrong[reason]})
    assert post(p, "publish", key, "no", 422)["error"]["code"] == "BINDING_REQUIRED"
    assert not post(p, "search", dict(domain=p.form["domain"]))["items"]
    assert len(p.ledger.events) == 1


def test_no_unapproved_regrouping_or_second_measure_and_no_use_after_stop(published):
    p = published
    key = selector(post(p, "save", p.form, "save"))
    p.blocked.add(("workbench", "c2.result.read"))
    post(p, "publish", key, "denied", 403)
    p.blocked.clear()
    first = post(p, "publish", key, "ok")
    view = post(p, "read", first["base"])
    assert view["executable"]
    binding = view["binding"]
    ref = B2Reference(**binding["metric"])
    selected = MetricSourceSelection(**binding["selection"])
    requested = MetricSlice.model_validate_strings({k: v for k, v in binding["requested_slice"].items()
                                                     if v and k != "arguments"})
    plan = p.wb._b2.plan_metric_acquisition
    # 3/4 + 1/1 would require recomputing 4/5, never averaging 75 and 100.
    with pytest.raises(AuthorizationDenied):
        plan("m:alice", ref, selected, requested.model_copy(update={"grain": "all"}))
    second = dict(p.form, name="计数", unit="次", source=dict(p.form["source"], measure="eligible_count",
                                                          dimensions=["plant_id"], merge="NONE"))
    for field in ("numerator", "denominator"):
        del second["source"][field]
    other = selector(post(p, "save", second, "count"))
    post(p, "publish", other, "wrong-unit", 422)
    assert len(post(p, "search", dict(domain=p.form["domain"]))["items"]) == 1
    asset = first["base"]["asset_id"]
    p.wb._lifecycle.deactivate("m:alice", asset, expected_revision=1, reason="stop")
    with pytest.raises(AuthorizationDenied):
        plan("m:alice", ref, selected, requested)
    assert post(p, "versions", dict(asset_id=asset))["items"][0]["display_status"] == "INACTIVE"


def test_released_generation_changes_during_publish(published):
    p = published
    key = selector(post(p, "save", p.form, "save"))
    runtime = p.mappings.runtime.side_effect
    def change(*args):
        status = runtime(*args)
        if p.mappings.runtime.call_count > 1:
            status["current"]["approval_ref"] = "a5.release.result.2"
        return status
    p.mappings.runtime.side_effect = change
    post(p, "publish", key, "changed", 409)
    assert not post(p, "search", dict(domain=p.form["domain"]))["items"]
    post(p, "publish", key, "stale", 422)
    assert len(p.ledger.events) == 2


def test_term_choice_and_a4_read_only_the_exact_active_metric(published):
    p = published
    doc = post(p, "save", p.form, "save")
    base = post(p, "publish", selector(doc), "release")["base"]
    view = post(p, "read", base)
    form = MetricForm.model_validate(view["form"])
    selected = dict(kind="METRIC", asset_id=base["asset_id"], target=view["binding"]["metric"])
    sources = TermSources(p.wb._effective, None, p.wb._b2)
    choice = sources.resolve("m:alice", p.wb._drafts, form.domain, form.subject, selected)
    assert choice["display_name"] == form.name and choice["source_description"] == doc["definition_preview"]
    exact = ExactReference(str(base["revision"]), base["digest"], base["lifecycle_revision"])
    refs = (ContextReference(base["asset_id"], exact),)
    a4 = p.providers.a4
    old = a4.get_context_bundle("m:alice", ContextQuery(refs))
    assert "contract_revision" not in old and old["contents"][0]["professional"]["definition"]["name"] == form.name
    public = a4.get_context_bundle("m:alice", ConsumerContextQuery(refs))
    assert public["contract_revision"] == "a4.context-bundle.consumer.v1"
    assert "binding_id" not in str(public) and "contribution_ref" not in str(public)


def test_two_publishers_same_request_one_activation(published):
    p = published
    # The SQLite fixture shares a single connection. Use the locking draft store for concurrent workers.
    p.wb._repository = None
    p.wb._drafts = p.wb._publisher().drafts
    p.wb._repository = p.wb._drafts._repository
    key = selector(post(p, "save", p.form, "save"))
    barrier = Barrier(2)

    def submit(_):
        barrier.wait(timeout=5)
        return p.wb._publisher().publish("m:alice", key["draft_id"], 1, key="same", kind="B2_METRIC")

    with ThreadPoolExecutor(max_workers=2) as pool:
        first, second = pool.map(submit, range(2))
    assert first == second and first.lifecycle_revision == 1
    assert len(p.ledger.events) == 2 and len(p.ledger.versions) == 1
    assert len(post(p, "versions", dict(asset_id=first.asset_id))["items"]) == 1
