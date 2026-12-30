"""Synthetic-acceptance net-gap rule using governed inventory and qualification C2."""

from datetime import date, datetime, timezone
from decimal import Decimal, DecimalException, localcontext
from fractions import Fraction
import os
from pathlib import Path
import re

from .adapters_http import HttpC2Adapter
from .errors import DeError
from .fg_json_store import loads_json
from .replenishment_queries import ReplenishmentQueries
from .replenishment_service import NETTED_RULE_REF, ORDER_ID_PATTERN, run
from .substitution_calculation import AlternateStock, BomLineScope, RawShortage
from .substitution_execution import execute_substitution
from .substitution_read import read_qualifications


MARKER = "SYNTHETIC_LOCAL_TEST_ONLY"
QUALIFICATION_ASSET = "c305d7944bdb4d3ba56918206449755f"
QUALIFICATION_MAPPING = "abc-val-substitution-qualification"
QUALIFICATION_OBJECT = "substitution-qualification"
FLAG = "DE_ENABLE_SYNTHETIC_NETTED_RULE"
MANIFEST_ENV = "DE_SYNTHETIC_QUALIFICATION_MANIFEST"


def _text(value: Fraction | None) -> str | None:
    if value is None:
        return None
    denominator = value.denominator
    for factor in (2, 5):
        while denominator % factor == 0:
            denominator //= factor
    if denominator != 1:
        return f"{value.numerator}/{value.denominator}"
    with localcontext() as context:
        context.prec = 80
        number = Decimal(value.numerator) / Decimal(value.denominator)
        return format(number.normalize(), "f")


def _fraction(value: dict | None) -> Fraction | None:
    if value is None:
        return None
    return Fraction(int(value["numerator"]), int(value["denominator"]))


def _manifest() -> dict:
    raw = os.getenv(MANIFEST_ENV, "").strip()
    if not raw:
        raise DeError("CAPABILITY_UNAVAILABLE", "净缺口验收未配置替代资格清单", stage="D2")
    try:
        value = loads_json(Path(raw).read_bytes())
        config = value["config"]
        key = config["key"]
        scope = value["scope"]
        subjects = scope["subject_iris"]
        if (value.get("asset_id") != QUALIFICATION_ASSET or value.get("mapping_id") != QUALIFICATION_MAPPING
                or key != {"asset_id": QUALIFICATION_ASSET, "mapping_id": QUALIFICATION_MAPPING}
                or type(subjects) is not list or not subjects or any(not isinstance(s, str) or not s for s in subjects)):
            raise ValueError
        return value
    except (OSError, ValueError, KeyError, TypeError):
        raise DeError("CAPABILITY_UNAVAILABLE", "替代资格清单不可用或范围不匹配", stage="D2") from None


