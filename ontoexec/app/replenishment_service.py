"""D/E replenishment rule backed by governed C2 facts for the isolated asset."""
import os
from datetime import datetime, timezone
from decimal import Decimal

from .adapters_http import HttpC2Adapter
from .errors import DeError
from .replenishment_facts import StockFact
from .replenishment_queries import ReplenishmentQueries
from .replenishment_resolution import BomIdentity, resolve_gaps

LABELS = {"COMP_CHIP_X1": "芯片", "COMP_BOARD_A": "电路板",
          "COMP_CASE_A": "外壳", "COMP_TESTKIT": "测试套件"}


def run(order: str, target: int, ctx: dict):
    asset = ctx.get("asset") or {}
    config = asset.get("config_ref") or {}
    if (config.get("key") or {}).get("mapping_id") != "abc-val-replenishment":
        raise DeError("CAPABILITY_UNAVAILABLE", "补货资产未绑定受权数据映射", stage="D2")
    base = os.getenv("DE_A4_URL", "").strip()
    if not base:
        raise DeError("CAPABILITY_UNAVAILABLE", "缺少受信查询地址", stage="D2")
    reader = ReplenishmentQueries(HttpC2Adapter(base), ctx)
    finished_refs = reader.read_relationship(
        "customer-order", "orders", subject=f"urn:abc-val:customer-order/{order}",
    )
    prefix = "urn:abc-val:finished-item/"
    if len(finished_refs) != 1 or not finished_refs[0].startswith(prefix):
        raise DeError("EXECUTION_ERROR", "订单未关联唯一成品", stage="D2")
    finished_iri = finished_refs[0]
    finished_id = finished_iri.removeprefix(prefix)
    bom_paths = sorted(reader.read_relationship(
        "finished-item", "finished-item.bom", subject=finished_iri))
    if not bom_paths:
        raise DeError("EXECUTION_ERROR", "BOM 行数不完整", stage="D2")
    quantity = reader.read("bom-line", "bom-line.quantity_per")
    scrap = reader.read("bom-line", "bom-line.scrap_factor")
    child = reader.read("bom-line", "bom-line.bom_child_material_key")
    version = reader.read("bom-line", "bom-line.bom_version")
    available = reader.read("stock-quantity", "stock-quantity.available_qty")
    item_key = reader.read("inventory", "inventory.inventory_material_key")
    plant = reader.read("inventory", "inventory.inventory_plant_id")
    updated = reader.read("inventory", "inventory.last_updated")
    inventory_quantities = reader.read_relationships("inventory", "inventory.quantity")
    if not (item_key.keys() == inventory_quantities.keys() == plant.keys() == updated.keys()):
        raise DeError("EXECUTION_ERROR", "库存字段未覆盖同一组记录", stage="D2")
    if not (set(bom_paths) == quantity.keys() == scrap.keys() == child.keys() == version.keys()):
        raise DeError("EXECUTION_ERROR", "BOM 字段未覆盖同一组记录", stage="D2")
    by_item = {}
    seen_stock = set()
    for inventory_iri, item in item_key.items():
        targets = inventory_quantities[inventory_iri]
        if len(targets) != 1 or targets[0] not in available or targets[0] in seen_stock or item in by_item:
            raise DeError("EXECUTION_ERROR", "库存记录不完整或不唯一", stage="D2")
        seen_stock.add(targets[0])
        by_item[item] = (Decimal(available[targets[0]]), plant[inventory_iri], updated[inventory_iri])
    if seen_stock != available.keys() or finished_id not in by_item:
        raise DeError("EXECUTION_ERROR", "缺少成品可用量", stage="D2")
    finished = by_item.pop(finished_id)
    snapshots = {value[2] for value in by_item.values()} | {finished[2]}
    if len(snapshots) != 1:
        raise DeError("EXECUTION_ERROR", "库存快照不一致", stage="D2")
    as_of = datetime.fromisoformat(snapshots.pop())
    # This local source exposes its snapshot clock as a timezone-naive SQL DATETIME.
    if as_of.tzinfo is None:
        as_of = as_of.replace(tzinfo=timezone.utc)
    lines = {}
    for path in bom_paths:
        item = child[path]
        lines[path] = BomIdentity(finished_id, item,
                                  version[path], Decimal(quantity[path]), Decimal(scrap[path]))
    make, gaps = resolve_gaps(
        target, finished_item_id=finished_id, plant_id=finished[1], snapshot=as_of,
        bom_version=next(iter(version.values())),
        expected_line_ids=frozenset(bom_paths), lines=lines,
        stock=tuple([StockFact(finished_id, finished[1], as_of, finished[0])] +
                    [StockFact(key, value[1], as_of, value[0]) for key, value in by_item.items()]),
    )
    rows = [[LABELS.get(g.item_id, g.item_id), f"{g.required.normalize():f}",
             f"{g.available.normalize():f}", f"{g.gap.normalize():f}"] for g in gaps]
    summary = (f"{order}目标数量{target}，成品可用{finished[0].normalize():f}，"
               f"待产{make.normalize():f}。数据来自受权本体查询，快照"
               f"{as_of.date().isoformat()}。")
    return {"value": True, "detail": {
        "type": "TABLE",
        "columns": [{"name": "物料", "data_type": "STRING"},
                    {"name": "需求量", "data_type": "DECIMAL"},
                    {"name": "当前可用", "data_type": "DECIMAL"},
                    {"name": "原始缺口", "data_type": "DECIMAL"}],
        "rows": rows, "summary": summary,
        "calculation_inputs": {"target_quantity": target,
                               "finished_available": format(finished[0], 'f'),
                               "production_quantity": format(make, 'f'),
                               "material_factors": {LABELS.get(lines[p].item_id, lines[p].item_id):
                                                     f"{(lines[p].quantity_per * lines[p].scrap_factor).normalize():f}"
                                                    for p in bom_paths}},
        "finished_item_id": finished_id,
        "snapshot_date": as_of.date().isoformat(),
        "c2_receipts": reader.receipts,
    }}
