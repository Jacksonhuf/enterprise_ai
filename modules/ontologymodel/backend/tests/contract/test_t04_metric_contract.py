"""B2.2 的离线专业合同。受信来源只用替身，不代表实际审批、授权或数据读取。"""

from contextlib import contextmanager
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from rdflib import Graph, RDFS, URIRef

from cognitive_platform.domains.b_cognition import b2_model as b2
from cognitive_platform.domains.b_cognition.b2_mysql import _snapshot
from cognitive_platform.domains.b_cognition.b2_service import B2Service
from cognitive_platform.domains.b_cognition.search_content import SemanticUnit
from cognitive_platform.domains.g_governance.access_control import AccessControl, Grant
from cognitive_platform.shared.errors import AuthorizationDenied
from cognitive_platform.shared.security_context import CallMode, Principal, PrincipalKind, SecurityContext
from scripts.poc.abc_val.scenario import TTL
from scripts.poc.be11.sample import anchor, seed


MODULE = Path(__file__).resolve().parents[3]
EVIDENCE = object()
GOLDEN_BE11_METRIC = "d992da4d4f15fd996070edf4ed2fae97a64979115a14f0061a33da89206752dc"
GOLDEN_BE11_RULE = "422925556a7916b7fc1f36a3ea2bfa0873b10924a25ef600a13a7d996a235ca7"


class MemoryRepository:
    def __init__(self):
        self.rows = {}

    @contextmanager
    def transaction(self, *, readonly=False):
        yield self

    def get(self, key, revision=None, *, lock=False):
        versions = self.rows.get(key, {})
        return versions.get(revision if revision is not None else max(versions, default=0))

    def append(self, row):
        self.rows.setdefault(row.key, {})[row.revision] = row

    def lock_terms(self):
        pass

    def current(self, kind, domains, after):
        return (self.get(key) for key in self.rows if key.kind == kind)


@pytest.fixture(scope="module")
def scenarios():
    return json.loads((MODULE / "scripts/seeds/data/t04_supply_scenarios_v1.json").read_text(encoding="utf-8"))["scenarios"]


@pytest.fixture
def harness(scenarios):
    repository = MemoryRepository()
    source_reader = Mock()
    now = datetime.fromisoformat(scenarios["A05-RVM"]["as_of"])
    user = Principal(PrincipalKind.USER, "demo-user")
    app = Principal(PrincipalKind.APPLICATION, "demo-app")
    identity = Mock()
    identity.authenticate.side_effect = lambda evidence: (
        SecurityContext(CallMode.DELEGATED, user, app, "offline") if evidence is EVIDENCE else None
    )
    policy = Mock()
    policy.grant.side_effect = lambda principal, request: Grant(
        principal, request.action, request.resource, request.scope,
    )
    access = AccessControl(identity, policy)
    service = B2Service(repository, access=access, metric_source_reader=source_reader, clock=lambda: now)
    return SimpleNamespace(repository=repository, service=service, reader=source_reader, policy=policy,
                           access=access, now=now)


def _definition(unit):
    return b2.Metric(
        name="B2.2 离线指标", domain="supply", designation="DEMO",
        definition="固定业务切片内的候选指标。", population="合格事实",
        time_basis="经审核的日期角色", conditions="沿用专业定义筛选", unit=unit, formula="按批准口径取得结果",
    )


def _resource(name, *, source="demo-source"):
    return b2.MetricResourceRef(
        source_id=source, source_revision=1, resource_id=f"res-{name}", resource_revision=1,
        mapping_id=f"map-{name}", mapping_revision=1,
    )


def _plant(value):
    return b2.MetricArgument(name="plant", datatype="string", value=value)


