"""Derive two independent Ontop bundles from authorized A5 revisions."""

from dataclasses import dataclass, field
from hashlib import sha256
import json

from cognitive_platform.domains.a_assets.a5_model import ClassItem, DataItem, identifier


GROUPS = {
    "A": ("ontology_demo_database", frozenset(("customer_orders", "production_orders", "operations",
                                                "operation_dependencies"))),
    "B": ("cognitive_platform_data", frozenset(("inventory", "atp_commitments", "inventory_inbound",
                                                "purchase_orders", "work_center_calendar", "work_center_shifts",
                                                "work_center_maintenance_schedule"))),
}
TTL_HASH = "e30820ae5e85dcee6ad8dde04e4fc955635ca27badd8612b1a1653af74c33cb3"


class PocError(Exception):
    pass


@dataclass(frozen=True)
class Bundle:
    group: str
    obda: str = field(repr=False)
    ontology: bytes = field(repr=False)
    evidence: dict
    checks: tuple[tuple[str, str, int], ...] = field(repr=False)


def quoted(name):
    if not identifier(name):
        raise PocError("UNSAFE_IDENTIFIER")
    return f"`{name}`"


def select_source(database, table, alias):
    return f"{quoted(database)}.{quoted(table)} {alias}"


def attributes(alias, names):
    return tuple(f"{alias}.{quoted(name)}" for name in names)


def invalid_key(attribute, datatype):
    if datatype == "string":
        return f"{attribute} IS NULL OR {attribute} = '' OR {attribute} REGEXP '^[[:space:]]|[[:space:]]$'"
    return f"{attribute} IS NULL"


def templates(item, alias, prefix):
    keys = attributes(alias, item.keys)
    aliases = [f"{prefix}{index}" for index in range(len(keys))]
    stem = item.template.partition("{")[0]
    iri = "<" + stem + "/".join(f"{{{name}}}" for name in aliases) + ">"
    return iri, [f"{key} AS {name}" for key, name in zip(keys, aliases, strict=True)]


