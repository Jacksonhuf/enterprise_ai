"""D operator checks and independent supply package controls. No database connections."""

import csv
import json
from pathlib import Path

import pytest

from app import b2_execution, metric_program as calc
from app.errors import DeError


@pytest.mark.parametrize("source", [
    '{"mode":"FACTS","mode":"RESULT","merge":"SUM"}',
    '{"mode":"RESULT","merge":"SUM","scale":NaN}',
])
def test_invalid_metric_source_is_rejected(source):
    assert not calc.supports(dict(schema_version=3, source_json=source))


def program(src, layout, types, unit="EA", scale=0):
    code = dict(schema_version=3, source_json=json.dumps(dict(dimensions=[], **src)), inputs=[])
    task = dict(program=code, layout=layout, types=types, scale=scale, datatype="decimal",
                window=dict(filters=[], groups=[[]], period="WHOLE"),
                requested=dict(grain="day", unit=unit, date_role="business", start="2026-06-01", end="2026-07-01"))
    return calc.bind(task, {"parameters": {}})


def facts(expr, fields, **kwargs):
    layout = [dict(name=name, fields={"source.expression." + k: v for k, v in paths.items()})
              for name, paths in fields.items()]
    types = {key: "decimal" for part in layout for key in part["fields"]}
    return program(dict(mode="FACTS", expression=expr), layout, types, **kwargs)


def agg(op="SUM"):
    return dict(op=op, field={})


@pytest.mark.parametrize("op, expected", [("SUM", "14.00"), ("AVG", "4.67"), ("MAX", "8.00"),
                                         ("MIN", "3.00"), ("COUNT", "3.00"), ("COUNT_DISTINCT", "2.00")])
def test_aggregates(op, expected):
    task = facts(agg(op), {"invoices": {"field": "fee"}}, scale=2)
    rows = [dict(fee=n) for n in (3, 8, 3)]
    assert calc.evaluate(task, dict(invoices=rows))["value"] == expected
    assert calc.evaluate(task, dict(invoices=[]))["value"] == ("0.00" if op.startswith("COUNT") else None)


def test_scoped_filters_dedup_and_conflicting_contribution():
    expr = dict(agg(), keys=[{}], collection="DEDUPLICATE", where=dict(op="GT", value="1"))
    task = facts(expr, dict(lines={"field": "fee", "keys.0": "id", "where.field": "fee"}))
    src = json.loads(task["program"]["source_json"])
    src["where"] = dict(op="AND", args=[dict(op="IN", value=["A", "B"]),
                                       dict(op="NOT", args=[dict(op="EQ", value=dict(parameter="excluded"))])])
    task["program"].update(source_json=json.dumps(src), inputs=[dict(name="excluded", datatype="string")])
    for path in ("source.where.args.0.field", "source.where.args.1.args.0.field"):
        task["types"][path] = "string"
        task["layout"][0]["fields"][path] = "site"
    task = calc.bind(task, dict(parameters=dict(excluded="B")))
    rows = [dict(id=1, fee=1, site="A"), dict(id=2, fee=8, site="A"), dict(id=2, fee=8, site="A"),
            dict(id=3, fee=12, site="B"), dict(id=4, fee=20, site="C")]
    assert calc.evaluate(task, dict(lines=rows))["value"] == "8"
    assert calc.evaluate(task, dict(lines=[dict(id=1, fee=5, site=None)]))["value"] is None
    assert calc.evaluate(task, dict(lines=[dict(id=1, fee=None, site="A")]))["value"] is None
    rows[2]["fee"] = 9
    with pytest.raises(DeError):
        calc.evaluate(task, dict(lines=rows))


def result(merge, **kwargs):
    src = dict(mode="RESULT", merge=merge, grain=["site"], measure="v", fixed={}, **kwargs)
    return program(src, [dict(name="r", fields={})], {}, scale=2, unit="%")


def test_approved_merge_only_and_no_partial_month():
    rows = [dict(site="A", v=2, a=1, b=2, distinct_keys=["a", "b"]),
            dict(site="B", v=2, a=8, b=8, distinct_keys=["b", "c"])]
    for op, expected in [("SUM", "4.00"), ("DISTINCT", "3.00"), ("RATIO", "90.00"), ("WEIGHTED_AVG", "0.90")]:
        assert calc.evaluate(result(op, numerator="a", denominator="b"), dict(r=rows))["value"] == expected
    with pytest.raises(DeError):
        calc.evaluate(result("NONE"), dict(r=rows))
    with pytest.raises(DeError):
        calc.evaluate(result("SUM"), dict(r=rows * 2))
    task = result("NONE", date_column="month")
    task["program"]["inputs"] = [dict(name=k, datatype="date") for k in ("start", "end")]
    task["window"]["period"] = "MONTH"
    with pytest.raises(DeError):
        calc.bind(task, dict(parameters=dict(start="2026-06-02", end="2026-07-01")))