@pytest.fixture
def rvm(harness, scenarios):
    sample = scenarios["A05-RVM"]
    metadata = sample["request"]
    row = harness.service.create(
        EVIDENCE, b2.Key(kind="METRIC", object_id=sample["metric_ref"]["key"]), _definition(metadata["unit"]),
    )
    requested = b2.MetricSlice(
        date_role=metadata["basis"], grain=metadata["grain"], unit=metadata["unit"],
        start=date.fromisoformat(metadata["start"]), end=date.fromisoformat(metadata["end"]),
        arguments=(_plant(metadata["plant"]),),
    )
    policy = b2.MetricSlicePolicy(
        date_role=requested.date_role, grain=requested.grain, unit=requested.unit,
        start=requested.start, end=requested.end, inputs=(b2.Input(name="plant", datatype="string"),),
    )
    result = sample["direct_result"]
    reviewed = b2.ReviewedMetricSource(
        reference=anchor(row), selection=b2.MetricSourceSelection(
            mode="RESULT", binding_id=sample["binding_ref"]["key"],
        ),
        policy=policy, review_ref="offline-reviewed",
        valid_from=harness.now - timedelta(days=1), valid_until=datetime.fromisoformat(result["valid_until"]),
        source=b2.MetricResultSource(
            resource=_resource(result["key"]),
            result_slice=b2.MetricSlice(
                date_role=result["basis"], grain=result["grain"], unit=result["unit"],
                start=date.fromisoformat(result["start"]), end=date.fromisoformat(result["end"]),
                arguments=(_plant(result["plant"]),),
            ),
            contribution_proof_ref="offline-contribution-proof",
        ),
    )
    harness.reader.return_value = reviewed
    assert row.revision == sample["metric_ref"]["version"]
    return SimpleNamespace(row=row, requested=requested, reviewed=reviewed)


def _plan(harness, rvm, *, request=None, reference=None, selection=None):
    return harness.service.plan_metric_acquisition(
        EVIDENCE, reference or rvm.reviewed.reference, selection or rvm.reviewed.selection,
        request or rvm.requested,
    )


def test_unbound_definition_and_rvm01_result_only_need(harness, rvm):
    assert rvm.row.definition.expression is None
    assert (rvm.row.validation, rvm.row.readiness) == ("KNOWLEDGE_ONLY", "NOT_READY")
    unwired = B2Service(harness.repository, access=harness.access)
    assert unwired.get(EVIDENCE, rvm.row.key, revision=1) == rvm.row
    with pytest.raises(b2.B2Error, match="^REFERENCE_UNAVAILABLE$"):
        unwired.plan_metric_acquisition(EVIDENCE, rvm.reviewed.reference, rvm.reviewed.selection, rvm.requested)

    plan = _plan(harness, rvm)
    assert plan.snapshot == rvm.row
    assert plan.selection == rvm.reviewed.selection
    assert plan.requested_slice == rvm.requested
    assert plan.source == rvm.reviewed.source
    # 直读需求只有逻辑资源、切片和证明引用，没有事实集合、表达、计算任务或指标值。
    assert type(plan.source) is b2.MetricResultSource
    assert set(plan.source.model_dump()) == {"resource", "result_slice", "contribution_proof_ref"}
    assert plan.dependencies == ()
    harness.reader.assert_called_once_with(EVIDENCE, rvm.reviewed.reference, rvm.reviewed.selection, rvm.requested)


@pytest.mark.parametrize(("changes", "reason"), (
    pytest.param({"date_role": "planned-date"}, "INVALID_INPUT", id="RVM-02-role"),
    pytest.param({"unit": "ratio"}, "INVALID_INPUT", id="RVM-02-unit"),
    pytest.param({"grain": "weekly-plant"}, "INVALID_INPUT", id="RVM-03-grain"),
    pytest.param({"start": date(2026, 5, 1), "end": date(2026, 6, 1)}, "INVALID_INPUT", id="RVM-03-period"),
    pytest.param({"end": date(2026, 4, 1)}, "INVALID_INPUT", id="empty-period"),
    pytest.param({"arguments": ()}, "INVALID_INPUT", id="missing-parameter"),
    pytest.param({"arguments": (b2.MetricArgument(name="plant", datatype="integer", value=1),)},
                 "INVALID_INPUT", id="incorrect-type"),
    pytest.param({"arguments": (b2.MetricArgument(name="plant", datatype="string", value=1),)},
                 "INVALID_INPUT", id="incorrect-value"),
    pytest.param({"arguments": (_plant("A"), _plant("B"))}, "INVALID_INPUT", id="duplicate-parameter"),
    pytest.param({"arguments": (_plant("A"), b2.MetricArgument(name="condition", datatype="string", value="replace"))},
                 "INVALID_INPUT", id="cannot-add-condition"),
    pytest.param({"arguments": (_plant("B"),)}, "REFERENCE_UNAVAILABLE", id="unbound-result-slice"),
))
def test_metric_slice_rejects_overrides_and_invalid_arguments(harness, rvm, changes, reason):
    with pytest.raises(b2.B2Error, match=f"^{reason}$"):
        _plan(harness, rvm, request=rvm.requested.model_copy(update=changes))
    assert harness.reader.call_count == 1


