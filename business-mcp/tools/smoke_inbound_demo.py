"""Read-only real MCP acceptance for the authorized local inbound demo."""

import argparse
from decimal import Decimal
import os
from pathlib import Path
import subprocess
import sys

from smoke_shared_demo import envelopes


ASSET = "c9f09c8bd98341afbc1502a12a07d480"
ORDER_ASSET = "7877fb757aed4d6dadbe9abf149e5329"
FIELDS = ("inbound.po_id", "inbound.expected_arrival", "inbound.quantity")


def verify(call):
    asset_ids = {item["asset_id"] for item in call("discover_business_assets", {"limit": 20})["items"]}
    assert {ASSET, ORDER_ASSET} <= asset_ids
    d = call("describe_relational_queries", {"asset_id": ASSET})
    assert d["status"] == "AVAILABLE"
    catalog = d["relational_query_catalog"]
    config = catalog["config"]
    assert config["key"] == {"asset_id": ASSET, "mapping_id": "abc-val-purchase-inbound"}
    assert {s["field_item"] for s in catalog["selectors"] if s.get("field_item")} == set(FIELDS)

    def query(**params):
        return call("query_relational_facts", {"config": config, "query": {"object_item": "inbound", **params}})

    assert query(operation="COUNT")["rows"][0]["count"] == "2"
    identities = None
    for field in FIELDS:
        first = query(field_item=field, operation="LIST", limit=1)
        second = query(field_item=field, operation="LIST", limit=1, offset=1)
        assert first["meta"]["has_more"] and not second["meta"]["has_more"]
        rows = first["rows"] + second["rows"]
        assert len(rows) == 2 and all(r["value"] for r in rows)
        keys = {r["subject"] for r in rows}
        assert len(keys) == 2 and all(k.startswith("urn:abc-val:inbound/") for k in keys)
        assert identities is None or identities == keys
        identities = keys
        if field == "inbound.quantity":
            assert all(Decimal(r["value"]) >= 0 for r in rows)

    call("query_relational_facts", {"config": config, "query": {"object_item": "inbound", "operation": "LIST",
         "field_item": "inbound.quantity", "subject": "urn:abc-val:inbound/not-authorized"}}, error_code="SCOPE_DENIED")
    old = call("describe_relational_queries", {"asset_id": ORDER_ASSET})["relational_query_catalog"]
    assert call("query_relational_facts", {"config": old["config"],
                "query": {"object_item": "customer-order", "operation": "COUNT"}})["rows"][0]["count"] == "4"
    assert any(x["service_id"] == "replenishment-gap" and x["service_version"] == "v1.4"
               for x in call("list_business_capabilities", {})["items"])
    print("INBOUND MCP PASS: discoverable, 2 subjects, all three fields and pagination, scope denial, old orders and service catalog",
          flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--token-file", type=Path, required=True)
    args = cli.parse_args()
    with subprocess.Popen([sys.executable, "-m", "business_mcp.mcp_server"], stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, text=True, encoding="utf-8",
                          env={**os.environ, "COGNARA_MCP_CLIENT_TOKEN_FILE": str(args.token_file)}) as process:
        try:
            verify(envelopes(process))
        finally:
            process.stdin.close()
