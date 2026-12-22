import pytest

from check_qualified_planning_sources import EXPECTED, profile


@pytest.mark.parametrize("count,status", [(0, "EMPTY"), (2, "SOURCE_ROWS_UNVERIFIED")])
def test_row_count_does_not_turn_into_readiness(count, status):
    def run(sql):
        if "information_schema" in sql:
            name = sql.rsplit("'", 2)[1]
            return sorted(EXPECTED[name])
        return [str(count)]

    assert all(row == {"status": status, "rows": count} for row in profile(run).values())


def test_missing_table_or_column_never_executes_count():
    def run(sql):
        assert "information_schema" in sql
        return ["allocation_id"] if "operation_day_allocation" in sql else []

    result = profile(run)
    assert result["mcp_substitution_qualification"] == {"status": "NOT_INSTALLED"}
    assert result["mcp_operation_day_allocation"]["status"] == "SCHEMA_MISMATCH"
    assert "resource_hours" in result["mcp_operation_day_allocation"]["missing_columns"]