@pytest.mark.parametrize("changes", (
    {"date_role": "planned-date"}, {"unit": "ratio"}, {"grain": "monthly-customer"},
    {"end": date(2026, 4, 30)}, {"arguments": (_plant("B"),)},
))
def test_rvm02_03_rejects_wrong_reviewed_result_slice(harness, rvm, changes):
    source = rvm.reviewed.source
    result_slice = source.result_slice.model_copy(update=changes)
    harness.reader.return_value = rvm.reviewed.model_copy(
        update={"source": source.model_copy(update={"result_slice": result_slice})},
    )
    with pytest.raises(b2.B2Error, match="^REFERENCE_UNAVAILABLE$"):
        _plan(harness, rvm)
    assert harness.reader.call_count == 1


@pytest.mark.parametrize("case", (
    "expired", "revoked", "missing-proof", "wrong-version", "wrong-mode", "wrong-source", "fault", "caller-flags",
))
def test_metric_review_and_contribution_evidence_fail_closed(harness, rvm, case):
    review = rvm.reviewed
    if case == "expired":
        harness.reader.return_value = review.model_copy(update={"valid_until": harness.now})
    elif case == "revoked":
        # 受信读取遇到撤销时不返回有效凭证。
        harness.reader.return_value = None
    elif case == "missing-proof":
        source = review.source.model_copy(update={"contribution_proof_ref": None})
        harness.reader.return_value = review.model_copy(update={"source": source})
    elif case == "wrong-version":
        reference = review.reference.model_copy(update={"revision": 2})
        harness.reader.return_value = review.model_copy(update={"reference": reference})
    elif case == "wrong-mode":
        selection = review.selection.model_copy(update={"mode": "FACTS"})
        harness.reader.return_value = review.model_copy(update={"selection": selection})
    elif case == "wrong-source":
        source = b2.MetricFactsSource(collections=(
            _fact_set("deliveries", grain="shipment", key="delivery-key", unit="order", time_role="committed-date"),
        ))
        harness.reader.return_value = review.model_copy(update={"source": source})
    elif case == "fault":
        harness.reader.side_effect = RuntimeError("offline backend failure")
    else:
        harness.reader.return_value = {"approved": True, "authorized": True}
    with pytest.raises(b2.B2Error, match="^REFERENCE_UNAVAILABLE$"):
        _plan(harness, rvm)
    harness.reader.assert_called_once()
    assert harness.reader.call_args.args[2].mode == "RESULT"


def test_rvm05_result_row_label_does_not_authorize_partial_contributors(harness, rvm, scenarios):
    sample = scenarios["A05-RVM"]
    allowed = set(sample["allowed_plants"])
    contributors = set(sample["direct_result"]["contributing_plants"]) | {"B"}
    result = rvm.reviewed.source

    def review_with_incomplete_scope(*args):
        # C2/G 替身按实际贡献范围签发凭证，结果行标签和请求都仍为 A。
        proof_ref = result.contribution_proof_ref if contributors <= allowed else None
        return rvm.reviewed.model_copy(update={"source": result.model_copy(update={"contribution_proof_ref": proof_ref})})

    harness.reader.side_effect = review_with_incomplete_scope
    assert result.result_slice.arguments == (_plant(sample["request"]["plant"]),)
    with pytest.raises(b2.B2Error, match="^REFERENCE_UNAVAILABLE$"):
        _plan(harness, rvm)
    harness.reader.assert_called_once()


