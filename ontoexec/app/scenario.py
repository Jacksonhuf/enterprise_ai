"""场景数据映射层。

**默认以上游 A/B/C 交付的库为准**（`data/upstream.db`，由 `create-database.sql` 转换而来）。
没有上游库时，回退到我们自造的 7 张 CSV（仅用于我们开发自测）。

本体属性 ↔ 物理列的映射全部收敛在本文件。
"""
from __future__ import annotations

import csv
import os
import sqlite3
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from . import upstream
from .config import DATA_DIR, UPSTREAM_RAW

CSV_DB = DATA_DIR / "scenario.db"
RAW_DIR = UPSTREAM_RAW

# ---------------------------------------------------------------- 上游 schema
UP_ENTITY_TABLE: dict[str, str] = {
    "CustomerOrder": "customer_orders",
    "Inventory": "inventory",
    "ProductionOrder": "production_orders",
    "Operation": "operations",
    "WorkCenter": "work_centers",
    "Customer": "customers",
    "FinishedItem": "finished_items",
    "Supplier": "suppliers",
    "BOMLevel": "bom_items",
    "BOMHeader": "bom_headers",
    "Inbound": "inventory_inbound",
    "Routing": "routings",
    "RoutingOperation": "routing_operations",
    "ATPCommitment": "atp_commitments",
    "PurchaseOrder": "purchase_orders",
    "Document": "document",   # 本地补充：上游包不含文档语料
}

UP_PROPERTY_COLUMN: dict[str, dict[str, str]] = {
    "CustomerOrder": {
        "orderId": "order_id", "customerId": "customer_id", "itemId": "item_id",
        "quantity": "quantity", "unit": "unit",
        "requestedDate": "requested_date", "committedDate": "committed_date",
        "orderPriority": "order_priority", "orderType": "order_type",
        "specialRequirements": "special_requirements", "status": "status",
        "createdAt": "created_at",
    },
    "Inventory": {
        "inventoryId": "inventory_id", "itemId": "item_id", "plantId": "plant_id",
        "storageLocation": "storage_location", "onHand": "on_hand_qty",
        "inTransit": "in_transit_qty", "reserved": "reserved_qty",
        "available": "available_qty", "reorderPoint": "reorder_point",
        "lastUpdated": "last_updated", "dataSource": "data_source",
    },
    "ProductionOrder": {
        "woId": "wo_id", "orderId": "order_id", "itemId": "item_id",
        "routingId": "routing_id", "plannedQuantity": "planned_quantity",
        "confirmedQuantity": "confirmed_quantity", "plannedStart": "planned_start",
        "plannedEnd": "planned_end", "actualStart": "actual_start",
        "actualEnd": "actual_end", "forecastEnd": "forecast_end",
        "priority": "priority", "status": "status", "delayRiskScore": "delay_risk_score",
    },
    "Operation": {
        "opId": "op_id", "woId": "wo_id", "sequence": "op_sequence",
        "description": "op_description", "workCenterId": "wc_id",
        "setupHours": "setup_time_hours", "processHoursPerUnit": "process_time_per_unit_hours",
        "queueHours": "queue_time_hours", "moveHours": "move_time_hours",
        "totalLeadTimeHours": "total_lead_time_hours", "parallelFlag": "parallel_flag",
        "status": "status", "completionPercentage": "completion_percentage",
        "qualityHold": "quality_hold_flag",
    },
    "WorkCenter": {
        "workCenterId": "wc_id", "name": "wc_name", "type": "wc_type",
        "plantId": "plant_id", "standardCapacityPerDay": "standard_capacity_per_day",
        "efficiencyFactor": "efficiency_factor",
        "overtimeCapacityPerDay": "overtime_capacity_per_day",
        "overtimeCostRate": "overtime_cost_rate", "bottleneck": "bottleneck_flag",
        "utilizationTarget": "utilization_target",
    },
    "Customer": {
        "customerId": "customer_id", "name": "customer_name", "priority": "priority_level",
        "creditLimit": "credit_limit", "penaltyThresholdDays": "penalty_threshold_days",
        "penaltyRate": "penalty_rate", "deliveryReliability": "delivery_reliability",
        "complaintSensitivity": "complaint_sensitivity", "accountManager": "account_manager",
    },
    "FinishedItem": {
        "itemId": "item_id", "description": "item_description", "category": "item_category",
        "safetyStock": "safety_stock", "minOrderQuantity": "min_order_quantity",
        "lotSizeRule": "lot_size_rule", "shelfLifeDays": "shelf_life_days",
        "abcClass": "abc_classification",
    },
    "Supplier": {
        "supplierId": "supplier_id", "name": "supplier_name", "tier": "supplier_tier",
        "standardLeadTimeDays": "standard_lt_days", "rushLeadTimeDays": "rush_lt_days",
        "leadTimeVariability": "lt_variability", "moq": "moq",
        "capacityLimit": "capacity_limit", "onTimeRate": "on_time_rate",
        "qualityPassRate": "quality_pass_rate", "averageDelayDays": "average_delay_days",
        "geoRiskLevel": "geo_risk_level", "singleSource": "single_source_flag",
    },
    "Inbound": {
        "inboundId": "inbound_id", "itemId": "item_id", "sourceType": "source_type",
        "sourceId": "source_id", "expectedArrivalDate": "expected_arrival_date",
        "quantity": "quantity", "status": "status",
    },
    "BOMHeader": {
        "bomId": "bom_id", "parentItemId": "parent_item_id",
        "bomVersion": "bom_version", "effectiveFrom": "effective_from",
        "effectiveTo": "effective_to",
    },
    "BOMLevel": {
        "bomItemId": "bom_item_id", "bomId": "bom_id", "childItemId": "child_item_id",
        "level": "level", "quantityPer": "quantity_per", "scrapFactor": "scrap_factor",
        "phantom": "phantom_flag", "purchaseOrMake": "purchase_or_make",
    },
    "RoutingOperation": {
        "routingOpId": "routing_op_id", "routingId": "routing_id",
        "opSequence": "op_sequence", "workCenterId": "wc_id",
        "setupHours": "standard_setup_hours", "processHoursPerUnit": "standard_process_hours",
    },
    "Routing": {
        "routingId": "routing_id", "itemId": "item_id", "version": "routing_version",
        "type": "routing_type", "totalLeadTimeDays": "total_lead_time_days",
        "bottleneckWorkCenter": "bottleneck_wc_id",
        "minBatchSize": "min_batch_size", "maxBatchSize": "max_batch_size",
    },
    "ATPCommitment": {
        "commitmentId": "commitment_id", "orderId": "order_id",
        "version": "commitment_version", "committedDate": "committed_date",
        "type": "commitment_type", "confidenceScore": "confidence_score",
        "riskLevel": "risk_level", "reasonChain": "reason_chain_json",
        "costImpact": "cost_impact", "createdBy": "created_by",
        "createdAt": "created_at", "actualDeliveryDate": "actual_delivery_date",
        "deviationDays": "deviation_days",
    },
    "PurchaseOrder": {
        "poId": "po_id", "supplierId": "supplier_id", "itemId": "item_id",
        "quantity": "ordered_quantity", "expectedArrival": "expected_arrival_date", "status": "status",
    },
    "Document": {
        "docId": "doc_id", "itemId": "item_id", "docType": "doc_type",
        "title": "title", "content": "content",
    },
}

