"""Build a reviewed migration package without executing its SQL."""

import re
from hashlib import sha256

TARGET = "cognitive_platform_metadata"

# Compatibility tables are empty on first installation. copy_b32.py has no role here.
ORDER = (
    "a1_a2_a3/001_create_a123_assets.sql",
    "a1_a2_a3/002_allow_b2_binding.sql",
    "a1_a2_a3/003_allow_b32_binding.sql",
    "a1_a2_a3/004_allow_b3_bindings.sql",
    "a6/001_create_a6_lifecycle.sql",
    "b1/001_create_b1_semantic_assets.sql",
    "b2/001_create_b2_definitions.sql",
    "b32/001_create_b32_versions.sql",
    "b3/001_create_b3_versions.sql",
    "c1/001_create_c1_metadata.sql",
    "a5/001_create_a5_mapping.sql",
    "a5/002_add_a5_release.sql",
    "a5/003_add_a5_publish_operation.sql",
    "a5/004_create_a5_ordinary_association.sql",
    "a4/001_create_a4_search_projection.sql",
    "c2/001_create_c2_runtime.sql",
    "be08/001_create_be08_runtime_evidence.sql",
)


WORKBENCH = (
    "b_workbench/001_create_drafts.sql", "b2/002_create_term_review_event.sql",
    "c1/002_source_enabled.sql", "b2/003_create_metric_review_event.sql",
    "b2/004_metric_fact_review.sql", "b2/005_rule_review_event.sql",
    "b3/001_knowledge_review_event.sql", "b3/002_method_review_kind.sql",
)


def migration_plan(migrations, *, workbench=False):
    changes, seen = [], set()
    header = f"-- Apply only to the approved new, empty schema.\nUSE {TARGET};\n"
    sql = [header]
    table_rx = re.compile(r"(?im)^CREATE TABLE (?:IF NOT EXISTS )?(\w+)")
    depends_rx = re.compile(r"\b(?:REFERENCES|ALTER TABLE)\s+(\w+)", re.IGNORECASE)
    for relative in ORDER + (WORKBENCH if workbench else ()):
        raw = (migrations / relative).read_bytes()
        content = raw.decode("utf-8-sig").replace("\r\n", "\n")
        statements = re.sub(r"(?m)^[ \t]*--[^\n]*$", "", content)
        for statement in statements.split(";"):
            command = statement.strip()
            if relative == WORKBENCH[0] and command == f"USE {TARGET}":
                continue
            if not command or re.match(r"(?:CREATE|ALTER) TABLE\b", command, re.IGNORECASE):
                continue
            if relative == "b2/001_create_b2_definitions.sql" and command == (
                "INSERT INTO b2_term_guard (guard_id) VALUES (1)"
            ):
                continue  # existing B2 infrastructure singleton, no business records
            raise ValueError(f"Unexpected statement in reused migration {relative}")
        # Self/group references are created in the same existing migration. The fixed
        # order within the file is owned by the corresponding domain.
        tables = table_rx.findall(statements)
        dependencies = set(depends_rx.findall(statements)) - set(tables)
        if dependencies - seen or seen.intersection(tables):
            raise ValueError(f"Out-of-order or duplicate migration: {relative}")
        seen.update(tables)
        changes.append({"file": "scripts/migrations/" + relative, "sha256": sha256(content.encode()).hexdigest(),
                        "creates": tables, "requires": sorted(dependencies)})
        sql += ["-- " + relative, content.rstrip(), ""]
    return {"target": TARGET, "state": "NOT_RUN", "changes": changes, "table_count": len(seen)}, "\n".join(sql)


def create_schema_sql():
    # Without IF NOT EXISTS, reusing/owning a same-name schema needs explicit review.
    return (f"-- Review authenticated instance and ownership before use. Stop if this schema exists.\n"
            f"CREATE DATABASE {TARGET} CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin;\n")
