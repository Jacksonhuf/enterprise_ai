"""Read clearly marked synthetic ATP alternatives and rank comparable plans."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
import os
from pathlib import Path

from .adapters_http import HttpC2Adapter
from .errors import DeError
from .fg_json_store import loads_json
from .governed_atp import Plan, Supply, evaluate_plans
from .replenishment_queries import ReplenishmentQueries


OBJECT = "atp-plan"
MARKER = "SYNTHETIC_LOCAL_TEST_ONLY:atp-plan-2026-04"
FIELDS = ("plan_id", "receipt_id", "order_id", "available_on", "quantity", "incremental_cost",
          "currency", "evidence_ref", "source_ref", "source_revision")


def _fmt(value):
    return format(value, "f") if isinstance(value, Decimal) else str(value)


def load_atp_for_acceptance(ctx, *, order_id, quantity, requested_on, env_name="DE_SYNTHETIC_ATP_MANIFEST"):
    raw = os.getenv(env_name, "").strip()
    if not raw:
        raise DeError("CAPABILITY_UNAVAILABLE", "ATP 验收清单未配置", stage="D2")
    base = os.getenv("DE_A4_URL", "").strip()
    if not base:
        raise DeError("CAPABILITY_UNAVAILABLE", "缺少受信查询地址", stage="D2")
    try:
        manifest = loads_json(Path(raw).read_bytes())
        config = manifest["config"]
        subjects = frozenset(manifest["scope"]["subject_iris"])
        if (manifest.get("mapping_id") != "abc-val-atp-plan-acceptance"
                or config.get("key", {}).get("mapping_id") != "abc-val-atp-plan-acceptance" or len(subjects) != 4):
            raise ValueError("unexpected ATP manifest")
        qctx = dict(ctx)
        qctx["asset"] = {"config_ref": config}
        qctx["call_id"] = f"{ctx.get('call_id') or 'd2'}-atp"
        reader = ReplenishmentQueries(HttpC2Adapter(base), qctx, strict_receipts=True)
        columns = {}
        for field in FIELDS:
            values = reader.read(OBJECT, f"{OBJECT}.{field}")
            if set(values) != subjects:
                raise ValueError("ATP field coverage differs from the manifest")
            columns[field] = values
        plans = []
        for subject in sorted(subjects):
            def get(field):
                return columns[field][subject]
            if (not get("source_ref").startswith(MARKER) or not get("evidence_ref").startswith("synthetic://atp/")
                    or get("order_id") != order_id):
                continue
            available = date.fromisoformat(get("available_on")[:10])
            amount = Decimal(get("quantity"))
            cost = Decimal(get("incremental_cost"))
            currency = get("currency")
            if not get("plan_id") or not get("receipt_id") or not (get("plan_id") == subject.rsplit("/", 1)[-1]):
                raise ValueError("ATP identity is invalid")
            evidence_ref = get("evidence_ref")
            plans.append((Plan(get("plan_id"), (Supply(get("receipt_id"), available, amount),), cost, currency,
                               (evidence_ref,)), evidence_ref))
        receipts = list(reader.receipts)
        if not plans:
            return {
                "atp_status": "NOT_APPLICABLE", "atp_columns": [], "atp_rows": [],
                "atp_summary": f"合成验收库没有 {order_id} 的 ATP 方案；不对该订单作方案排序。",
                "atp_plan_ids": [], "atp_ranked_plan_ids": [], "atp_confidence_score": None,
                "atp_currency": None, "atp_as_of": None, "atp_requested_on": requested_on.isoformat(),
                "atp_quantity": _fmt(Decimal(quantity)), "atp_provenance": MARKER,
                "atp_receipts": receipts,
            }
        currencies = {plan.currency for plan, _ in plans}
        if len(currencies) != 1:
            raise ValueError("ATP plans do not share one currency")
        currency = next(iter(currencies))
        as_of = min(plan.receipts[0].available_on for plan, _ in plans)
        if requested_on < as_of:
            raise ValueError("requested date precedes ATP as-of date")
        evaluation = evaluate_plans(Decimal(quantity), requested_on, as_of, currency,
                                    tuple(plan for plan, _ in plans))
        rank = {plan_id: index for index, plan_id in enumerate(evaluation["ranked_on_time_plan_ids"], 1)}
        rows = []
        by_plan = {plan.plan_id: evidence_ref for plan, evidence_ref in plans}
        for row in evaluation["plans"]:
            evidence_ref = by_plan[row["plan_id"]]
            rows.append([
                row["plan_id"], str(rank.get(row["plan_id"], "未入选")),
                row["full_quantity_available_on"].isoformat() if row["full_quantity_available_on"] else "不适用",
                "是" if row["meets_requested_date"] else "否",
                format(row["incremental_cost"], "f"), row["currency"], evidence_ref,
            ])
        ranked = evaluation["ranked_on_time_plan_ids"]
        summary = (f"合成 ATP：{order_id} / 数量{_fmt(Decimal(quantity))}，要求日 {requested_on.isoformat()}，"
                   f"自 {as_of.isoformat()} 比较；仅对全量且按期方案按同币种增量成本排序（"
                   + ("、".join(ranked) if ranked else "无") + "）；迟到或数量不足的方案不入选；不生成置信度。")
        return {
            "atp_status": "EVALUATED", "atp_columns": [{"name": name, "data_type": "STRING"} for name in
                ("方案", "排名", "全量可用日", "满足要求日", "增量成本", "币种", "证据引用")],
            "atp_rows": rows, "atp_summary": summary, "atp_plan_ids": [plan.plan_id for plan, _ in plans],
            "atp_ranked_plan_ids": ranked, "atp_confidence_score": evaluation["confidence_score"],
            "atp_currency": currency, "atp_as_of": as_of.isoformat(),
            "atp_requested_on": requested_on.isoformat(), "atp_quantity": _fmt(Decimal(quantity)),
            "atp_provenance": MARKER, "atp_receipts": receipts,
        }
    except DeError:
        raise
    except (OSError, ValueError, KeyError, TypeError, ArithmeticError):
        raise DeError("EXECUTION_ERROR", "ATP 方案事实缺失、不一致或无效", stage="D2") from None