def evaluate_netted_rule(inputs: dict, ctx: dict) -> dict:
    """Calculate the synthetic Q13 net gap without changing the raw-gap rule.

    The qualification dataset is an explicitly marked one-row synthetic fixture
    whose coverage is the exact subject set in the operator-pinned C2 manifest.
    Lines without an applicable qualification get no alternate credit.
    """
    if os.getenv(FLAG, "").strip() != "1":
        raise DeError("CAPABILITY_UNAVAILABLE", "合成净缺口规则未启用", stage="D2")
    order = inputs.get("order_id")
    target = inputs.get("target_quantity")
    raw_date = inputs.get("required_date")
    if not isinstance(order, str) or not re.fullmatch(ORDER_ID_PATTERN, order):
        raise DeError("INVALID_REQUEST", "订单号格式无效", stage="D2")
    if type(target) is not int or not 1 <= target <= 100_000:
        raise DeError("INVALID_REQUEST", "数量必须为1至100000的正整数", stage="D2")
    required = None
    if raw_date is not None:
        try:
            required = date.fromisoformat(raw_date) if isinstance(raw_date, str) else None
            if required is None or required.isoformat() != raw_date:
                raise ValueError
        except ValueError:
            raise DeError("INVALID_REQUEST", "required_date 必须是 YYYY-MM-DD 日期", stage="D2") from None
    manifest = _manifest()
    base_a4 = os.getenv("DE_A4_URL", "").strip()
    if not base_a4:
        raise DeError("CAPABILITY_UNAVAILABLE", "缺少受信查询地址", stage="D2")
    try:
        facts: dict = {}
        known_raw = run(order, target, ctx, governed_version=True, facts=facts)
        adapter = HttpC2Adapter(base_a4)
        qctx = dict(ctx)
        qctx["asset"] = {"config_ref": manifest["config"]}
        qctx["call_id"] = f"{ctx.get('call_id') or 'd2'}-netted-qualification"
        reader = ReplenishmentQueries(adapter, qctx, strict_receipts=True)
        qread = read_qualifications(reader, covered_subjects=frozenset(manifest["scope"]["subject_iris"]))
        if not qread.complete or not qread.receipt_refs:
            raise ValueError("qualification coverage is not complete")
        snapshot = facts["snapshot"]
        if not isinstance(snapshot, datetime) or snapshot.utcoffset() is None:
            raise ValueError("Missing unambiguous primary inventory snapshot")
        if required is None:
            required = snapshot.date()
        base_c2 = list(known_raw["detail"].get("c2_receipts") or [])
        qualification_rows = list(qread.rows)
        if not qualification_rows or any(row.get("source_ref") != MARKER + ":q13-alt-2026-04" for row in qualification_rows):
            raise ValueError("expected the reviewed marked synthetic qualification, not other facts")
        qual_by_line: dict[str, list[dict]] = {}
        for row in qualification_rows:
            qual_by_line.setdefault(row["bom_line_id"], []).append(row)
        shortages = []
        for gap in facts["gaps"]:
            path = gap["path"]
            line_id = path.rsplit("/", 1)[-1] if path.startswith("urn:abc-val:bom-line/") else path
            units = {row["primary_unit"] for row in qual_by_line.get(path, [])}
            if not units:
                units = {row["primary_unit"] for row in qual_by_line.get(line_id, [])}
            primary_uom = next(iter(units)) if len(units) == 1 else ("AMBIGUOUS_UNIT" if units else "UNSPECIFIED")
            line = BomLineScope(line_id, facts["bom_version"], facts["finished_item_id"],
                                facts["lines"][path]["primary_item_id"], primary_uom)
            shortages.append(RawShortage(line, gap["gap"]))
        alternate_units: dict[str, set[str]] = {}
        for row in qualification_rows:
            alternate_units.setdefault(row["alternate_item_id"], set()).add(row["alternate_unit"])
        stocks = []
        for item in facts["inventory"]:
            units = alternate_units.get(item["item_id"], set())
            if not units:
                continue
            uom = next(iter(units)) if len(units) == 1 else "AMBIGUOUS_UNIT"
            observed = datetime.fromisoformat(item["updated"])
            if observed.tzinfo is None:
                observed = observed.replace(tzinfo=timezone.utc)
            stocks.append(AlternateStock(item["stock_id"], item["item_id"], uom, item["plant_id"], observed, item["available"]))
        stock_receipts = tuple(receipt.get("call_id") for receipt in base_c2
                               if isinstance(receipt, dict) and isinstance(receipt.get("call_id"), str))
        projection = execute_substitution(
            tuple(shortages), qread, tuple(stocks), stock_receipt_refs=stock_receipts,
            plant_id=facts["plant_id"], required_date=required, snapshot=snapshot,
        )
    except DeError:
        raise
    except (ValueError, DecimalException, KeyError, TypeError, OSError):
        raise DeError("EXECUTION_ERROR", "净缺口事实缺失、不一致或无效", stage="D2") from None

    by_line = {row["bom_line_id"]: row for row in projection["rows"]}
    labels = {"COMP_CHIP_X1": "芯片", "COMP_BOARD_A": "电路板", "COMP_CASE_A": "外壳", "COMP_TESTKIT": "测试套件"}
    rows, outcomes = [], []
    with localcontext() as decimal_ctx:
        decimal_ctx.prec = 80
        for gap in facts["gaps"]:
            path = gap["path"]
            line_id = path.rsplit("/", 1)[-1] if path.startswith("urn:abc-val:bom-line/") else path
            line = facts["lines"][path]
            label = labels.get(line["primary_item_id"], line["primary_item_id"])
            result = by_line[line_id]
            net_text = _text(_fraction(result["net_shortage"])) or "未知"
            rows.append([label, _text(Fraction(gap["required"])), _text(Fraction(gap["available"])),
                         _text(Fraction(gap["gap"])), _text(_fraction(result["primary_covered"])) or "未知",
                         net_text])
            outcomes.append({"bom_line_id": line_id, "source_bom_path": path, "item_id": line["primary_item_id"], "label": label,
                             "primary_uom": result["primary_unit"], "reason": result["reason"],
                             "approval_id": result["approval_id"], "alternate_item_id": result["alternate_item_id"],
                             "alternate_used": _text(_fraction(result["alternate_used"])),
                             "primary_covered": _text(_fraction(result["primary_covered"])),
                             "net_shortage": _text(_fraction(result["net_shortage"])),
                             "source": result["qualification_source"]})
    status = "COMPLETE" if all(row["net_shortage"] is not None for row in projection["rows"]) else "INCOMPLETE"
    raw_detail = known_raw["detail"]
    net_summary = (f"{order}目标{target}，按{snapshot.date().isoformat()}快照与要求日期{required.isoformat()}计算；"
                   f"原始缺口与净缺口逐料列示。合成替代资格："
                   + "；".join(f"{o['label']}净缺口{o['net_shortage'] or '未知'}" for o in outcomes) + "。")
    detail = {
        # Keep the v1.2 raw-gap table in its original fields. New net facts are additive.
        "type": "TABLE", "status": status,
        "columns": raw_detail.get("columns"), "rows": raw_detail.get("rows"),
        "summary": raw_detail.get("summary", ""),
        "net_type": "TABLE", "net_status": status,
        "net_columns": [{"name": n, "data_type": "STRING" if n == "物料" else "DECIMAL"}
                        for n in ("物料", "需求量", "当前可用", "原始缺口", "替代抵扣", "净缺口")],
        "net_rows": rows, "net_summary": net_summary,
        "calculation_inputs": {**raw_detail.get("calculation_inputs", {}),
                               "required_date": required.isoformat(), "snapshot_date": snapshot.date().isoformat(),
                               "plant_id": facts["plant_id"]},
        "line_outcomes": outcomes,
        "provenance": MARKER, "source_refs": [MARKER + ":q13-alt-2026-04"],
        "required_date": required.isoformat(), "snapshot_date": snapshot.date().isoformat(),
        "snapshot_as_of": snapshot.isoformat(), "finished_item_id": facts["finished_item_id"],
        "qualification_receipts": list(qread.receipt_refs), "stock_receipts": list(stock_receipts),
        "c2_receipts": base_c2 + list(reader.receipts),
        "raw_rule_ref": "rule.fg.governed_replenishment", "rule_ref": NETTED_RULE_REF,
    }
    if inputs.get("include_work_center_load") is True:
        if os.getenv("DE_ENABLE_SYNTHETIC_WORKCENTER_LOAD", "").strip() != "1":
            raise DeError("CAPABILITY_UNAVAILABLE", "工作中心负荷验收未启用", stage="D2")
        try:
            from .work_center_acceptance_service import load_for_acceptance

            load = load_for_acceptance(ctx)
            receipts = load.pop("work_center_receipts")
            detail.update(load)
            detail["c2_receipts"] = list(detail["c2_receipts"]) + list(receipts)
        except DeError:
            raise
        except (KeyError, TypeError, ValueError, ArithmeticError):
            raise DeError("EXECUTION_ERROR", "工作中心日负荷事实缺失、不一致或无效", stage="D2") from None
    if inputs.get("include_atp_plans") is True:
        if os.getenv("DE_ENABLE_SYNTHETIC_ATP", "").strip() != "1":
            raise DeError("CAPABILITY_UNAVAILABLE", "ATP 方案验收未启用", stage="D2")
        try:
            from .atp_acceptance_service import load_atp_for_acceptance

            atp = load_atp_for_acceptance(ctx, order_id=order, quantity=target, requested_on=required)
            receipts = atp.pop("atp_receipts")
            detail.update(atp)
            detail["c2_receipts"] = list(detail["c2_receipts"]) + list(receipts)
        except DeError:
            raise
        except (KeyError, TypeError, ValueError, ArithmeticError):
            raise DeError("EXECUTION_ERROR", "ATP 方案事实缺失、不一致或无效", stage="D2") from None
    return {"value": True, "detail": detail}
