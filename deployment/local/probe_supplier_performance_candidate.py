"""Reconcile draft A5 projections with local stored supplier facts; no publication."""

from decimal import Decimal
import subprocess
from types import SimpleNamespace

from cognitive_platform.domains.a_assets.a5_model import Anchor, ClassItem, Resource
from cognitive_platform.domains.c_resources.c2_obda import _assertion
from scripts.poc.abc_val.supplier_performance_mapping import candidate


SCHEMA = "Ontology_Demo_Database"


def mysql_rows(sql):
    output = subprocess.run(["mysql", "--protocol=socket", "-NB", "--default-character-set=utf8mb4", "-D", SCHEMA],
                            input=sql + ";\n", text=True, check=True, capture_output=True).stdout
    return [tuple(row.split("\t")) for row in output.splitlines()]


def reconcile(run):
    source = run("SELECT supplier_id,supplier_name,on_time_rate FROM suppliers ORDER BY BINARY supplier_id")
    if not source or any(len(row) != 3 or "NULL" in row or "" in row for row in source):
        raise ValueError("Incomplete supplier rows")
    ids = {row[0] for row in source}
    if len(ids) != len(source):
        raise ValueError("Supplier identities are ambiguous")
    rates = {(key, Decimal(rate)) for key, _, rate in source}
    if any(not rate.is_finite() or not Decimal(0) <= rate <= Decimal(1) for _, rate in rates):
        raise ValueError("Unexpected stored rate scale")
    # The anchor below is only a compiler fixture, not a reviewed asset/version.
    draft = candidate(Anchor(domain="abc-val", model="supply-chain", version="1.1.0", digest="0" * 64),
                      Resource(resource_id="supplier-source", source_id="demo", revision=1, source_revision=1))
    classes = {i.item_id: i for i in draft.items if isinstance(i, ClassItem)}
    resources = {"supplier-source": SimpleNamespace(database=SCHEMA, table="suppliers", columns=(("supplier_id", "string"),))}
    expected = {"supplier": {(key,) for key in ids}, "supplier-delivery-kpi": {(key,) for key in ids},
                "supplier.name": {(key, name) for key, name, _ in source},
                "supplier.delivery_performance": {(key, key) for key in ids},
                "supplier-delivery-kpi.on_time_rate": rates}
    for item in draft.items:
        query = _assertion(item, classes, resources).rsplit("\nsource\t\t", 1)[1]
        projected = run(query)
        if item.item_id == "supplier-delivery-kpi.on_time_rate":
            projected = [(key, Decimal(rate)) for key, rate in projected]
        if len(projected) != len(source) or set(projected) != expected[item.item_id]:
            raise ValueError(f"Projection does not match source: {item.item_id}")
    return len(source), len(expected)


if __name__ == "__main__":
    rows, shapes = reconcile(mysql_rows)
    print(f"Read-only MySQL rehearsal: {rows} suppliers reconciled across {shapes} shapes; no C2 activation or MCP grant")