# ---------------------------------------------------------------- 本地 CSV（回退）
CSV_ENTITY_TABLE = {
    "CustomerOrder": "customer_order", "Inventory": "inventory",
    "ProductionOrder": "production_order", "Operation": "operation",
    "WorkCenter": "work_center", "Document": "document",
}
CSV_PROPERTY_COLUMN = {
    "CustomerOrder": {"orderId": "order_id", "customerId": "customer_id", "itemId": "item_id",
                      "quantity": "quantity", "requestedDate": "requested_date",
                      "committedDate": "committed_date", "orderPriority": "order_priority",
                      "orderType": "order_type", "status": "status"},
    "Inventory": {"inventoryId": "inventory_id", "itemId": "item_id", "plantId": "plant_id",
                  "onHand": "on_hand_qty", "inTransit": "in_transit_qty",
                  "reserved": "reserved_qty", "available": "available_qty"},
    "ProductionOrder": {"woId": "wo_id", "orderId": "order_id", "itemId": "item_id",
                        "plannedQuantity": "planned_quantity", "plannedEnd": "planned_end",
                        "forecastEnd": "forecast_end", "status": "status",
                        "delayRiskScore": "delay_risk_score"},
    "Operation": {"opId": "op_id", "woId": "wo_id", "sequence": "op_sequence",
                  "workCenterId": "wc_id", "setupHours": "setup_time_hours",
                  "processHoursPerUnit": "process_time_per_unit_hours",
                  "queueHours": "queue_time_hours", "moveHours": "move_time_hours"},
    "WorkCenter": {"workCenterId": "wc_id", "name": "wc_name", "plantId": "plant_id",
                   "standardCapacityPerDay": "standard_capacity_per_day",
                   "efficiencyFactor": "efficiency_factor",
                   "overtimeCapacityPerDay": "overtime_capacity_per_day",
                   "bottleneck": "bottleneck_flag"},
    "Document": {"docId": "doc_id", "itemId": "item_id", "docType": "doc_type",
                 "title": "title", "content": "content"},
}

DOC_TABLE = "document"


def use_upstream() -> bool:
    return upstream.UPSTREAM_DB.exists()


def source() -> str:
    return "upstream(A/B/C)" if use_upstream() else "local-csv"


