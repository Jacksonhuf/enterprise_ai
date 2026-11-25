"""Convert the fourteen-table BE-04 snapshot and optionally load the approved Neo4j target."""

import argparse
import json
from pathlib import Path

from dotenv import load_dotenv
from mysql.connector import Error
from neo4j.exceptions import DriverError, Neo4jError

from . import graph_plan, mysql_plan, neo4j_store

EXAMPLE = Path(__file__).with_name("neo4j_sources.example.json")


def prepare(evidence, sources):
    mapping, resource_refs, mapping_sha256 = graph_plan.configuration(sources)
    with mysql_plan.connect("GRAPH_SOURCE") as source:
        version, data = graph_plan.read_tables(source, mapping)
    graph = graph_plan.transform(mapping, resource_refs, mapping_sha256, data)
    evidence.update(
        source_version=version, model_version=mapping["model_version"], model_sha256=mapping["model_sha256"],
        mapping_sha256=mapping_sha256, source_fingerprint=graph.fingerprint,
        nodes=len(graph.nodes), relationships=len(graph.edges), tables=graph.stats(), issues=graph.issues,
    )
    return graph


def read_target(tx, graph):
    return {**neo4j_store.facts(tx), **neo4j_store.inspect(tx, graph)}


def run(evidence, sources, *, execute=False, check_target=False, confirmed_database=None,
        use_configured_account=False):
    if execute and (sources is None or not confirmed_database):
        raise mysql_plan.PlanError("EXPLICIT_GRAPH_SOURCE_AND_TARGET_REQUIRED")
    graph = prepare(evidence, sources or EXAMPLE)
    if graph.blocked:
        raise mysql_plan.PlanError("GRAPH_SOURCE_VALIDATION_FAILED")
    if not execute and not check_target:
        evidence["status"] = "converted"
        return 0
    with neo4j_store.session(writable=execute, confirmed_database=confirmed_database,
                            use_configured_account=use_configured_account) as (session, target):
        evidence["target"] = target
        if execute:
            result = session.execute_write(neo4j_store.load, graph, evidence["run_id"], evidence["time_utc"])
        else:
            result = session.execute_read(read_target, graph)
        evidence["target"].update(result)
    if result["state"] == "conflict":
        raise mysql_plan.PlanError(result["reason"])
    evidence["status"] = result["state"]
    return 0


def emit(args, operation, work):
    evidence = mysql_plan.report(operation)
    evidence.pop("target_database")
    evidence["mapping"] = graph_plan.VERSION
    try:
        if args.env_file is not None:
            if not args.env_file.is_file():
                raise mysql_plan.PlanError("ENV_FILE_UNAVAILABLE")
            load_dotenv(args.env_file, override=False)
        status = work(evidence)
    except mysql_plan.PlanError as failure:
        evidence.update(status="failed", error={"code": failure.code, "table": failure.table})
        status = 2
    except Error as failure:
        evidence.update(status="failed", error={"code": "MYSQL_ERROR", "errno": failure.errno})
        status = 2
    except (Neo4jError, DriverError) as failure:
        evidence.update(status="failed", error={"code": "NEO4J_ERROR", "type": type(failure).__name__})
        status = 2
    except (OSError, ValueError, KeyError, TypeError):
        evidence.update(status="failed", error={"code": "INVALID_LOCAL_CONFIGURATION_OR_DATA"})
        status = 2
    print(json.dumps(evidence, ensure_ascii=True, indent=2))
    return status


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--dry-run", action="store_true", help="Transform and report without writes (default)")
    modes.add_argument("--execute", action="store_true", help="Load only after specific G-NEO4J-WRITE authorization")
    parser.add_argument("--check-target", action="store_true", help="Include a read-only Neo4j target check in the plan")
    parser.add_argument("--target-database", help="Explicit confirmation of the intended database for --execute")
    parser.add_argument("--use-configured-account", action="store_true",
                        help="Use the approved local NEO4J_USER account for the explicit write")
    parser.add_argument("--sources", type=Path, help="Explicit source-resource ID map required for --execute")
    parser.add_argument("--env-file", type=Path, help="Optional private environment file, e.g. .env")
    args = parser.parse_args(argv)
    operation = "neo4j-load" if args.execute else "neo4j-dry-run"
    return emit(args, operation, lambda evidence: run(
        evidence, args.sources, execute=args.execute, check_target=args.check_target,
        confirmed_database=args.target_database, use_configured_account=args.use_configured_account,
    ))


if __name__ == "__main__":
    raise SystemExit(main())
