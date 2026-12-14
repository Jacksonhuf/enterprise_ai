"""验证 T04 DEMO 的独立预期。这里只读场景文件，不运行 Seed 或业务服务。"""

import csv
from datetime import date, datetime
from decimal import Decimal
import json
from pathlib import Path
import re

import pytest


MODULE_ROOT = Path(__file__).resolve().parents[3]
MANIFEST = MODULE_ROOT / "scripts" / "seeds" / "data" / "t04_supply_scenarios_v1.json"


def _module_file(relative_path):
    path = (MODULE_ROOT / relative_path).resolve()
    assert path.is_relative_to(MODULE_ROOT) and path.is_file(), relative_path
    return path


@pytest.fixture(scope="module")
def scenarios():
    """从模块目录读取共享清单，检查引用可解析，便于后续按相同键读回。"""
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    assert manifest["version"] == 1
    for reference in manifest["reuse_catalog"].values():
        _module_file(reference["path"])
    return manifest["scenarios"]


def _percentage(on_time, eligible):
    if eligible == 0:
        return None
    return (Decimal(100) * on_time / eligible).quantize(Decimal("0.01"))


def _literal_rows(sources, table):
    """只提取 BE-11 三张事实表的固定 INSERT 字面行，不解释或执行 SQL。"""
    for source in sources:
        sql = _module_file(source).read_text(encoding="utf-8")
        pattern = rf"^INSERT INTO {re.escape(table)}\s*\(([^)]+)\)\s*VALUES\s*(.*?);"
        statement = re.search(pattern, sql, flags=re.MULTILINE | re.DOTALL)
        assert statement is not None, (source, table)
        columns, values = statement.groups()
        fields = [column.strip() for column in columns.split(",")]
        for line in values.splitlines():
            if not line.strip():
                continue
            row = re.fullmatch(r"\((.*)\),?", line.strip())
            assert row is not None, (source, line)
            parsed = next(csv.reader([row[1]], quotechar="'", skipinitialspace=True, strict=True))
            yield dict(zip(fields, (None if value == "NULL" else value for value in parsed), strict=True))


@pytest.fixture(scope="module")
def be11_facts(scenarios):
    sources = scenarios["A05-BE11"]["fact_sources"]
    return {table: list(_literal_rows(paths, table)) for table, paths in sources.items()}


@pytest.mark.parametrize(("case_id", "expected", "expected_flags"), (
    ("key-april", Decimal("100.00"), {"SO1002": "NORMAL", "BE11-SO-05": "NOT_APPLICABLE"}),
    ("key-may", Decimal("0.00"), {"SO1002": "NOT_APPLICABLE", "BE11-SO-05": "ABNORMAL"}),
    ("vip-april", None, {"SO1001": "UNDETERMINED"}),
    ("standard-april-boundary", None, {"SO1004": "NOT_APPLICABLE"}),
    ("standard-may-boundary", Decimal("100.00"), {"SO1004": "NORMAL"}),
))
def test_be11_otd_uses_original_sql_literals(scenarios, be11_facts, case_id, expected, expected_flags):
    """保留先选承诺、后切期间的原 DEMO 口径，不能与 RVM 的周期人群混算。"""
    case = scenarios["A05-BE11"]["cases"][case_id]
    tiers = {row["customer_id"]: row["priority_level"] for row in be11_facts["customers"]}
    orders = {row["order_id"]: row["customer_id"] for row in be11_facts["customer_orders"]}
    commitments = be11_facts["atp_commitments"]
    start = date.fromisoformat(case["start"])
    end = date.fromisoformat(case["end"])

    flags = {}
    for order_id in case["orders"]:
        assert tiers[orders[order_id]] == case["tier"]
        chosen = max(
            (row for row in commitments if row["order_id"] == order_id),
            key=lambda row: (int(row["commitment_version"]), row["commitment_id"]),
        )
        if order_id == "SO1002":
            assert chosen["commitment_id"] == "BE11-002-B"
        promised = chosen["committed_date"]
        actual = chosen["actual_delivery_date"]
        if promised is None:
            outcome = "UNDETERMINED"
        elif not start <= date.fromisoformat(promised) < end:
            outcome = "NOT_APPLICABLE"
        elif actual is None:
            outcome = "UNDETERMINED"
        elif date.fromisoformat(actual) <= date.fromisoformat(promised):
            outcome = "NORMAL"
        else:
            outcome = "ABNORMAL"
        flags[order_id] = outcome

    on_time = sum(value == "NORMAL" for value in flags.values())
    eligible = sum(value in ("NORMAL", "ABNORMAL") for value in flags.values())
    assert flags == expected_flags
    assert _percentage(on_time, eligible) == expected


def _reviewed_value(request, result, as_of, allowed_plants):
    """离线直读资格判定。输入只代表样本，生产授权与来源证明需另行取证。"""
    if any(request[field] != result[field] for field in ("basis", "grain", "unit", "start", "end", "plant")):
        return "slice_mismatch", None
    if result["revoked"] or datetime.fromisoformat(as_of) >= datetime.fromisoformat(result["valid_until"]):
        return "unavailable_binding", None
    if not set(result["contributing_plants"]).issubset(allowed_plants):
        return "insufficient_scope", None
    return "eligible", Decimal(result["value"])