@pytest.mark.parametrize("revision,digest", ((99, "a" * 64), (1, "a" * 64)))
def test_exact_metric_rejects_missing_version_or_wrong_digest(harness, rvm, revision, digest):
    reference = rvm.reviewed.reference.model_copy(update={"revision": revision, "digest": digest})
    with pytest.raises(AuthorizationDenied):
        _plan(harness, rvm, reference=reference)
    harness.reader.assert_not_called()


def test_metric_plan_retains_dual_identity_and_exact_scope(harness, rvm):
    def deny_client(principal, request):
        if principal.kind is PrincipalKind.APPLICATION and "b2/domain/supply" in request.scope:
            return None
        return Grant(principal, request.action, request.resource, request.scope)

    harness.policy.grant.reset_mock(side_effect=True)
    harness.policy.grant.side_effect = deny_client
    with pytest.raises(AuthorizationDenied):
        _plan(harness, rvm)
    harness.reader.assert_not_called()
    assert {principal.kind for principal, _ in (call.args for call in harness.policy.grant.call_args_list)} == {
        PrincipalKind.USER, PrincipalKind.APPLICATION,
    }
    assert any(f"{rvm.row.key.scope()}/version/1" in request.scope
               for _, request in (call.args for call in harness.policy.grant.call_args_list))


def test_metric_plan_rechecks_access_after_reading_source(harness, rvm):
    def revoke_read(*args):
        harness.policy.grant.side_effect = None
        harness.policy.grant.return_value = None
        return rvm.reviewed

    harness.reader.side_effect = revoke_read
    with pytest.raises(AuthorizationDenied):
        _plan(harness, rvm)
    harness.reader.assert_called_once()


def _fact_set(name, *, grain, key, unit, time_role, dimensions=("plant",)):
    return b2.MetricFactSet(
        name=name, resource=_resource(name), grain=grain, keys=(key,),
        dimensions=dimensions, unit=unit, time_role=time_role,
    )


def test_rvm06_explicit_fact_selection_reuses_definition_for_changed_parameter(harness, rvm, scenarios):
    evidence_input = scenarios["A05-RVM"]["delivery_details"]
    facts = b2.MetricFactsSource(collections=(
        _fact_set("deliveries", grain="shipment", key="delivery-key", unit="order", time_role="committed-date"),
    ))
    selection = b2.MetricSourceSelection(mode="FACTS", binding_id="offline-rvm-details")
    harness.reader.return_value = rvm.reviewed.model_copy(update={"source": facts, "selection": selection})
    first = _plan(harness, rvm, selection=selection)
    # 仅验证参数复用同一指标。B 工厂的运行授权和明细从未在本测试取得。
    changed = rvm.requested.model_copy(update={"arguments": (_plant("B"),)})
    second = _plan(harness, rvm, request=changed, selection=selection)
    assert first.requested_slice.arguments == (_plant(evidence_input["plant"]),)
    assert second.requested_slice == changed
    assert first.snapshot == second.snapshot == rvm.row
    assert len(harness.repository.rows[rvm.row.key]) == 1
    assert first.source == second.source == facts
    assert not facts.requires_common_observation
    assert [call.args[2].mode for call in harness.reader.call_args_list] == ["FACTS", "FACTS"]