def derive(service, evidence, mapping_id, revision, group):
    data = service.derivation_input(evidence, mapping_id, revision=revision)
    database, tables = GROUPS[group]
    relations = {row.resource_id: row for row in data.relations}
    if (len(data.relations) != len(tables) or {row.table for row in relations.values()} != tables
            or {row.database for row in relations.values()} != {database}
            or len({row.source_id for row in relations.values()}) != 1):
        raise PocError("POC_SOURCE_MISMATCH")
    if (data.snapshot.candidate.b1.version != "1.1.0" or len(data.members) != 1
            or sha256(data.members[0][1]).hexdigest() != TTL_HASH):
        raise PocError("POC_ONTOLOGY_MISMATCH")
    items = data.snapshot.candidate.items
    classes = {item.item_id: item for item in items if isinstance(item, ClassItem)}
    assertions, checks = [], []

    def source(resource_id, alias):
        return select_source(database, relations[resource_id].table, alias)

    def check(name, clauses, expected=0):
        checks.append((name, f"SELECT COUNT(*) FROM {clauses}", expected))

    for item in items:
        subject = item if isinstance(item, ClassItem) else classes[item.subject]
        via = item.via if item.kind == "OBJECT_PROPERTY" else subject.resource_id
        root = source(via, "src")
        from_sql, tests = root, []
        subject_alias, target_alias = "src", "src"
        if item.kind == "OBJECT_PROPERTY":
            target = classes[item.object]
            aliases = []
            for side, endpoint, columns, alias in (
                    ("subject", subject, item.subject_columns, "lhs"),
                    ("object", target, item.object_columns, "rhs")):
                if via == endpoint.resource_id and columns == endpoint.keys:
                    aliases.append("src")
                    continue
                lookup = source(endpoint.resource_id, alias)
                left = attributes("src", columns)
                right = attributes(alias, endpoint.keys)
                pairs = tuple(zip(left, right, strict=True))
                equal = " AND ".join(f"{origin} = {key}" for origin, key in pairs)
                exact = " AND ".join(f"CAST({origin} AS BINARY) = CAST({key} AS BINARY)" for origin, key in pairs)
                check(f"{item.item_id}:{side}:orphan_or_nonexact",
                      f"{root} WHERE NOT EXISTS (SELECT 1 FROM {lookup} WHERE {equal} AND {exact})")
                from_sql += f" JOIN {lookup} ON {equal}"
                aliases.append(alias)
            subject_alias, target_alias = aliases
        subject_iri, projections = templates(subject, subject_alias, "skey")
        tests.extend(f"{key} IS NOT NULL" for key in attributes(subject_alias, subject.keys))
        if isinstance(item, ClassItem):
            key_fields = attributes("src", item.keys)
            keys = ", ".join(key_fields)
            datatypes = dict(relations[via].columns)
            invalid = (invalid_key(attribute, datatypes[name]) for attribute, name in zip(key_fields, item.keys, strict=True))
            check(f"{item.item_id}:blank_key", f"{root} WHERE " + " OR ".join(invalid))
            check(f"{item.item_id}:duplicate_key",
                  f"(SELECT {keys} FROM {root} GROUP BY {keys} HAVING COUNT(*) > 1) duplicates")
            triple = f"{subject_iri} a <{item.iri}>"
        elif isinstance(item, DataItem):
            value = attributes("src", (item.column,))[0]
            tests.append(f"{value} IS NOT NULL")
            if item.equals:
                column, literal = item.equals
                tests.append(f"{attributes('src', (column,))[0]} = '{literal}'")
            if item.conversion == "INT01_BOOLEAN":
                where = " AND ".join((*tests, f"{value} NOT IN (0, 1)"))
                check(f"{item.item_id}:invalid_boolean", f"{root} WHERE {where}")
                tests.append(f"{value} IN (0, 1)")
                value = f"CASE WHEN {value} = 1 THEN 'true' ELSE 'false' END"
            projections.append(f"{value} AS scalar_value")
            triple = f"{subject_iri} <{item.iri}> {{scalar_value}}^^xsd:{item.datatype}"
        else:
            object_iri, object_keys = templates(target, target_alias, "okey")
            projections.extend(object_keys)
            tests.extend(f"{key} IS NOT NULL" for key in attributes(target_alias, target.keys))
            triple = f"{subject_iri} <{item.iri}> {object_iri}"
        sql = f"SELECT {', '.join(projections)} FROM {from_sql} WHERE {' AND '.join(tests)}"
        check(f"{item.item_id}:projection", f"({sql} LIMIT 0) projection")
        assertions.append(f"mappingId\t{item.item_id}\ntarget\t\t{triple} .\nsource\t\t{sql}")

    if group == "B":
        check("B:purchase_source", f"{select_source(database, 'inventory_inbound', 'src')} WHERE src.source_type = 'PO' "
              f"AND EXISTS (SELECT 1 FROM {select_source(database, 'purchase_orders', 'purchase')} "
              "WHERE CAST(src.source_id AS BINARY) = CAST(purchase.po_id AS BINARY))", 2)
    obda = ("[PrefixDeclaration]\nxsd:\thttp://www.w3.org/2001/XMLSchema#\n\n"
            "[MappingDeclaration] @collection [[\n" + "\n\n".join(assertions) + "\n]]\n")
    receipt = {
        "group": group, "mapping_id": data.snapshot.mapping_id, "revision": data.snapshot.revision,
        "b1": data.snapshot.candidate.b1.model_dump(), "ontology_sha256": TTL_HASH,
        "resources": [ref.model_dump() for ref in data.snapshot.candidate.resources],
        "structure_sha256": data.snapshot.structure_digest,
        "obda_sha256": sha256(obda.encode()).hexdigest(),
    }
    return Bundle(group, obda, data.members[0][1], receipt, tuple(checks))


def write_bundle(bundle, directory):
    directory.mkdir()
    (directory / "mapping.obda").write_bytes(bundle.obda.encode())
    (directory / "ontology.ttl").write_bytes(bundle.ontology)
    (directory / "mapping.json").write_text(json.dumps(bundle.evidence, indent=2), encoding="utf-8")
