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


def _rows(reader, object_item, field_item):
    return reader._read(object_item, field_item, subject=None, relationship=False)


def run(target: int, ctx: dict):
    asset = ctx.get("asset") or {}
    config = asset.get("config_ref") or {}
    if (config.get("key") or {}).get("mapping_id") != "abc-val-replenishment":
        raise DeError("CAPABILITY_UNAVAILABLE", "补货资产未绑定受权数据映射", stage="D2")
    base = os.getenv("DE_A4_URL", "").strip()
    if not base:
        raise DeError("CAPABILITY_UNAVAILABLE", "缺少受信查询地址", stage="D2")
    reader = ReplenishmentQueries(HttpC2Adapter(base), ctx)
    bom_paths = sorted(set(reader.read_relationship(
        "finished-item", "finished-item.bom", subject="urn:abc-val:finished-item/FG_A100")))
    if len(bom_paths) != 4:
        raise DeError("EXECUTION_ERROR", "BOM 行数不完整", stage="D2")
    quantity = reader.read("bom-line", "bom-line.quantity_per")
    scrap = reader.read("bom-line", "bom-line.scrap_factor")
    child = reader.read("bom-line", "bom-line.bom_child_material_key")
    version = reader.read("bom-line", "bom-line.bom_version")
    available = reader.read("stock-quantity", "stock-quantity.available_qty")
    item_key = reader.read("inventory", "inventory.inventory_material_key")
    plant = reader.read("inventory", "inventory.inventory_plant_id")
    updated = reader.read("inventory", "inventory.last_updated")
    by_item = {}
    for resource, value in available.items():
        inv = resource.rsplit("/", 1)[-1]
        inventory_iri = next(k for k in item_key if k.rsplit("/", 1)[-1] == inv)
        by_item[item_key[inventory_iri]] = (Decimal(value), plant[inventory_iri], updated[inventory_iri])
    if "FG_A100" not in by_item:
        raise DeError("EXECUTION_ERROR", "缺少成品可用量", stage="D2")
    finished = by_item.pop("FG_A100")
    snapshots = {value[2] for value in by_item.values()} | {finished[2]}
    if len(snapshots) != 1:
        raise DeError("EXECUTION_ERROR", "库存快照不一致", stage="D2")
    as_of = datetime.fromisoformat(snapshots.pop()).replace(tzinfo=timezone.utc)
    lines = {}
    for path in bom_paths:
        item = child[path]
        lines[path] = BomIdentity("FG_A100", item,
                                  version[path], Decimal(quantity[path]), Decimal(scrap[path]))
    make, gaps = resolve_gaps(
        target, finished_item_id="FG_A100", plant_id=finished[1], snapshot=as_of,
        bom_version=next(iter(version.values())),
        expected_line_ids=frozenset(bom_paths), lines=lines,
        stock=tuple([StockFact("FG_A100", finished[1], as_of, finished[0])] +
                    [StockFact(key, value[1], as_of, value[0]) for key, value in by_item.items()]),
    )
    rows = [[LABELS.get(g.item_id, g.item_id), f"{g.required.normalize():f}",
             f"{g.available.normalize():f}", f"{g.gap.normalize():f}"] for g in gaps]
    summary = (f"SO1002目标数量{target}，成品可用{finished[0].normalize():f}，"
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
                               "finished_available": int(finished[0]),
                               "production_quantity": int(make),
                               "material_factors": {LABELS.get(lines[p].item_id, lines[p].item_id):
                                                    f"{lines[p].quantity_per.normalize():f}"
                                                    for p in bom_paths}},
        "snapshot_date": as_of.date().isoformat(),
        "c2_receipts": reader.receipts,
    }}