@pytest.fixture
def inventory(harness, scenarios):
    sample = scenarios["A06"]
    scope = sample["scope"]
    observed = datetime.fromisoformat(scope["observed_at"])
    requested = b2.MetricSlice(
        date_role="inventory-cutoff", grain="plant-item-cutoff", unit=scope["unit"],
        start=observed.date(), end=observed.date() + timedelta(days=1), observed_at=observed,
        arguments=(_plant(scope["plant"]), b2.MetricArgument(name="item", datatype="string", value=scope["item"])),
    )
    row = harness.service.create(
        EVIDENCE, b2.Key(kind="METRIC", object_id=sample["metric_ref"]["key"]), _definition(scope["unit"]),
    )
    # 集合名称和业务范围自共享清单；键名是待映射的逻辑字段，不是采集行或物理列。
    collections = tuple(_fact_set(
        name, grain=f"{name}-record", key=f"{name}-key", unit=scope["unit"], time_role=requested.date_role,
        dimensions=("plant", "item"),
    ) for name in sample["page_complete"])
    reviewed = b2.ReviewedMetricSource(
        reference=anchor(row), selection=b2.MetricSourceSelection(mode="FACTS", binding_id="offline-inventory"),
        policy=b2.MetricSlicePolicy(
            date_role=requested.date_role, grain=requested.grain, unit=requested.unit,
            start=requested.start, end=requested.end, requires_observation=True,
            inputs=tuple(b2.Input(name=argument.name, datatype=argument.datatype) for argument in requested.arguments),
        ),
        review_ref="offline-inventory-review", valid_from=harness.now - timedelta(days=1),
        valid_until=harness.now + timedelta(days=1),
        source=b2.MetricFactsSource(collections=collections),
    )
    harness.reader.return_value = reviewed
    return SimpleNamespace(row=row, requested=requested, reviewed=reviewed)


def test_a06_produces_three_independent_fact_sets(harness, inventory, scenarios):
    result = _plan(harness, inventory)
    collections = result.source.collections
    assert type(result.source) is b2.MetricFactsSource
    assert {item.name for item in collections} == set(scenarios["A06"]["page_complete"])
    assert set((item.keys, item.grain) for item in collections) == {
        (("stock-key",), "stock-record"), (("reserved-key",), "reserved-record"), (("transit-key",), "transit-record"),
    }
    assert all(item.unit == "EA" and item.dimensions == ("plant", "item") for item in collections)
    assert result.requested_slice.observed_at.isoformat() == scenarios["A06"]["scope"]["observed_at"]
    assert result.source.completeness == "REQUIRED"
    assert result.source.requires_common_observation
    assert len({item.resource.source_id for item in collections}) == 1


@pytest.mark.parametrize("changes", (
    {"keys": ("stock-key", "stock-key")}, {"dimensions": ("plant", "unknown")},
    {"unit": "KG"}, {"name": "transit"}, {"resource": _resource("stock", source="other")},
    {"resource": _resource("stock").model_copy(update={"source_revision": 2})},
))
def test_a06_rejects_incoherent_fact_sets(harness, inventory, changes):
    source = inventory.reviewed.source
    first, *rest = source.collections
    harness.reader.return_value = inventory.reviewed.model_copy(
        update={"source": source.model_copy(update={"collections": (first.model_copy(update=changes), *rest)})},
    )
    with pytest.raises(b2.B2Error, match="^REFERENCE_UNAVAILABLE$"):
        _plan(harness, inventory)


@pytest.mark.parametrize("observed", (None, datetime(2026, 4, 2, tzinfo=UTC)))
def test_a06_requires_observation_in_requested_slice(harness, inventory, observed):
    requested = inventory.requested.model_copy(update={"observed_at": observed})
    with pytest.raises(b2.B2Error, match="^INVALID_INPUT$"):
        _plan(harness, inventory, request=requested)


class LocalSemantic:
    def __init__(self):
        self.graph = Graph().parse(TTL, format="turtle")

    def unit(self, evidence, ref):
        assert evidence is EVIDENCE
        subject = URIRef(ref.iri)
        return SemanticUnit(
            ref.iri, (ref.kind,), tuple(map(str, self.graph.objects(subject, RDFS.domain))),
            tuple(map(str, self.graph.objects(subject, RDFS.range))),
        )


@pytest.fixture
def be11(harness):
    harness.service = B2Service(
        harness.repository, access=harness.access, semantic=LocalSemantic(),
        metric_source_reader=harness.reader, clock=lambda: harness.now,
    )
    _, _, metric, rule = seed(harness.service, EVIDENCE, "d" * 64)
    return SimpleNamespace(metric=metric, rule=rule)


