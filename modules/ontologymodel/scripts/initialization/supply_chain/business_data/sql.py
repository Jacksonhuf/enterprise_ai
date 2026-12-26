"""Offline MySQL artifacts. No connection factory or SQL client is used."""

import json
from decimal import Decimal

from .schema import TABLES


def identifier(name):
    if not name or not name.isascii() or not name.replace("_", "a").isalnum() or name[0].isdigit():
        raise ValueError(f"Invalid SQL identifier: {name}")
    return chr(96) + name + chr(96)


def literal(value):
    if value is None:
        return "NULL"
    if isinstance(value, (int, Decimal)):
        return str(value)
    if any(char in value for char in ("\\", "\x00", "\n", "\r")):
        raise ValueError("Fixture text contains SQL-mode-dependent characters")
    return "'" + value.replace("'", "''") + "'"


def constraints(table, selected, facts, *, tables=TABLES):
    # Two role tables gained facts projections in v2. Retain their original ERP item constraints.
    candidates = facts if table in facts and table not in ("finished_items", "component_items") else selected
    return tuple(key for key in tables[table].foreign_keys if key[1] in candidates)


def ddl(schema, selected, facts, *, tables=TABLES):
    lines = ["-- Candidate for a separately approved, empty target. Stop on any error.",
             "SET NAMES utf8mb4;", f"USE {identifier(schema)};", ""]
    for name in selected:
        table = tables[name]
        fields = []
        for column in table.columns:
            null = "NULL" if column.nullable else "NOT NULL"
            fields.append(f"{identifier(column.name)} {column.sql_type} {null} COMMENT {literal(column.comment)}")
        fields.append(f"PRIMARY KEY ({identifier(table.key)})")
        fields.extend(f"UNIQUE ({', '.join(map(identifier, key))})" for key in table.unique)
        fields.extend(f"FOREIGN KEY ({identifier(column)}) REFERENCES {identifier(parent)} ({identifier(key)})"
                      for column, parent, key in constraints(name, selected, facts, tables=tables))
        lines.append(f"CREATE TABLE {identifier(name)} (")
        lines.append(",\n".join("    " + field for field in fields))
        lines.append(f") ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_bin "
                     f"COMMENT={literal(table.comment)};\n")
    return "\n".join(lines) + "\n"


def seed_sql(schema, selected, rows, *, tables=TABLES):
    lines = ["-- Candidate for a separately approved, empty table set. Stop on any error.",
             "SET NAMES utf8mb4;", f"USE {identifier(schema)};", "START TRANSACTION;", ""]
    for name in selected:
        table = tables[name]
        columns = ", ".join(identifier(column.name) for column in table.columns)
        values = []
        for row in rows[name]:
            items = []
            for column in table.columns:
                value = row[column.name]
                if value is not None:
                    if column.sql_type.startswith("DECIMAL"):
                        value = Decimal(str(value))
                    elif column.sql_type == "JSON":
                        value = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
                items.append(literal(value))
            values.append("    (" + ", ".join(items) + ")")
        if values:
            lines.extend((f"INSERT INTO {identifier(name)} ({columns}) VALUES",
                          ",\n".join(values) + ";", ""))
    return "\n".join((*lines, "COMMIT;", ""))