@pytest.fixture
def controls():
    root = (Path(__file__).resolve().parents[2] / "modules/ontologymodel/scripts/initialization/supply_chain/package")
    expected = json.loads((root / "scenarios/independent-oracle.json").read_text(encoding="utf8"))
    seed = (root / "business_data/04-facts-seed.sql").read_text(encoding="utf8").splitlines()

    def record(key):
        line, = [line.strip() for line in seed if line.strip().startswith("('" + key + "',")]
        return next(csv.reader([line[1:line.rindex(")")]], quotechar="'", skipinitialspace=True))
    return expected, record


def test_supply_result_and_contributions(controls):
    oracle, row = controls
    stored = row("OTD-JUNE-N")
    assert stored[11] == "t04-otd-20260702-v1" and int(stored[8]) == oracle["SC-01"]["denominator"]
    data = dict(r=[dict(site=stored[2], v=stored[6], total=stored[8], passed=stored[9])])
    for task in (result("NONE"), result("RATIO", numerator="passed", denominator="total")):
        assert calc.evaluate(task, data)["value"] == oracle["SC-01"]["value"]


def test_supply_independent_sets_and_stock_threshold(controls):
    oracle, row = controls
    control = oracle["SC-02"]
    expr = dict(op="ADD", left=dict(op="SUB", left=agg(), right=agg()), right=agg())
    task = facts(expr, dict(stock={"left.left.field": "qty", "left.right.field": "reserved"},
                            inbound={"right.field": "qty"}))
    stock = [dict(qty=row(k)[4], reserved=row(k)[6]) for k in control["on_hand_keys"]]
    inbound = [dict(qty=row(k)[5]) for k in control["inbound_keys"]]
    value = calc.evaluate(task, dict(stock=stock, inbound=inbound))["value"]
    assert int(value) == control["projected"] != control["invalid_join"]
    assert calc.evaluate(task, dict(stock=stock, inbound=[]))["value"] is None
    for demand, answer in [(oracle["SC-04"]["leaves"]["M002"], "UNSATISFIED"), (160, "SATISFIED")]:
        node = dict(name="compare", op="COMPARE", operator="GE",
                    left=dict(source="METRIC", reference=dict(object_id="m")),
                    right=dict(source="VALUE", datatype="integer", value=demand))
        rule = dict(expression=dict(applies=[], decision=[node], policy="REQUIRE_COMPLETE", constraint="HARD"),
                    inputs={}, metrics=dict(m={}))
        assert b2_execution.judge(rule, lambda _: value)[0]["outcome"] == answer
        assert b2_execution.judge(rule, lambda _: None)[0]["outcome"] == "UNKNOWN"


def test_supply_rule_missing_and_capacity(controls):
    oracle, row = controls
    cal = row("CAL-WC-N1-10")
    expr = dict(op="ADD", left=dict(op="SUB", left=agg(), right=agg()), right=agg())
    task = facts(expr, dict(day={"left.left.field": "gross", "left.right.field": "maintenance",
                                 "right.field": "overtime"}), unit="h")
    data = dict(day=[dict(gross=cal[3], maintenance=cal[4], overtime=cal[5])])
    assert int(calc.evaluate(task, data)["value"]) == oracle["SC-07"]["net_hours"]
    for policy in ("STRONG_KLEENE", "REQUIRE_COMPLETE"):
        nodes = [dict(op="COMPARE", name=k, left=dict(source="METRIC", reference=dict(object_id=k)),
                      operator="GE", right=dict(source="VALUE", datatype="integer", value=1)) for k in ("a", "b")]
        nodes.append(dict(op="AND", name="both", children=["a", "b"]))
        task = dict(expression=dict(applies=[], decision=nodes, policy=policy, constraint="HARD"),
                    inputs={}, metrics=dict(a={"value": 0}, b={"value": None}))
        actual = b2_execution.judge(task, lambda v: v["value"])[0]["outcome"]
        assert actual == oracle["SC-03"]["mixed_kleene" if policy == "STRONG_KLEENE" else "mixed_require_complete"]
