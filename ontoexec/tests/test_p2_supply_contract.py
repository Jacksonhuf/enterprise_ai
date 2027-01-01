"""P2 package fixtures and D's evaluator. No deployment, grants or live C2 reads."""

import json
from importlib.util import find_spec
from unittest import SkipTest

import pytest

from app import c2_inproc, metric_program

if find_spec("cognitive_platform") is None:
    raise SkipTest("Cross-module tests require the ABC source path")

from cognitive_platform.domains.b_cognition.metric_drafts import MetricForm
from cognitive_platform.domains.b_cognition.metric_program import definition
from cognitive_platform.domains.c_resources.c2_sets import SetQuery
from scripts.initialization.supply_chain import v2


@pytest.fixture(scope="module")
def package():
    files, _, data, _, mappings, _ = v2.compile_package()
    return json.loads(files["knowledge/metrics.json"]), mappings, data


CASES = [
    ("SC-01", "otd", ("P-N", "STRATEGIC"), "75.00"),
    ("Q01", "onhand", ("PLANT1", "FG_A100", "FG"), "40.0000"),
    ("Q01", "reserved", ("PLANT1", "FG_A100", "FG"), "20.0000"),
    ("Q01", "available", ("PLANT1", "FG_A100", "FG"), "20.0000"),
    ("Q02", "onhand", ("PLANT1", "COMP_CHIP_X1", "RM"), "180.0000"),
    ("Q02", "reserved", ("PLANT1", "COMP_CHIP_X1", "RM"), "220.0000"),
    ("Q02", "available", ("PLANT1", "COMP_CHIP_X1", "RM"), "0.0000"),
]


def metric_payload(code, values):
    params = dict(start="2026-06-01", end="2026-07-01") if code == "otd" else {}
    return dict(parameters=params, dimensions=[], filters=[
        dict(property=f"d{i}", operator="eq", value=value) for i, value in enumerate(values)])


@pytest.mark.parametrize("case,code,values,expected", CASES)
def test_package_metric_payload(package, case, code, values, expected):
    specs, mappings, data = package
    spec = specs[code]
    form = MetricForm.model_validate(spec["form"])
    program = definition(form).program.model_dump(mode="json")
    table = spec["table"]
    items = {f["iri"]: f for f in mappings[spec["group"]]["tables"][table]["fields"]}
    fields, types = {}, {}
    axes = [f"d{i}" for i in range(len(values))]
    rows = data[table]
    if code == "otd":
        assert form.source.dimensions == ["plant_id", "customer_grade"]
        assert len(rows) == 1 and rows[0]["observation_batch"] == form.source.batch
        assert (rows[0]["qualified_count"], rows[0]["eligible_count"]) == (3, 4)
    else:
        source = json.loads(program["source_json"])
        columns = {f"source.dimensions.{i}": dim for i, dim in enumerate(source["dimensions"])}
        columns["source.expression.field"] = source["expression"]["field"]
        for path, field in columns.items():
            item = items[field["field"]["iri"]]
            fields[path], types[path] = item["column"], item["datatype"]
        rows = [r for r in rows if r["last_updated"] == "2026-04-02 08:00:00"]
    task = dict(program=program, datatype=form.output, scale=form.scale, types=types,
                layout=[dict(name=table, fields=fields)],
                window=dict(period="MONTH" if code == "otd" else "WHOLE", groups=[[]], filters=axes),
                requested=dict(unit=form.unit, grain="month" if code == "otd" else "row",
                               date_role="COMMITTED_DATE" if code == "otd" else "SNAPSHOT",
                               start="2026-06-01" if code == "otd" else "2026-04-01",
                               end="2026-07-01" if code == "otd" else "2026-09-01"))
    bound = metric_program.bind(task, metric_payload(code, values))
    assert metric_program.evaluate(bound, {table: rows})["value"] == expected, case


QUERIES = [
    ("Q01", "stock-and-purchasing", "finished_items", "FG_A100", ["safety_stock"]),
    ("Q02", "stock-and-purchasing", "inventory", "INV004",
     ["uncovered_reserved_qty", "source_reported_available", "snapshot_inbound", "last_updated",
      "inventory_item_key", "inventory_plant_id", "storage_location", "inventory_unit"]),
    ("Q02", "stock-and-purchasing", "inventory_inbound", "INB001",
     ["inbound_status", "in_transit_detail_quantity", "inbound_observed_at",
      "inbound_item_key", "inbound_plant_key", "inbound_location_key", "inbound_unit"]),
    ("Q47", "fulfilment", "customer_orders", "SO9999", ["order_id"]),
]


def query_payload(table, key, names):
    iri = {f["iri"].split("#")[-1]: f["iri"] for f in table["fields"]}
    primary, = (f["iri"] for f in table["fields"] if f["column"] == table["key"])
    return dict(query_ir=dict(query_version=2, object_item=table["iri"], limit=2,
                              where=dict(op="TEST", property=primary, operator="eq", value=key),
                              select=[dict(name=name, property=iri[name]) for name in names]))


@pytest.mark.parametrize("case,group,name,key,columns", QUERIES)
def test_package_projection(package, case, group, name, key, columns):
    _, mappings, data = package
    table = mappings[group]["tables"][name]
    payload = query_payload(table, key, columns)
    assert c2_inproc.is_collection(payload)
    SetQuery.model_validate(c2_inproc.projection_spec(payload["query_ir"], 100))
    assert sum(r[table["key"]] == key for r in data[name]) == (0 if case == "Q47" else 1)
