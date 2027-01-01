"""Independent offline SC-01 checks for package tests only."""

from decimal import Decimal
import json

from .checks import require
from .scenarios import delivered_otd


def verify_result(data, selection, result, rows, batch):
    expected = delivered_otd(data, selection)
    row, = rows["metric_results"]
    require((row["plant_id"], row["customer_grade"], row["period_start"][:10], row["observation_batch"])
            == (selection["plant"], selection["grade"], selection["start"], batch), "Wrong result slice")
    total = expected["denominator"]
    qualified = total - len(expected["late"])
    require(total > 0 and (Decimal(row["eligible_count"]), Decimal(row["qualified_count"])) == (total, qualified),
            "Wrong contribution counts")
    require(row["unit"] == "PERCENT" and result["unit"] == "%"
            and result["value"] == expected["value"] and Decimal(row["value"]) == Decimal(expected["value"]),
            "SC-01 reconciliation failed")
    return qualified, total


def check_sc01_scope(task):
    """Only the verified ABC task can pin a plant. Caller filters are never evidence."""
    source = json.loads(task["program"]["source_json"])
    requested = task["requested"]
    require(task["mode"] == source["mode"] == "RESULT" and task["batch"] == source["batch"] == "t04-otd-20260702-v1"
            and source["dimensions"] == ["plant_id", "customer_grade"], "Wrong SC-01 source")
    require((requested["date_role"], requested["start"], requested["end"], requested["unit"], task["scale"])
            == ("COMMITTED_DATE", "2026-06-01", "2026-07-01", "%", 2), "Wrong SC-01 period or precision")
    return task["window"].get("fixed_dimensions", {}).get("d0") == "P-N"
