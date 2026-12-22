"""Produce a local-only source profile for governed A5/C2 publication review.

This does not publish a mapping, modify data, or grant MCP access. Queries are
fixed and return aggregate coverage, never actual identifiers or business rows.
"""

import json
import re
import subprocess


PROFILES = {
    "inbound": ("inventory_inbound", "inbound_id", ("item_id", "source_type", "source_id",
                                                  "expected_arrival_date", "quantity", "status")),
    "purchase_orders": ("purchase_orders", "po_id", ("supplier_id", "item_id", "ordered_quantity",
                                                    "expected_arrival_date", "status")),
    "supplier_performance": ("suppliers", "supplier_id", ("on_time_rate",)),
    "work_center_calendar": ("work_center_calendar", "calendar_id", ("wc_id", "work_date", "available_hours",
                                                                     "maintenance_hours", "overtime_hours")),
    "recorded_atp_commitments": ("atp_commitments", "commitment_id", ("order_id", "commitment_version",
                                                                     "committed_date", "confidence_score")),
    "bom_substitution": ("bom_alternatives", "alt_id", ("bom_item_id", "alt_item_id", "substitution_ratio",
                                                       "approval_status")),
}


def profile(run):
    out = {}
    for name, (table, key, fields) in PROFILES.items():
        if not all(re.fullmatch(r"[a-z][a-z0-9_]*", part) for part in (table, key, *fields)):
            raise ValueError("Unexpected source identifier")
        columns = [f"COUNT(DISTINCT BINARY `{key}`)", *(f"COUNT(`{field}`)" for field in fields)]
        raw = run(f"SELECT COUNT(*), {', '.join(columns)} FROM `{table}`")
        if not re.fullmatch(r"\d+(?:\t\d+)+\s*", raw):
            raise ValueError(f"Unexpected aggregate response for {name}")
        rows, keys, *present = map(int, raw.split())
        if len(present) != len(fields) or keys != rows or any(n > rows for n in present):
            raise ValueError(f"Missing or duplicate source keys, or invalid counts: {name}")
        out[name] = {"table": table, "key": key, "rows": rows,
                     "present_by_field": dict(zip(fields, present, strict=True))}
    return out


def main():
    def run(sql):
        return subprocess.check_output(["mysql", "--protocol=socket", "-NB", "-D", "Ontology_Demo_Database",
                                        "-e", sql], text=True)

    print(json.dumps(profile(run), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