def database_status() -> str:
    """Read-only business SQL probe; never creates or migrates the database."""
    upstream_mode = use_upstream()
    database = upstream.UPSTREAM_DB if upstream_mode else CSV_DB
    if not database.is_file():
        return "UNAVAILABLE"
    connection = None
    try:
        uri = database.resolve().as_uri() + "?mode=ro"
        connection = sqlite3.connect(uri, uri=True, timeout=1)
        if upstream_mode:
            schema = {
                UP_ENTITY_TABLE[entity]: set(mapping.values())
                for entity, mapping in UP_PROPERTY_COLUMN.items()
                if entity != "Document"
            }
        else:
            schema = {
                table: set(columns)
                for table, columns in CSV_TABLES.items()
            }
        for table, required_columns in schema.items():
            columns = {
                row[1]
                for row in connection.execute(
                    f'PRAGMA table_info("{table}")'
                ).fetchall()
            }
            if not required_columns.issubset(columns):
                raise ValueError("required business table columns are missing")
        return "AVAILABLE"
    except (OSError, sqlite3.Error, ValueError):
        return "UNAVAILABLE"
    finally:
        if connection is not None:
            connection.close()


def connect() -> sqlite3.Connection:
    db = upstream.UPSTREAM_DB if use_upstream() else CSV_DB
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    return conn


@contextmanager
def transaction() -> Iterator[sqlite3.Connection]:
    conn = connect()
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def table_of(entity: str) -> str:
    from .errors import DeError
    table = (UP_ENTITY_TABLE if use_upstream() else CSV_ENTITY_TABLE).get(entity)
    if not table:
        raise DeError("INVALID_REQUEST", f"未知实体：{entity}", stage="D2",
                      detail={"entity": entity,
                              "known": sorted((UP_ENTITY_TABLE if use_upstream()
                                               else CSV_ENTITY_TABLE).keys())})
    return table


def columns_of(entity: str) -> dict[str, str]:
    return (UP_PROPERTY_COLUMN if use_upstream() else CSV_PROPERTY_COLUMN).get(entity, {})


def sample(entity: str, limit: int = 3) -> list[dict[str, Any]]:
    from .errors import DeError
    if limit < 1:
        raise DeError("INVALID_REQUEST", "limit 必须为正整数")
    limit = min(limit, 1000)
    t = table_of(entity)
    with transaction() as c:
        return [dict(r) for r in c.execute(f'SELECT * FROM "{t}" LIMIT ?', (limit,)).fetchall()]


# ---------------------------------------------------------------- CSV 回退构建
CSV_TABLES: dict[str, list[str]] = {
    "customer_order": ["order_id", "customer_id", "item_id", "quantity", "requested_date",
                       "committed_date", "order_priority", "order_type", "status"],
    "inventory": ["inventory_id", "item_id", "plant_id", "on_hand_qty", "in_transit_qty",
                  "reserved_qty", "available_qty", "data_source"],
    "production_order": ["wo_id", "order_id", "item_id", "planned_quantity", "planned_end",
                         "forecast_end", "status", "delay_risk_score"],
    "operation": ["op_id", "wo_id", "op_sequence", "wc_id", "setup_time_hours",
                  "process_time_per_unit_hours", "queue_time_hours", "move_time_hours"],
    "work_center": ["wc_id", "wc_name", "plant_id", "standard_capacity_per_day",
                    "efficiency_factor", "overtime_capacity_per_day", "bottleneck_flag"],
    "document": ["doc_id", "item_id", "doc_type", "title", "content"],
}
CSV_OF_TABLE = {
    "customer_order": "customer_orders.csv", "inventory": "inventory.csv",
    "production_order": "production_orders.csv", "operation": "operations.csv",
    "work_center": "work_centers.csv", "document": "documents.csv",
}


def build(force: bool = False) -> dict[str, int]:
    CSV_DB.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    conn = None
    counts: dict[str, int] = {}
    try:
        with tempfile.NamedTemporaryFile(
            dir=CSV_DB.parent,
            prefix=f"{CSV_DB.stem}-",
            suffix=".tmp.db",
            delete=False,
        ) as handle:
            temporary = handle.name
        conn = sqlite3.connect(temporary)
        for table, cols in CSV_TABLES.items():
            conn.execute(f"CREATE TABLE {table}({','.join(c + ' TEXT' for c in cols)})")
            src = RAW_DIR / CSV_OF_TABLE[table]
            rows: list[tuple] = []
            if src.exists():
                with src.open(encoding="utf-8-sig", newline="") as f:
                    for r in csv.DictReader(f):
                        rows.append(tuple(r.get(c, "") for c in cols))
            conn.executemany(
                f"INSERT INTO {table} VALUES ({','.join('?' * len(cols))})", rows)
            counts[table] = len(rows)
        conn.commit()
        conn.close()
        conn = None
        os.replace(temporary, CSV_DB)
        temporary = None
    finally:
        if conn is not None:
            conn.close()
        if temporary and os.path.exists(temporary):
            os.unlink(temporary)
    return counts


def ensure() -> dict[str, int]:
    if use_upstream():
        return {}
    if not CSV_DB.exists():
        return build()
    return {}