def test_be11_v1_write_read_json_and_digest_match_pre_change(be11, harness):
    for row, golden in ((be11.metric, GOLDEN_BE11_METRIC), (be11.rule, GOLDEN_BE11_RULE)):
        assert row.digest == golden
        actual = harness.service.get(EVIDENCE, row.key, revision=1)
        assert actual == row
        persisted = _snapshot(dict(kind=row.key.kind, object_id=row.key.object_id, revision=1,
                                   definition_json=row.definition.model_dump_json(), digest=golden))
        assert persisted == row
        assert persisted.definition.expression.schema_version == 1
        assert persisted.readiness == "NOT_READY"


def _be11_fact_plan(harness, row):
    expression = row.definition.expression
    start, end = date(2026, 4, 1), date(2026, 5, 1)
    selection = b2.MetricSourceSelection(mode="FACTS", binding_id="offline-be11")
    policy = b2.MetricSlicePolicy(
        date_role="committed-date", grain="customer-month", unit=row.definition.unit,
        start=start, end=end, inputs=expression.inputs, period_field=expression.period.field,
    )
    requested = b2.MetricSlice(
        date_role=policy.date_role, grain=policy.grain, unit=policy.unit, start=start, end=end,
        arguments=(
            b2.MetricArgument(name="tier", datatype="string", value="Key"),
            b2.MetricArgument(name="period-start", datatype="date", value=start.isoformat()),
            b2.MetricArgument(name="period-end", datatype="date", value=end.isoformat()),
        ),
    )
    review = b2.ReviewedMetricSource(
        reference=anchor(row), selection=selection, policy=policy, review_ref="offline-be11-review",
        valid_from=harness.now - timedelta(days=1), valid_until=harness.now + timedelta(days=1),
        source=b2.MetricFactsSource(collections=(
            _fact_set("orders", grain="customer-order", key="order-key", unit="order",
                      time_role="committed-date", dimensions=("tier",)),
        )),
    )
    harness.reader.return_value = review
    return SimpleNamespace(requested=requested, reviewed=review)


def test_v1_period_argument_cannot_override_reviewed_slice(harness, be11):
    planned = _be11_fact_plan(harness, be11.metric)
    assert _plan(harness, planned).snapshot == be11.metric
    tier, start, end = planned.requested.arguments
    invalid = planned.requested.model_copy(update={"arguments": (tier, start.model_copy(update={"value": "2026-04-02"}), end)})
    with pytest.raises(b2.B2Error, match="^INVALID_INPUT$"):
        _plan(harness, planned, request=invalid)


@pytest.mark.parametrize("case", ("compatible", "unit", "grain", "unstructured", "cycle", "depth", "budget"))
def test_fact_metric_dependencies_remain_exact_compatible_and_bounded(harness, be11, case):
    original = be11.metric.definition

    def create(name, definition):
        return harness.service.create(EVIDENCE, b2.Key(kind="METRIC", object_id=name), definition)

    child_definition = original
    if case == "unit":
        child_definition = original.model_copy(update={"unit": "EA"})
    elif case == "grain":
        child_definition = original.model_copy(update={"expression": original.expression.model_copy(update={"group_by": ()})})
    elif case == "unstructured":
        child_definition = original.model_copy(update={"expression": None})
    child = create("child", child_definition)
    root = create("parent", original.model_copy(update={"references": (anchor(child),)}))
    if case == "cycle":
        root = harness.service.edit(
            EVIDENCE, child.key, original.model_copy(update={"references": (anchor(root),)}), expected_revision=1,
        )
    elif case == "depth":
        for index in range(8):
            root = create(f"derived-{index}", original.model_copy(update={"references": (anchor(root),)}))
    elif case == "budget":
        leaves = tuple(anchor(create(f"leaf-{index}", original)) for index in range(16))
        branches = tuple(
            anchor(create(f"branch-{index}", original.model_copy(update={"references": leaves})))
            for index in range(2)
        )
        root = create("wide-metric", original.model_copy(update={"references": branches}))
    planned = _be11_fact_plan(harness, root)
    if case == "compatible":
        assert _plan(harness, planned).dependencies == (anchor(child),)
    else:
        code = "INVALID_REFERENCE" if case in ("cycle", "depth", "budget") else "REFERENCE_UNAVAILABLE"
        with pytest.raises(b2.B2Error, match=f"^{code}$"):
            _plan(harness, planned)
