"""D deterministic arithmetic, admission and denial cases. No supply-chain key is registered."""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace as NS

import pytest

from app import metric_facts as facts
from app.errors import DeError


def sample(values, unit="EA", names=("a", "b", "c"), scale=4):
    at = datetime(2026, 6, 1, tzinfo=UTC)
    dimensions = (("site", "east"),)
    task = dict(calculation=dict(schema_version=2, operation="SUM_DIFFERENCE_PLUS_SUM",
                                 missing="UNKNOWN", operands=list(names), scale=scale),
                requested=dict(observed_at=at.isoformat(), grain="site", date_role="snapshot", unit=unit),
                request=NS(dimensions=dimensions), collections=[])
    sets = []
    for name, group in zip(names, values, strict=True):
        rows = [NS(key=(("id", str(i)),), dimensions=dimensions, unit=unit, grain="site",
                   effective_at=at, time_role="snapshot", value=str(v)) for i, v in enumerate(group)]
        sets.append(NS(rows=rows, name=name, evidence_ref="verified-" + name))
        task["collections"].append(dict(name=name, keys=("id",), count=len(group)))
    return task, NS(collections=sets, evidence_ref="bundle")


def test_independent_aggregates_and_non_supply_decimal_rounding():
    task, data = sample([[50, 70], [10, 20], [15, 25, 30]])
    data.collections.reverse()
    assert facts.calculate(task, data) == "160.0000"
    assert (120 - 30) * 3 + 70 * 2 == 410
    payroll = sample([["10.005", "1.00"], ["2.00"], ["0.020"]], "EUR", ("earned", "tax", "bonus"), 2)
    assert facts.calculate(*payroll) == "9.02"
    assert facts.calculate(*sample([[1], [2], [1]])) == "0.0000"
    assert facts.calculate(*sample([[1], [], [1]])) is None


@pytest.mark.parametrize("fault", ["page", "key", "time", "unit", "dimension", "duplicate", "receipt", "scope"])
def test_incomplete_and_misaligned_data(fault):
    task, data = sample([[50, 70], [10, 20], [15, 25, 30]])
    item = data.collections[0]
    row = item.rows[0]
    if fault == "page":
        item.rows.pop()
    if fault == "key":
        row.key = (("other", "1"),)
    if fault == "time":
        row.effective_at += timedelta(seconds=1)
    if fault == "unit":
        row.unit = "kg"
    if fault == "dimension":
        row.dimensions = (("site", "west"),)
    if fault == "duplicate":
        item.rows[1] = row
    if fault == "receipt":
        item.evidence_ref = None
    if fault == "scope":
        data.collections.pop()
    with pytest.raises(DeError):
        facts.calculate(task, data)


@pytest.mark.parametrize("other", ["CONVERT_NET", "POSITIVE_DIFFERENCE", "SUM_PATH_PRODUCTS", "UNKNOWN"])
def test_unsupported_dependencies_do_not_fall_back(other):
    task, data = sample([[1], [1], [1]])
    task["calculation"]["operation"] = other
    assert not facts.supports(task["calculation"])
    with pytest.raises(DeError):
        facts.calculate(task, data)


@pytest.mark.parametrize("fault,expected", [
    ("params", "INVALID_REQUEST"), ("scope", "AUTHORIZATION_DENIED"),
    ("changed", "VERSION_INCOMPATIBLE"), ("read", "EXECUTION_ERROR"),
    ("injected", "CAPABILITY_UNAVAILABLE"), ("stale", "VERSION_INCOMPATIBLE"),
])
def test_dispatch_fails_closed(monkeypatch, fault, expected):
    task, data = sample([[1], [1], [1]])
    asset = dict(id="a"*32, version="1", kind="B2_METRIC", status="EFFECTIVE", digest="b"*64,
                 activation_revision=1, b2_object_id="professional", fact_review="review", fact_request="digest")
    env = dict(task_id="test-run", target=dict(asset_id=asset["id"], asset_version="1"),
               capability_type="BASIC_METRIC", payload=dict(metric_ref=facts.HANDLER, parameters={"site": "east"}))
    task.update(metric=dict(object_id="professional", digest=asset["digest"], revision=1), review_ref="review")
    task["request"].call_id = env["task_id"]
    task["request"].request_digest = "digest"
    called = []

    def resolve(token, base, call):
        return dict(task, base=base, review_ref="changed" if called and fault == "changed" else "review")

    def read(token, request):
        called.append(request)
        if fault == "read":
            raise TimeoutError
        return data

    port = NS(metric_workbench=NS(fact_task=resolve), c2_facts=read)
    monkeypatch.setattr(facts.c2_inproc, "configured", lambda: port)
    monkeypatch.setattr(facts.c2_inproc, "evidence_var", NS(get=lambda: "trusted"))
    if fault == "params":
        env["payload"]["parameters"]["site"] = "west"
    if fault == "injected":
        env["payload"]["rows"] = []
    if fault == "stale":
        env["target"]["asset_version"] = "2"
    with pytest.raises(DeError) as failed:
        facts.execute(dict(asset=asset, envelope=env, timeout_ms=1000, obligations=["scope"] if fault == "scope" else []))
    assert failed.value.code == expected
    assert bool(called) == (fault in ("changed", "read"))
