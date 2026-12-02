"""Issue #239: the checked-in A/B/C seed is directly importable."""
from __future__ import annotations

import importlib.util
from pathlib import Path


ROOT = Path(__file__).resolve().parents[5]
SCRIPT = ROOT / "scripts/validate-abc-seed-sql.py"
SPEC = importlib.util.spec_from_file_location("abc_seed_validator", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
validator = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(validator)


def test_checked_in_seed_has_no_sed_only_workarounds():
    sql = validator.SEED.read_text(encoding="utf-8")
    assert validator.validate(sql) == []


def test_malformed_comment_and_marker_are_rejected():
    sql = "CREATE TABLE customers(id INT);\ncol INT,--bad\n/NO INSERT/\n"
    errors = validator.validate(sql)
    assert any("malformed MySQL comment" in error for error in errors)


def test_string_values_do_not_trigger_comment_false_positive():
    sql = "SELECT '--not-a-comment';\n-- valid comment\n"
    assert validator.malformed_comment_lines(sql) == []
