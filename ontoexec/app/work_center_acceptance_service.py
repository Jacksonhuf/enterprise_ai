"""Read synthetic governed work-center day facts and calculate dated load."""

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import os
from pathlib import Path

from .adapters_http import HttpC2Adapter
from .errors import DeError
from .fg_json_store import loads_json
from .planning_source_validation import Allocation
from .replenishment_queries import ReplenishmentQueries
from .work_center_load import CalendarDay, summarize_allocations


OBJECT = "work-center-day-load"
MARKER = "SYNTHETIC_LOCAL_TEST_ONLY:work-center-2026-04"
FIELDS = ("allocation_id", "operation_id", "work_center_id", "plant_id", "business_date",
          "business_timezone", "observed_at_utc", "allocation_kind", "resource_hours",
          "capacity_available_hours", "capacity_maintenance_hours", "capacity_overtime_hours",
          "source_ref", "source_revision")


def _dt(value):
    text = str(value).replace("Z", "+00:00")
    parsed = datetime.fromisoformat(text)
    return parsed.replace(tzinfo=timezone.utc) if parsed.tzinfo is None else parsed.astimezone(timezone.utc)


def _fmt(value):
    if value is None:
        return "未知"
    return format(value, "f")


def load_for_acceptance(ctx, env_name="DE_SYNTHETIC_WORKCENTER_MANIFEST"):
    raw = os.getenv(env_name, "").strip()
    if not raw:
        raise DeError("CAPABILITY_UNAVAILABLE", "工作中心验收清单未配置", stage="D2")
    base = os.getenv("DE_A4_URL", "").strip()
    if not base:
        raise DeError("CAPABILITY_UNAVAILABLE", "缺少受信查询地址", stage="D2")
    try:
        manifest = loads_json(Path(raw).read_bytes())
        config = manifest["config"]
        subjects = frozenset(manifest["scope"]["subject_iris"])
        if (manifest.get("mapping_id") != "abc-val-work-center-acceptance"
                or config.get("key", {}).get("mapping_id") != "abc-val-work-center-acceptance"
                or len(subjects) != 4):
            raise ValueError("unexpected work-center manifest")
        qctx = dict(ctx)
        qctx["asset"] = {"config_ref": config}
        qctx["call_id"] = f"{ctx.get('call_id') or 'd2'}-workcenter"
        reader = ReplenishmentQueries(HttpC2Adapter(base), qctx, strict_receipts=True)
        columns = {}
        for field in FIELDS:
            values = reader.read(OBJECT, f"{OBJECT}.{field}")
            if set(values) != subjects:
                raise ValueError("work-center field coverage differs from the manifest")
            columns[field] = values
        rows = []
        for subject in sorted(subjects):
            def get(field):
                return columns[field][subject]
            if not get("source_ref").startswith(MARKER) or not get("work_center_id") or not get("plant_id"):
                raise ValueError("unexpected work-center provenance or center")
            snapshot = _dt(get("observed_at_utc"))
            allocations = Allocation(
                allocation_id=get("allocation_id"), operation_id=get("operation_id"),
                work_center_id=get("work_center_id"), plant_id=get("plant_id"),
                business_date=date.fromisoformat(get("business_date")[:10]), business_timezone=get("business_timezone"),
                observed_at_utc=snapshot, kind=get("allocation_kind"),
                resource_hours=Decimal(get("resource_hours")), source_ref=get("source_ref"),
                source_revision=get("source_revision"))
            rows.append((allocations, subject))
        first = rows[0][0]
        if any(row.plant_id != first.plant_id or row.work_center_id != first.work_center_id
               or row.business_timezone != first.business_timezone or row.observed_at_utc != first.observed_at_utc
               or row.plant_id != "PLANT1" or row.work_center_id != "WC_SMT_01" or row.business_timezone != "Asia/Shanghai"
               for row, _ in rows):
            raise ValueError("work-center scope or snapshot is inconsistent")
        start = min(row.business_date for row, _ in rows)
        end = max(row.business_date for row, _ in rows) + timedelta(days=1)
        by_day = {}
        for row, subject in rows:
            capacity = (Decimal(columns["capacity_available_hours"][subject]),
                        Decimal(columns["capacity_maintenance_hours"][subject]),
                        Decimal(columns["capacity_overtime_hours"][subject]))
            if row.business_date in by_day and by_day[row.business_date] != capacity:
                raise ValueError("inconsistent calendar capacity for one day")
            by_day[row.business_date] = capacity
        calendar = tuple(CalendarDay(day, *values) for day, values in sorted(by_day.items()))
        complete_days = frozenset((row.business_date, row.kind) for row, _ in rows)
        result = summarize_allocations(
            tuple(row for row, _ in rows), plant=first.plant_id, work_center=first.work_center_id,
            snapshot=first.observed_at_utc, timezone_name=first.business_timezone,
            start=start, end=end, calendar=calendar, complete_days=complete_days,
            include_approved_overtime=False)
        load_rows = [[item["day"].isoformat(), _fmt(item["available_hours"]), _fmt(item["planned_hours"]),
                      _fmt(item["actual_hours"]), _fmt(item["planned_load_ratio"]), _fmt(item["actual_load_ratio"])]
                     for item in result]
        return {
            "load_columns": [{"name": n, "data_type": "STRING" if n == "日期" else "DECIMAL"}
                             for n in ("日期", "可用工时", "计划工时", "实际工时", "计划负荷比", "实际负荷比")],
            "load_rows": load_rows, "load_status": "COMPLETE",
            "load_summary": ("合成验收：WC_SMT_01 在 2026-04-03 与 2026-04-04 的日计划/实绩工时与可用工时逐日对比；"
                             "不把日历容量当负荷，未批准加班不计入可用工时。"),
            "work_center_id": first.work_center_id, "load_plant_id": first.plant_id,
            "load_timezone": first.business_timezone, "load_start_date": start.isoformat(),
            "load_end_date": end.isoformat(), "load_snapshot_utc": first.observed_at_utc.isoformat(),
            "load_policy": "include_approved_overtime=false", "work_center_provenance": MARKER,
            "work_center_receipts": list(reader.receipts),
        }
    except DeError:
        raise
    except (OSError, ValueError, KeyError, TypeError, ArithmeticError):
        raise DeError("EXECUTION_ERROR", "工作中心日负荷事实缺失、不一致或无效", stage="D2") from None
