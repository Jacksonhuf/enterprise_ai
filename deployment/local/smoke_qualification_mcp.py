"""Verify the synthetic qualification asset through the unchanged local MCP client."""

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


ASSET = "c305d7944bdb4d3ba56918206449755f"
MAPPING = "abc-val-substitution-qualification"
ITEM = "substitution-qualification"


def verify(call, row):
    assets = {x["asset_id"] for x in call("discover_business_assets", {"limit": 20})["items"]}
    if ASSET not in assets:
        raise ValueError("Qualification asset is not visible in the current MCP release")
    catalog = call("describe_relational_queries", {"asset_id": ASSET})["relational_query_catalog"]
    config = catalog["config"]
    if config["key"] != {"asset_id": ASSET, "mapping_id": MAPPING}:
        raise ValueError("Catalog config does not match the published qualification asset")
    query = lambda payload: call("query_relational_facts", {"config": config, "query": payload})
    count = query({"object_item": ITEM, "operation": "COUNT"})
    if count["rows"][0]["count"] != "1":
        raise ValueError("Qualification COUNT does not match the single approved synthetic row")
    for field, expected in row.items():
        result = query({"object_item": ITEM, "operation": "LIST", "field_item": f"{ITEM}.{field}"})
        convert = Decimal if isinstance(expected, (Decimal, int, float)) and field == "primary_units_per_alternate_unit" else str
        if result["meta"]["has_more"] or len(result["rows"]) != 1:
            raise ValueError(f"Incomplete qualification field {field}")
        actual = convert(result["rows"][0]["value"])
        if actual != convert(expected):
            raise ValueError(f"Qualification field mismatch: {field}")
    call("query_relational_facts", {"config": config, "query": {
        "object_item": ITEM, "operation": "LIST", "field_item": f"{ITEM}.decision",
        "subject": "urn:abc-val:substitution-qualification/NOT_AUTHORIZED"}}, error_code="SCOPE_DENIED")
    print(f"QUALIFICATION MCP PASS: synthetic asset, {len(row)} fields, count, source marker and scope denial")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--token-file", type=Path, required=True)
    args = parser.parse_args()
    expected = json.load(sys.stdin)
    with subprocess.Popen([sys.executable, "-m", "business_mcp.mcp_server"], cwd=ROOT / "business-mcp",
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8",
                          env={**os.environ, "COGNARA_MCP_CLIENT_TOKEN_FILE": str(args.token_file)}) as proc:
        try:
            verify(envelopes(proc), expected)
        finally:
            proc.stdin.close()