def test_rvm01_and_rvm06_agree_for_same_slice(scenarios):
    rvm = scenarios["A05-RVM"]
    assert rvm["metric_ref"]["key"] == "DEMO-DELIVERY-RATE"
    assert (rvm["request"]["plant"], rvm["request"]["start"], rvm["request"]["unit"]) == ("A", "2026-04-01", "%")
    reviewed = _reviewed_value(rvm["request"], rvm["direct_result"], rvm["as_of"], rvm["allowed_plants"])
    assert reviewed == ("eligible", Decimal("80.00"))

    details = rvm["delivery_details"]
    assert details["plant"] == rvm["request"]["plant"]
    deliveries = [
        (f"{details['key_prefix']}{number:02}", group["on_time"])
        for group in details["groups"]
        for number in range(group["first"], group["first"] + group["count"])
    ]
    assert len({key for key, _ in deliveries}) == len(deliveries) == 30
    on_time = sum(result for _, result in deliveries)
    assert on_time == 24
    assert _percentage(on_time, len(deliveries)) == Decimal("80.00")


@pytest.mark.parametrize(("request_changes", "result_changes", "expected_reason"), (
    pytest.param({}, {"basis": "planned-date"}, "slice_mismatch", id="RVM-02-date-basis"),
    pytest.param({}, {"unit": "ratio"}, "slice_mismatch", id="RVM-02-unit"),
    pytest.param({"grain": "weekly-plant"}, {}, "slice_mismatch", id="RVM-03-week"),
    pytest.param({"grain": "monthly-customer-tier"}, {}, "slice_mismatch", id="RVM-03-tier"),
    pytest.param({"start": "2026-05-01", "end": "2026-06-01"}, {}, "slice_mismatch", id="RVM-03-period"),
    pytest.param({}, {"valid_until": "2026-04-15T00:00:00+00:00"}, "unavailable_binding", id="RVM-04-expired"),
    pytest.param({}, {"revoked": True}, "unavailable_binding", id="RVM-04-revoked"),
    pytest.param({}, {"contributing_plants": ["A", "B"]}, "insufficient_scope", id="RVM-05-contributors"),
))
def test_rvm_mismatches_do_not_return_a_direct_value(scenarios, request_changes, result_changes, expected_reason):
    """拒用样本结果，每个反例只改变一个判定维度；此处没有按需回退路径。"""
    rvm = scenarios["A05-RVM"]
    request = rvm["request"] | request_changes
    result = rvm["direct_result"] | result_changes
    assert _reviewed_value(request, result, rvm["as_of"], rvm["allowed_plants"]) == (expected_reason, None)


def _inventory_totals(facts, scope, allowed_plants, complete):
    """按集合和业务键去重；只有同范围、同一观察时点的完整 DEMO 集合可组合。"""
    if not all(complete.values()):
        raise ValueError("incomplete_page")

    totals = dict.fromkeys(complete, 0)
    quantities = {}
    for fact in facts:
        if fact["plant"] not in allowed_plants:
            raise ValueError("insufficient_scope")
        if fact["plant"] != scope["plant"] or fact["item"] != scope["item"]:
            raise ValueError("wrong_scope")
        if fact["unit"] != scope["unit"]:
            raise ValueError("wrong_unit")
        if fact["observed_at"] != scope["observed_at"]:
            raise ValueError("wrong_observation")
        if fact["quantity"] is None:
            raise ValueError("quantity_unknown")
        key = fact["collection"], fact["key"]
        quantity = fact["quantity"]
        if key in quantities and quantities[key] != quantity:
            raise ValueError("conflicting_key")
        quantities[key] = quantity

    for (collection, _), quantity in quantities.items():
        totals[collection] += quantity
    return totals


@pytest.mark.parametrize("repeated_fact", (False, True), ids=("unique", "identical-repeat"))
def test_a06_independent_totals_and_demand_gap(scenarios, repeated_fact):
    inventory = scenarios["A06"]
    facts = list(inventory["facts"])
    if repeated_fact:
        facts.append(facts[0].copy())
    totals = _inventory_totals(facts, inventory["scope"], inventory["allowed_plants"], inventory["page_complete"])
    assert totals == {"stock": 100, "reserved": 20, "transit": 60}
    available = totals["stock"] - totals["reserved"] + totals["transit"]
    assert available == 140
    assert inventory["demand"]["quantity"] - available == 20


