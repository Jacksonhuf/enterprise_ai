"""D/E replenishment rule backed by governed C2 facts for the isolated asset."""
import os
import re
from datetime import datetime, timezone
from decimal import Decimal, DecimalException, localcontext

from .adapters_http import HttpC2Adapter
from .errors import DeError
from .replenishment_facts import StockFact
from .replenishment_queries import ReplenishmentQueries
from .replenishment_resolution import BomIdentity, resolve_gaps

LABELS = {"COMP_CHIP_X1": "芯片", "COMP_BOARD_A": "电路板",
          "COMP_CASE_A": "外壳", "COMP_TESTKIT": "测试套件"}

LEGACY_RULE_REF = "rule.fg.so1002_replenishment"
GOVERNED_RULE_REF = "rule.fg.governed_replenishment"
REPLENISHMENT_RULE_REFS = frozenset({LEGACY_RULE_REF, GOVERNED_RULE_REF})
NETTED_RULE_REF = "rule.fg.governed_replenishment_netted"
# Match an entire IRI path key (including rejecting a trailing newline). The
# source order_id column allows up to 50 characters; scope is decided by C2.
ORDER_ID_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9_-]{0,49}(?![\s\S])"


def _exact_decimal(value: Decimal) -> str:
    """Drop insignificant zeros without rounding to ambient Decimal precision."""
    text = format(value, "f") if value else "0"
    return text.rstrip("0").rstrip(".") if "." in text else text


def evaluate_governed_rule(inputs: dict, ctx: dict) -> dict:
    """Calculate one authorized order; never fall back to the SO1002 fixture."""
    order = inputs.get("order_id")
    target = inputs.get("target_quantity")
    if not isinstance(order, str) or not re.fullmatch(ORDER_ID_PATTERN, order):
        raise DeError("INVALID_REQUEST", "订单号格式无效", stage="D2")
    if type(target) is not int or not 1 <= target <= 100_000:
        raise DeError("INVALID_REQUEST", "数量必须为1至100000的正整数", stage="D2")
    try:
        return run(order, target, ctx, governed_version=True)
    except (ValueError, DecimalException):
        # Invalid or inconsistent facts must not become an estimate, and raw
        # provider values must not be copied into the error response.
        raise DeError("EXECUTION_ERROR", "补货事实缺失、不一致或无效", stage="D2") from None


def run(order: str, target: int, ctx: dict, *, governed_version: bool = False, facts: dict | None = None):
    asset = ctx.get("asset") or {}
    config = asset.get("config_ref") or {}
    if (config.get("key") or {}).get("mapping_id") != "abc-val-replenishment":
        raise DeError("CAPABILITY_UNAVAILABLE", "补货资产未绑定受权数据映射", stage="D2")
    base = os.getenv("DE_A4_URL", "").strip()
    if not base:
        raise DeError("CAPABILITY_UNAVAILABLE", "缺少受信查询地址", stage="D2")
    reader = ReplenishmentQueries(HttpC2Adapter(base), ctx, strict_receipts=governed_version)
    finished_refs = reader.read_relationship(
        "customer-order", "orders", subject=f"urn:abc-val:customer-order/{order}",
    )
    prefix = "urn:abc-val:finished-item/"
    if len(finished_refs) != 1 or not finished_refs[0].startswith(prefix):
        raise DeError("EXECUTION_ERROR", "订单未关联唯一成品", stage="D2")
    finished_iri = finished_refs[0]
    finished_id = finished_iri.removeprefix(prefix)
    if governed_version and not re.fullmatch(ORDER_ID_PATTERN, finished_id):
        raise DeError("EXECUTION_ERROR", "订单未关联唯一成品", stage="D2")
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
    # A broad read grant can contain BOM rows for several products. The
    # order's governed product→BOM relationship selects the required rows.
    selected_bom = set(bom_paths)
    if any(not selected_bom <= field.keys() for field in (quantity, scrap, child, version)):
        raise DeError("EXECUTION_ERROR", "BOM 字段未覆盖同一组记录", stage="D2")
    if governed_version and any(not re.fullmatch(ORDER_ID_PATTERN, child[path]) for path in bom_paths):
        raise DeError("EXECUTION_ERROR", "BOM 物料标识无效", stage="D2")
    selected_items = {finished_id} | {child[path] for path in bom_paths}
    by_item = {}
    all_inventory = []
    seen_stock = set()
    for inventory_iri, item in item_key.items():
        targets = inventory_quantities[inventory_iri]
        if len(targets) != 1 or targets[0] not in available or targets[0] in seen_stock:
            raise DeError("EXECUTION_ERROR", "库存记录不完整或不唯一", stage="D2")
        seen_stock.add(targets[0])
        all_inventory.append({
            "stock_id": inventory_iri, "item_id": item, "plant_id": plant[inventory_iri],
            "available": Decimal(available[targets[0]]), "updated": updated[inventory_iri],
        })
        if item in selected_items:
            if item in by_item:
                raise DeError("EXECUTION_ERROR", "目标物料库存记录不唯一", stage="D2")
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
        bom_version=version[bom_paths[0]],
        expected_line_ids=frozenset(bom_paths), lines=lines,
        stock=tuple([StockFact(finished_id, finished[1], as_of, finished[0])] +
                    [StockFact(key, value[1], as_of, value[0]) for key, value in by_item.items()]),
    )
    def display(value: Decimal) -> str:
        return _exact_decimal(value) if governed_version else f"{value.normalize():f}"

    rows = [[LABELS.get(g.item_id, g.item_id), display(g.required),
             display(g.available), display(g.gap)] for g in gaps]
    summary = (f"{order}目标数量{target}，成品可用{display(finished[0])}，"
               f"待产{display(make)}。数据来自受权本体查询，快照"
               f"{as_of.date().isoformat()}。")
    with localcontext() as decimal_ctx:
        if governed_version:
            decimal_ctx.prec = 80
        material_factors = {LABELS.get(line.item_id, line.item_id):
                            display(line.quantity_per * line.scrap_factor)
                            for line in lines.values()}
    if facts is not None:
        gap_paths = sorted(bom_paths)
        facts.update({
            "plant_id": finished[1], "snapshot": as_of, "snapshot_text": finished[2],
            "finished_item_id": finished_id, "production_quantity": make,
            "bom_version": version[bom_paths[0]],
            "gaps": [{"path": path, "required": gap.required, "available": gap.available, "gap": gap.gap}
                     for path, gap in zip(gap_paths, gaps)],
            "lines": {path: {"bom_version": version[path], "primary_item_id": child[path],
                             "quantity_per": Decimal(quantity[path]), "scrap_factor": Decimal(scrap[path])}
                      for path in gap_paths},
            "inventory": all_inventory,
        })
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
                                "material_factors": material_factors},
        "finished_item_id": finished_id,
        "snapshot_date": as_of.date().isoformat(),
        **({"snapshot_as_of": finished[2]} if governed_version else {}),
        "c2_receipts": reader.receipts,
    }}
