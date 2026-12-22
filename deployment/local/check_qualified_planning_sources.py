"""Read-only gate: distinguish prepared tables from usable upstream source rows."""

import json
import subprocess


EXPECTED = {
    "mcp_substitution_qualification": {"qualification_id", "bom_line_id", "bom_version", "primary_item_id",
        "alternate_item_id", "plant_id", "effective_from", "effective_to", "primary_unit", "alternate_unit",
        "primary_units_per_alternate_unit", "decision", "source_ref", "source_revision"},
    "mcp_operation_day_allocation": {"allocation_id", "operation_id", "work_center_id", "plant_id",
        "business_date", "business_timezone", "observed_at_utc", "allocation_kind", "resource_hours",
        "source_ref", "source_revision"},
}


def profile(run):
    result = {}
    for table, required in EXPECTED.items():
        found = set(run("SELECT COLUMN_NAME FROM information_schema.COLUMNS "
                        f"WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='{table}'"))
        if not found:
            result[table] = {"status": "NOT_INSTALLED"}
        elif not required <= found:
            result[table] = {"status": "SCHEMA_MISMATCH", "missing_columns": sorted(required - found)}
        else:
            rows = int(run(f"SELECT COUNT(*) FROM `{table}`")[0])
            result[table] = {"status": "SOURCE_ROWS_UNVERIFIED" if rows else "EMPTY", "rows": rows}
    return result


def main():
    def run(sql):
        return subprocess.check_output(["mysql", "--protocol=socket", "-NB", "-D", "Ontology_Demo_Database",
                                        "-e", sql], text=True).splitlines()

    print(json.dumps(profile(run), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