def test_a06_rejects_historical_join_grain(scenarios):
    """历史反例将两组配对单元各与三条在途明细交叉，重复计入现货扣预留。"""
    inventory = scenarios["A06"]
    rejected_join = inventory["rejected_join"]
    by_key = {(row["collection"], row["key"]): row["quantity"] for row in inventory["facts"]}
    transit = [row["quantity"] for row in inventory["facts"] if row["collection"] == rejected_join["fan_out_collection"]]
    joined_values = [
        by_key["stock", stock_key] - by_key["reserved", reserved_key] + in_transit
        for stock_key, reserved_key in rejected_join["stock_to_reserved"].items()
        for in_transit in transit
    ]
    assert len(joined_values) == 6
    assert sum(joined_values) == 360
    totals = _inventory_totals(inventory["facts"], inventory["scope"], inventory["allowed_plants"], inventory["page_complete"])
    assert sum(joined_values) != totals["stock"] - totals["reserved"] + totals["transit"]


@pytest.mark.parametrize(("fault", "changes", "reason"), (
    ("repeat", {"quantity": 41}, "conflicting_key"),
    ("row", {"unit": "KG"}, "wrong_unit"),
    ("row", {"observed_at": "2026-04-02T00:00:00+00:00"}, "wrong_observation"),
    ("page", {"transit": False}, "incomplete_page"),
    ("other_plant", {"plant": "B"}, "wrong_scope"),
    ("authorization", {}, "insufficient_scope"),
    ("row", {"quantity": None}, "quantity_unknown"),
))
def test_a06_incompatible_facts_cannot_form_a_complete_result(scenarios, fault, changes, reason):
    inventory = scenarios["A06"]
    facts = list(inventory["facts"])
    allowed = inventory["allowed_plants"]
    complete = inventory["page_complete"]
    if fault == "repeat":
        facts.append(facts[0] | changes)
    elif fault == "page":
        complete = complete | changes
        facts.pop()
    elif fault == "authorization":
        allowed = []
    else:
        facts[0] = facts[0] | changes
        if fault == "other_plant":
            allowed = [*allowed, "B"]

    with pytest.raises(ValueError, match=f"^{reason}$"):
        _inventory_totals(facts, inventory["scope"], allowed, complete)


def _cr03_decision(applicable, evidence, policy, *, failure=None):
    """四项候选证据采用三值逻辑；技术失败时没有业务判断。"""
    if failure is not None:
        return None
    if applicable is False:
        return "NOT_APPLICABLE"
    if applicable is None:
        return "UNKNOWN"
    if policy == "REQUIRE_COMPLETE" and None in evidence:
        return "UNKNOWN"
    if False in evidence:
        return "FALSE"
    return "UNKNOWN" if None in evidence else "TRUE"


CR03_EVIDENCE = (
    "approved_and_applicable",
    "converted_inventory_sufficient",
    "quality_certified",
    "customer_contract_allows",
)


@pytest.mark.parametrize("policy", ("STRONG_KLEENE", "REQUIRE_COMPLETE"))
@pytest.mark.parametrize(("applicable", "expected"), (
    (True, "TRUE"),
    (False, "NOT_APPLICABLE"),
    (None, "UNKNOWN"),
))
def test_a07_applicability_is_separate_from_evidence(scenarios, policy, applicable, expected):
    cr03 = scenarios["A07"]
    assert policy in cr03["policies"]
    assert set(cr03["evidence"]) == set(CR03_EVIDENCE)
    assert _cr03_decision(applicable, cr03["evidence"].values(), policy) == expected


@pytest.mark.parametrize("policy", ("STRONG_KLEENE", "REQUIRE_COMPLETE"))
@pytest.mark.parametrize("evidence_key", CR03_EVIDENCE)
@pytest.mark.parametrize(("value", "expected"), ((False, "FALSE"), (None, "UNKNOWN")), ids=("contrary", "missing"))
def test_a07_each_required_evidence_has_an_independent_effect(scenarios, policy, evidence_key, value, expected):
    cr03 = scenarios["A07"]
    evidence = cr03["evidence"] | {evidence_key: value}
    decision = _cr03_decision(cr03["applicable"], evidence.values(), policy)
    assert decision == expected
    assert cr03["hard_constraint"] and decision != "TRUE"


@pytest.mark.parametrize(("policy", "expected"), (("STRONG_KLEENE", "FALSE"), ("REQUIRE_COMPLETE", "UNKNOWN")))
def test_a07_contrary_and_missing_evidence_together(scenarios, policy, expected):
    cr03 = scenarios["A07"]
    evidence = cr03["evidence"] | {"quality_certified": False, "customer_contract_allows": None}
    assert _cr03_decision(cr03["applicable"], evidence.values(), policy) == expected


@pytest.mark.parametrize(("case_id", "failure_kind"), (
    ("denied", "permission_denied"),
    ("timeout", "timeout"),
    ("version-conflict", "version_conflict"),
    ("unsupported-expression", "unsupported_expression"),
))
def test_a07_technical_failure_sample_is_separate(scenarios, case_id, failure_kind):
    """固定失败输入与业务证据分开；仅核验离线结果形态，真实控制流留给 D。"""
    cr03 = scenarios["A07"]
    failure = cr03["technical_failure_cases"][case_id]["failure"]
    assert failure == failure_kind
    decision = _cr03_decision(
        cr03["applicable"], cr03["evidence"].values(), "STRONG_KLEENE", failure=failure,
    )
    assert decision is None
