"""Operator acceptance: discover, read, reconcile and deny through unchanged MCP."""

import argparse
from decimal import Decimal
import json
import os
from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "business-mcp/tools"))
sys.path.insert(0, str(ROOT / "business-mcp"))
from smoke_shared_demo import envelopes


ASSETS = {
    "supplier-performance": ("e6fef189117f4e9985d15d066d84b3db", "supplier"),
    "commitment-history": ("2b783c735856419d98b9efbc2190c2c2", "atp-commitment"),
}


def verify(call, kind, rows):
    asset, item = ASSETS[kind]
    ids = {x["asset_id"] for x in call("discover_business_assets", {"limit": 20})["items"]}
    if asset not in ids:
        return False
    catalog = call("describe_relational_queries", {"asset_id": asset})["relational_query_catalog"]
    config = catalog["config"]
    assert config["key"] == {"asset_id": asset, "mapping_id": f"abc-val-{kind}"}

    def query(root, operation, **params):
        return call("query_relational_facts", {"config": config, "query": {
            "object_item": root, "operation": operation, **params}})

    if query(item, "COUNT")["rows"][0]["count"] != str(len(rows)):
        raise ValueError("Authorized row count disagrees with the approved source")
    if kind == "supplier-performance":
        if len(rows) != 5 or any(not isinstance(row, (tuple, list)) or len(row) != 3 for row in rows):
            raise ValueError("Expected the five reviewed supplier records")
        fields = [
            (item, "supplier.name", {f"urn:abc-val:supplier/{key}": name for key, name, _ in rows}, str),
            (item, "supplier.delivery_performance", {f"urn:abc-val:supplier/{key}": f"urn:abc-val:supplier-delivery-kpi/{key}"
                                                       for key, _, _ in rows}, str),
            ("supplier-delivery-kpi", "supplier-delivery-kpi.on_time_rate",
             {f"urn:abc-val:supplier-delivery-kpi/{key}": Decimal(value) for key, _, value in rows}, Decimal),
        ]
    else:
        if len(rows) != 2 or any(not isinstance(row, (tuple, list)) or len(row) != 7 for row in rows):
            raise ValueError("Expected the two reviewed history records")
        fields = [(item, f"atp-commitment.{field}", {f"urn:abc-val:atp-commitment/{row[0]}": convert(row[i]) for row in rows}, convert)
                  for i, field, convert in [(2, "commitment_version", int), (3, "commitment_committed_date", str),
                                            (4, "confidence_score", Decimal), (5, "commitment_type", str),
                                            (6, "cost_impact", Decimal)]]
        fields.append((item, "atp-commitment.order", {f"urn:abc-val:atp-commitment/{r[0]}": f"urn:abc-val:customer-order/{r[1]}"
                                                    for r in rows}, str))
    for root, field, values, convert in fields:
        found = query(root, "LIST", field_item=field)
        assert not found["meta"]["has_more"] and len(found["rows"]) == len(values)
        assert {r["subject"]: convert(r["value"]) for r in found["rows"]} == values
        call("query_relational_facts", {"config": config, "query": {"object_item": root, "operation": "LIST",
             "field_item": field, "subject": "urn:abc-val:outside/NOT_AUTHORIZED"}}, error_code="SCOPE_DENIED")
    print(f"{kind}: {len(rows)} rows, {len(fields)} fields reconciled, out-of-scope queries denied")
    return True


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("kind", choices=ASSETS)
    cli.add_argument("--token-file", type=Path, required=True)
    args = cli.parse_args()
    # Trusted operator prepares expected rows separately from the MCP caller.
    # Input is stdin, kept in memory, and not printed on success.
    expected = json.load(sys.stdin)
    with subprocess.Popen([sys.executable, "-m", "business_mcp.mcp_server"], cwd=ROOT / "business-mcp",
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8",
                          env={**os.environ, "COGNARA_MCP_CLIENT_TOKEN_FILE": str(args.token_file)}) as proc:
        try:
            if not verify(envelopes(proc), args.kind, expected):
                raise SystemExit(f"NOT_PUBLISHED: {args.kind} is not visible in the current authorized MCP release")
        finally:
            proc.stdin.close()
