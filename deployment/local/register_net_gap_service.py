"""Register the isolated synthetic Q13 net-gap service in the local D/E store."""

import argparse
import json
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "ontoexec"))
from app import e, store  # noqa: E402


SERVICE_ID = "replenishment-gap"
VERSION = "v1.3"
ORDER_ASSET = "7877fb757aed4d6dadbe9abf149e5329"
DEFINITION = {
    "service_id": SERVICE_ID, "version": VERSION, "kind": "SCENARIO",
    "purpose": "补货缺口分析 v1.3：保留原始缺口，并附加合成替代资格净缺口字段（SYNTHETIC_LOCAL_TEST_ONLY，不用于真实业务承诺）",
    "input_schema": {
        "type": "object", "required": ["order_id", "target_quantity"], "additionalProperties": False,
        "properties": {
            "order_id": {"type": "string", "minLength": 1, "maxLength": 50,
                         "pattern": r"^[A-Za-z0-9][A-Za-z0-9_-]{0,49}(?![\s\S])"},
            "target_quantity": {"type": "integer", "minimum": 1, "maximum": 100000},
            "required_date": {"type": "string", "pattern": r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$"},
        },
    },
    "output_schema": {"type": "object"},
    "dependencies": {"assets": [ORDER_ASSET], "capabilities": ["BASIC_RULE"]},
    "constraints": {"max_steps": 4, "fail_policy": "FAIL_FAST"},
    "steps": [{
        "id": "net-gap-calculation", "type": "RULE",
        "rule_ref": "rule.fg.governed_replenishment_netted",
        "target_asset": ORDER_ASSET,
        "inputs": {"order_id": "$input.order_id", "target_quantity": "$input.target_quantity",
                   "required_date": "$input.required_date"},
        "output_as": "net-gap-calculation",
    }],
    "output_mapping": {
        "summary": "$net-gap-calculation.detail.summary",
        "type": "$net-gap-calculation.detail.type",
        "columns": "$net-gap-calculation.detail.columns",
        "rows": "$net-gap-calculation.detail.rows",
        "net_type": "$net-gap-calculation.detail.net_type",
        "net_columns": "$net-gap-calculation.detail.net_columns",
        "net_rows": "$net-gap-calculation.detail.net_rows",
        "net_summary": "$net-gap-calculation.detail.net_summary",
        "net_status": "$net-gap-calculation.detail.net_status",
        "calculation_inputs": "$net-gap-calculation.detail.calculation_inputs",
        "line_outcomes": "$net-gap-calculation.detail.line_outcomes",
        "provenance": "$net-gap-calculation.detail.provenance",
        "required_date": "$net-gap-calculation.detail.required_date",
        "snapshot_date": "$net-gap-calculation.detail.snapshot_date",
        "qualification_receipts": "$net-gap-calculation.detail.qualification_receipts",
        "stock_receipts": "$net-gap-calculation.detail.stock_receipts",
    },
}


def register(apply=False):
    existing = store.get_service(SERVICE_ID, VERSION)
    if existing:
        if existing != DEFINITION:
            raise ValueError("Existing service definition differs; refusing replacement")
    elif apply:
        e.define(DEFINITION)
    published = any(row.get("service_id") == SERVICE_ID and row.get("version") == VERSION
                    and row.get("status") == "PUBLISHED" for row in e.catalog())
    if apply and not published:
        e.publish(SERVICE_ID, VERSION, "INTERNAL_APPLICATION")
    return {"applied": apply, "definition_matches": (existing == DEFINITION) if existing else False,
            "published": published or apply, "service": f"{SERVICE_ID}@{VERSION}"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    print(json.dumps(register(args.apply)))
