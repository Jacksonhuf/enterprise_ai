#!/usr/bin/env python3
"""Validate R21 alerting dry-run rules JSON (v1.07); not deployed to production."""
import json
import math
import re
import sys
from pathlib import Path

REQUIRED = frozenset({"name", "metric", "threshold_seconds", "pilot_observed_seconds", "source_test"})
ALERT_NAME = re.compile(r"^[A-Za-z_:][A-Za-z0-9_:]*$")
METRIC_NAME = re.compile(r"^[A-Za-z_:][A-Za-z0-9_.:]*$")
SOURCE_TEST = re.compile(r"^[A-Za-z0-9_.-]+$")


def positive_finite_number(value) -> bool:
    return (
        type(value) in (int, float)
        and math.isfinite(value)
        and value > 0
    )


def main() -> None:
    path = Path(sys.argv[1])
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("disclaimer") != "ALERTING_DRY_RUN_ONLY":
        raise SystemExit("disclaimer must be ALERTING_DRY_RUN_ONLY")
    rules = data.get("rules")
    if not isinstance(rules, list) or not rules or len(rules) > 100:
        raise SystemExit("rules must be a non-empty list with at most 100 items")
    names = set()
    for rule in rules:
        if not isinstance(rule, dict):
            raise SystemExit("each rule must be an object")
        if set(rule.keys()) != REQUIRED:
            raise SystemExit(f"rule keys must be {sorted(REQUIRED)}: {rule.get('name')}")
        name = rule["name"]
        if (
            not isinstance(name, str)
            or len(name) > 128
            or not ALERT_NAME.fullmatch(name)
        ):
            raise SystemExit("rule name must be a single-line Prometheus identifier")
        if name in names:
            raise SystemExit(f"duplicate alert name: {name}")
        names.add(name)
        if (
            not isinstance(rule["metric"], str)
            or len(rule["metric"]) > 256
            or not METRIC_NAME.fullmatch(rule["metric"])
        ):
            raise SystemExit(f"invalid metric name for {name}")
        if (
            not isinstance(rule["source_test"], str)
            or len(rule["source_test"]) > 256
            or not SOURCE_TEST.fullmatch(rule["source_test"])
        ):
            raise SystemExit(f"invalid source_test for {name}")
        if not positive_finite_number(rule["pilot_observed_seconds"]):
            raise SystemExit(f"pilot_observed_seconds must be positive and finite for {name}")
        if not positive_finite_number(rule["threshold_seconds"]):
            raise SystemExit(f"threshold_seconds must be positive and finite for {name}")
        if rule["threshold_seconds"] < rule["pilot_observed_seconds"]:
            raise SystemExit(f"threshold below pilot for {name}")
        if rule["threshold_seconds"] > rule["pilot_observed_seconds"] * 4:
            raise SystemExit(f"threshold unreasonably high for {name}")
    print(f"OK: {len(rules)} dry-run alerting rules validated")
    print(f"Validated {path}")


if __name__ == "__main__":
    main()
