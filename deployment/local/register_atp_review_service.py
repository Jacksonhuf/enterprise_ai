"""Register replenishment-gap v1.5 with additive synthetic work-center load and ATP plan output."""

import argparse
import json
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "ontoexec"))
from app import e, store  # noqa: E402


SERVICE_ID = "replenishment-gap"
VERSION = "v1.5"
ORDER_ASSET = "7877fb757aed4d6dadbe9abf149e5329"
DEFINITION = {
    "service_id": SERVICE_ID, "version": VERSION, "kind": "SCENARIO",
    "purpose": "补货缺口分析 v1.5：保留原始缺口、合成净缺口与合成日负荷，追加合成 ATP 方案比较（SYNTHETIC_LOCAL_TEST_ONLY）",
    "input_schema": {
        "type": "object", "required": ["order_id", "target_quantity"], "additionalProperties": False,
        "properties": {
            "order_id": {"type": "string", "minLength": 1, "maxLength": 50,
                         "pattern": r"^[A-Za-z0-9][A-Za-z0-9_-]{0,49}(?![\s\S])"},
            "target_quantity": {"type": "integer", "minimum": 1, "maximum": 100000},
            "required_date": {"type": "string", "pattern": r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$"},
            "include_work_center_load": {"type": "boolean", "default": True},
            "include_atp_plans": {"type": "boolean", "default": True},
        },
    },
    "output_schema": {"type": "object"},
    "dependencies": {"assets": [ORDER_ASSET], "capabilities": ["BASIC_RULE"]},
    "constraints": {"max_steps": 4, "fail_policy": "FAIL_FAST"},
    "steps": [{
        "id": "planning-review", "type": "RULE",
        "rule_ref": "rule.fg.governed_replenishment_netted",
        "target_asset": ORDER_ASSET,
        "inputs": {"order_id": "$input.order_id", "target_quantity": "$input.target_quantity",
                   "required_date": "$input.required_date",
                   "include_work_center_load": "$input.include_work_center_load",
                   "include_atp_plans": "$input.include_atp_plans"},
        "output_as": "planning-review",
    }],
    "output_mapping": {
        "summary": "$planning-review.detail.summary",
        "type": "$planning-review.detail.type",
        "columns": "$planning-review.detail.columns",
        "rows": "$planning-review.detail.rows",
        "net_type": "$planning-review.detail.net_type",
        "net_columns": "$planning-review.detail.net_columns",
        "net_rows": "$planning-review.detail.net_rows",
        "net_summary": "$planning-review.detail.net_summary",
        "net_status": "$planning-review.detail.net_status",
        "load_columns": "$planning-review.detail.load_columns",
        "load_rows": "$planning-review.detail.load_rows",
        "load_summary": "$planning-review.detail.load_summary",
        "load_status": "$planning-review.detail.load_status",
        "work_center_id": "$planning-review.detail.work_center_id",
        "load_plant_id": "$planning-review.detail.load_plant_id",
        "load_timezone": "$planning-review.detail.load_timezone",
        "load_start_date": "$planning-review.detail.load_start_date",
        "load_end_date": "$planning-review.detail.load_end_date",
        "load_snapshot_utc": "$planning-review.detail.load_snapshot_utc",
        "load_policy": "$planning-review.detail.load_policy",
        "work_center_provenance": "$planning-review.detail.work_center_provenance",
        "atp_status": "$planning-review.detail.atp_status",
        "atp_columns": "$planning-review.detail.atp_columns",
        "atp_rows": "$planning-review.detail.atp_rows",
        "atp_summary": "$planning-review.detail.atp_summary",
        "atp_plan_ids": "$planning-review.detail.atp_plan_ids",
        "atp_ranked_plan_ids": "$planning-review.detail.atp_ranked_plan_ids",
        "atp_confidence_score": "$planning-review.detail.atp_confidence_score",
        "atp_currency": "$planning-review.detail.atp_currency",
        "atp_as_of": "$planning-review.detail.atp_as_of",
        "atp_requested_on": "$planning-review.detail.atp_requested_on",
        "atp_quantity": "$planning-review.detail.atp_quantity",
        "atp_provenance": "$planning-review.detail.atp_provenance",
        "calculation_inputs": "$planning-review.detail.calculation_inputs",
        "line_outcomes": "$planning-review.detail.line_outcomes",
        "provenance": "$planning-review.detail.provenance",
        "required_date": "$planning-review.detail.required_date",
        "snapshot_date": "$planning-review.detail.snapshot_date",
        "qualification_receipts": "$planning-review.detail.qualification_receipts",
        "stock_receipts": "$planning-review.detail.stock_receipts",
    },
}


def register(apply=False):
    existing = store.get_service(SERVICE_ID, VERSION)
    if existing and existing != DEFINITION:
        raise ValueError("Existing service definition differs; refusing replacement")
    published = any(row.get("service_id") == SERVICE_ID and row.get("version") == VERSION
                    and row.get("status") == "PUBLISHED" for row in e.catalog())
    if apply and not existing:
        e.define(DEFINITION)
    if apply and not published:
        e.publish(SERVICE_ID, VERSION, "INTERNAL_APPLICATION")
    return {"applied": apply, "definition_matches": (existing == DEFINITION) if existing else False,
            "published": published or apply, "service": f"{SERVICE_ID}@{VERSION}"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    print(json.dumps(register(args.apply)))
