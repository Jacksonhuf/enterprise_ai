"""Read-only MySQL rehearsal of generated A5 SQL; no mapping is published."""

from decimal import Decimal
import subprocess
from types import SimpleNamespace

from cognitive_platform.domains.a_assets.a5_model import Anchor, ClassItem, Resource
from cognitive_platform.domains.c_resources.c2_obda import _assertion
from scripts.poc.abc_val.inbound_purchase_mapping import candidate, inbound_number_candidate


SCHEMA = "Ontology_Demo_Database"
TEMP_TABLE = "mcp_purchase_inbound_rehearsal"


def run_sql(sql):
    return subprocess.run(["mysql", "--protocol=socket", "-NB", "-D", SCHEMA],
                          input=sql, text=True, capture_output=True, check=True).stdout.splitlines()


def main():
    # The placeholder anchor is for SQL generation only. It is not approval or
    # evidence of an active A5/C2 configuration.
    anchor = Anchor(domain="abc-val", model="supply-chain", version="1.2.0", digest="0" * 64)
    def res(name):
        return Resource(resource_id=name, source_id="demo", revision=1, source_revision=1)

    mapping = candidate(anchor, res("inbound"), res("purchase"))
    snapshots = {
        "inbound": SimpleNamespace(database=SCHEMA, table=TEMP_TABLE, columns=(("inbound_id", "string"),)),
        "purchase": SimpleNamespace(database=SCHEMA, table="purchase_orders", columns=(("po_id", "string"),)),
    }
    source_sql = (
        "SELECT inbound_id, source_id, expected_arrival_date, quantity FROM inventory_inbound "
        "WHERE BINARY source_type = BINARY 'PO'"
    )
    source = [line.split("\t") for line in run_sql(source_sql + ";")]
    if not source or any(len(row) != 4 or "NULL" in row for row in source):
        raise RuntimeError("Source is empty or incomplete")
    if len({row[0] for row in source}) != len(source):
        raise RuntimeError("Source IDs are not unique")

    def compiled(item_id, draft=mapping):
        item = next(i for i in draft.items if i.item_id == item_id)
        aliases = {i.item_id: i for i in draft.items if isinstance(i, ClassItem)}
        sql = _assertion(item, aliases, snapshots).split("\nsource\t\t", 1)[1]
        setup = f"CREATE TEMPORARY TABLE `{TEMP_TABLE}` AS {source_sql};\n"
        return [tuple(v.split("\t")) for v in run_sql(setup + sql + ";")]

    checks = {
        "inbound": {(row[0],) for row in source},
        "inbound.expected_arrival": {(row[0], row[2]) for row in source},
        "inbound.quantity": {(row[0], Decimal(row[3])) for row in source},
        "inbound.purchase_reference": {(row[0], row[1]) for row in source},
    }
    for selector, expected in checks.items():
        rows = compiled(selector)
        if selector == "inbound.quantity":
            rows = [(key, Decimal(value)) for key, value in rows]
        if len(rows) != len(expected) or set(rows) != expected:
            raise RuntimeError(f"Generated SQL did not match source: {selector}")
        print(f"{selector}: {len(rows)} rows reconciled")
    narrow = inbound_number_candidate(anchor, res("inbound"))
    rows = compiled("inbound.po_id", narrow)
    if len(rows) != len(source) or set(rows) != {(row[0], row[1]) for row in source}:
        raise RuntimeError("Generated scalar purchase-order numbers do not match the source")
    print(f"inbound.po_id: {len(rows)} rows reconciled")
    print("SQL rehearsal only; no persistent data change, A5/C2 publication or MCP grant")


if __name__ == "__main__":
    main()
