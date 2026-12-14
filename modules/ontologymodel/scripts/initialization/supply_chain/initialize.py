"""The supply-chain package entry point. All commands are offline."""

import argparse
import json
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from cognitive_platform.domains.b_cognition.b1_model import Limits, Member, Model, Version, package
from cognitive_platform.domains.b_cognition.b1_rdf import inspect_version
from rdflib import OWL, RDF

from .business_data.schema import TABLES
from .business_data.seed import build_rows
from .business_data.sql import ddl, identifier, seed_sql
from .graph_data.projection import project, statements
from .mappings.catalog import catalog
from .metadata.calls import asset_catalog, resource_catalog, service_plan
from .metadata.migrations import TARGET, create_schema_sql, migration_plan
from .ontology.v1_2 import build_ontology, canonical_turtle
from .validation.checks import (knowledge_order, require, validate_graph, validate_ontology,
                                validate_scenarios, validate_source)


ROOT = Path(__file__).resolve().parent
MODULE = ROOT.parents[2]
MEMBER = "B1_supply_chain_ontology_v1.2.0.ttl"


def load(name):
    return json.loads((ROOT / name).read_text(encoding="utf-8"))


def json_bytes(value):
    return (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")


def digest(value):
    return sha256(value).hexdigest()


def check_inputs():
    manifest = load("manifest.json")
    require(manifest["state"] == "OFFLINE_CANDIDATE" and not manifest["approved_structures"],
            "Only the offline candidate is supported by this entry point")
    require(manifest["schemas"] == {"source": "ontology_demo_database", "facts": "cognitive_platform_data",
                                    "metadata": TARGET}, "Unexpected target schema")
    old, new = build_ontology(MODULE / manifest["ontology"]["baseline"])
    validate_ontology(old, new)
    ttl = canonical_turtle(new)
    key = Version(Model(manifest["ontology"]["domain"], manifest["ontology"]["model"]),
                  manifest["ontology"]["version"])
    limits = Limits()
    members, fingerprint, stage = package((Member(MEMBER, ttl),), limits)
    levels, _ = inspect_version(key, members, stage, limits)
    seed = build_rows(manifest["observation"])
    facts = tuple(manifest["facts"])
    validate_source(seed, facts)
    graph = project(seed, manifest)
    validate_graph(graph, seed, new)
    knowledge = load("knowledge/seeds.json")
    order = knowledge_order(knowledge, new)
    expectations = load(manifest["oracle"])
    require(digest(json_bytes(expectations)) == manifest["oracle_sha256"], "Independent oracle changed")
    coverage = validate_scenarios(seed, load(manifest["scenarios"]), expectations)
    metadata, migrations = migration_plan(MODULE / "scripts" / "migrations")
    require(metadata["table_count"] == 29, "ABC/BE-08 migration inventory changed")
    evidence = {
        "model": {"member": MEMBER, "member_sha256": digest(ttl), "package_sha256": fingerprint,
                  "baseline_rdf_sha256": digest(canonical_turtle(old)),
                  "baseline_file_lf_sha256": digest((MODULE / manifest["ontology"]["baseline"])
                                                   .read_text(encoding="utf-8").encode("utf-8")),
                  "triples": len(new), "baseline_triples": len(old), "validation_profile": {
                      str(lvl): record["status"] for lvl, record in enumerate(levels, 1)
                  },
                  "types": {str(t).split("#")[-1]: len(set(new.subjects(RDF.type, t)))
                            for t in (OWL.Class, OWL.ObjectProperty, OWL.DatatypeProperty)}},
        "source_tables": len(seed), "fact_tables": len(facts), "metadata_definitions": metadata["table_count"],
        "source_rows": sum(map(len, seed.values())), "fact_rows": sum(len(seed[table]) for table in facts),
        "graph_nodes": len(graph["nodes"]), "graph_edges": len(graph["relationships"]),
        "knowledge_assets": len(order), "independent_oracle_sha256": manifest["oracle_sha256"],
        "test_scope": "OFFLINE_ONLY", "local": "NOT_RUN",
    }
    structures = {}
    for table, records in seed.items():
        key = TABLES[table].key
        ordered = sorted(records, key=lambda record: record[key])
        source_hash = digest(json_bytes(ordered))
        structure_hash = digest(ddl(manifest["schemas"]["source"], (table,), facts).split(";\n\n", 1)[1].encode())
        structures[table] = {"key": key, "rows": len(ordered), "source": {
            "keys_sha256": digest(json_bytes([record[key] for record in ordered])),
            "content_sha256": source_hash, "structure_sha256": structure_hash,
        }}
        if table in facts:
            target_structure = ddl(manifest["schemas"]["facts"], (table,), facts).split(";\n\n", 1)[1]
            require(digest(target_structure.encode()) == structure_hash, "Nonidentical shared physical definition")
            structures[table]["facts"] = dict(structures[table]["source"])

    source, target = manifest["schemas"]["source"], manifest["schemas"]["facts"]
    mappings = catalog(manifest)
    business_schemas = "-- New approved empty schemas only; stop if a schema already exists.\n" + "".join(
        f"CREATE DATABASE {identifier(name)} CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin;\n"
        for name in (source, target)
    )
    files = {
        f"ontology/{MEMBER}": ttl,
        "ontology/validation.json": json_bytes(evidence["model"]),
        "business_data/00-create-empty-schemas.sql": business_schemas.encode(),
        "business_data/01-source-schema.sql": ddl(source, tuple(TABLES), facts).encode(),
        "business_data/02-source-seed.sql": seed_sql(source, tuple(TABLES), seed).encode(),
        "business_data/03-facts-schema.sql": ddl(target, facts, facts).encode(),
        "business_data/04-facts-seed.sql": seed_sql(target, facts, seed).encode(),
        "business_data/coverage.json": json_bytes({"data_version": manifest["version"],
                                                  "source_tables": structures,
                                                  "observation": manifest["observation"],
                                                  "SC-02_scope": load(manifest["scenarios"])["SC-02"],
                                                  "SC-02_collections": coverage, "authority": "OFFLINE_CANDIDATE"}),
        "graph_data/projection.json": json_bytes(graph),
        "graph_data/neo4j-parameters.json": json_bytes(statements(graph)),
        "mappings/catalog.json": json_bytes(mappings),
        "metadata/01-create-target.sql": create_schema_sql().encode(),
        "metadata/02-reused-migrations.sql": migrations.encode(),
        "metadata/plan.json": json_bytes(metadata),
        "metadata/resources.json": json_bytes(resource_catalog(manifest)),
        "metadata/assets.json": json_bytes(asset_catalog(manifest, mappings, knowledge)),
        "metadata/services.json": json_bytes(service_plan()),
        "knowledge/seeds.json": json_bytes(knowledge),
        "knowledge/order.json": json_bytes(order),
        "scenarios/scenarios.json": json_bytes(load(manifest["scenarios"])),
        "scenarios/independent-oracle.json": json_bytes(expectations),
    }
    files["manifest.json"] = json_bytes({**manifest, "evidence": evidence,
                                         "files": {name: digest(content) for name, content in files.items()}})
    return evidence, files


def compare_output(output, files):
    if not output.is_dir() or output.is_symlink():
        raise ValueError("The existing package directory is unavailable")
    actual = {path.relative_to(output).as_posix(): path for path in output.rglob("*") if path.is_file()}
    return set(actual) == set(files) and all(
        not actual[name].is_symlink() and actual[name].read_bytes() == content for name, content in files.items()
    )


def write_output(output, files):
    if output.exists():
        if compare_output(output, files):
            return "UNCHANGED"
        raise ValueError("Output differs; choose a new empty path. Existing artifacts were preserved.")
    if not output.parent.is_dir():
        raise ValueError("Create or select an existing parent directory for the package.")
    with TemporaryDirectory(dir=output.parent, prefix=".t04-stage-") as staging:
        temp = Path(staging) / "package"
        for name, content in files.items():
            path = temp / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
        try:
            temp.rename(output)
        except OSError:
            if output.is_dir() and compare_output(output, files):
                return "UNCHANGED"
            raise
    return "EXPORTED"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("check", "prepare", "plan"), nargs="?", default="check")
    parser.add_argument("--output", type=Path, help="New directory for prepare; existing exported package for check")
    args = parser.parse_args(argv)
    if args.command == "prepare" and args.output is None or args.command == "plan" and args.output is not None:
        parser.error("prepare requires --output; plan does not accept it")
    try:
        results, files = check_inputs()
        if args.command == "prepare":
            results["output"] = write_output(args.output, files)
        elif args.command == "check" and args.output is not None:
            require(compare_output(args.output, files), "exported files do not match compiled output")
            results["output"] = "VERIFIED"
        elif args.command == "plan":
            results = {"targets": load("manifest.json")["schemas"],
                       "files": sorted(files), "services": service_plan(), "status": "NOT_RUN"}
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")
    print(json.dumps(results, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
