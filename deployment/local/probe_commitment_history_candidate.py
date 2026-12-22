"""Rehearse the historical ATP mapping against MySQL without persistent writes."""

from decimal import Decimal

from cognitive_platform.domains.a_assets.a5_model import Anchor, ClassItem, Resource
from cognitive_platform.domains.c_resources.c2_obda import _assertion
from scripts.poc.abc_val.commitment_history_mapping import candidate

from probe_supplier_performance_candidate import SCHEMA, mysql_rows
from types import SimpleNamespace


VIEW_SQL = (
    "SELECT commitment_id, CONVERT(order_id USING utf8mb4) COLLATE utf8mb4_general_ci AS order_id, "
    "commitment_version, committed_date, confidence_score, commitment_type, cost_impact FROM atp_commitments"
)
KEY = "mcp_atp_commitment_rehearsal"


def reconcile(run):
    history = run("SELECT commitment_id,order_id,commitment_version,committed_date,confidence_score,commitment_type,cost_impact FROM atp_commitments")
    if not history or any(len(row) != 7 or "NULL" in row or "" in row for row in history):
        raise ValueError("Incomplete ATP records")
    if len({row[0] for row in history}) != len(history):
        raise ValueError("Historical ATP identities are ambiguous")
    order_keys = set(run("SELECT order_id FROM customer_orders"))
    if any((row[1],) not in order_keys for row in history):
        raise ValueError("Stored commitment has no exact order link")
    if any(not Decimal(0) <= Decimal(row[4]) <= Decimal(100) for row in history):
        raise ValueError("Confidence is outside the approved 0–100 scale")
    # Synthetic anchor only for SQL compilation; this is not a reviewed asset.
    anchor = Anchor(domain="abc-val", model="supply-chain", version="1.1.0", digest="0" * 64)
    def resource(name):
        return Resource(resource_id=name, source_id="demo", revision=1, source_revision=1)

    draft = candidate(anchor, resource("history"), resource("orders"))
    classes = {item.item_id: item for item in draft.items if isinstance(item, ClassItem)}
    relations = {"history": SimpleNamespace(database=SCHEMA, table=KEY, columns=(("commitment_id", "string"),)),
                 "orders": SimpleNamespace(database=SCHEMA, table="customer_orders", columns=(("order_id", "string"),))}
    fields = {"atp-commitment.order": (1, str), "atp-commitment.commitment_version": (2, int),
              "atp-commitment.commitment_committed_date": (3, str), "atp-commitment.confidence_score": (4, Decimal),
              "atp-commitment.commitment_type": (5, str), "atp-commitment.cost_impact": (6, Decimal)}

    for item in draft.items:
        if item.item_id == "customer-order":
            continue  # This draft does not offer a stand-alone order LIST.
        sql = _assertion(item, classes, relations).rsplit("\nsource\t\t", 1)[1]
        rows = run(f"CREATE TEMPORARY TABLE `{KEY}` AS {VIEW_SQL};\n{sql}")
        if isinstance(item, ClassItem):
            expected = {(row[0],) for row in history}
        else:
            index, convert = fields[item.item_id]
            rows = [(key, convert(raw)) for key, raw in rows]
            expected = {(row[0], convert(row[index])) for row in history}
        if len(rows) != len(history) or set(rows) != expected:
            raise ValueError(f"Projection disagrees with source: {item.item_id}")
    return len(history), len(fields) + 1


if __name__ == "__main__":
    count, shapes = reconcile(mysql_rows)
    print(f"Read-only ATP history: {count} recorded commitments reconciled across {shapes} shapes; no publication or grant")
