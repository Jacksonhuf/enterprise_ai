"""Recompute the BE-04 projection and compare actual nodes, edges and provenance without writes."""

import argparse
from pathlib import Path

from . import mysql_plan, neo4j_store
from .neo4j_load import emit, prepare, read_target


def run(evidence, sources):
    graph = prepare(evidence, sources)
    if graph.blocked:
        raise mysql_plan.PlanError("GRAPH_SOURCE_VALIDATION_FAILED")
    with neo4j_store.session() as (session, target):
        evidence["target"] = target
        result = session.execute_read(read_target, graph)
        evidence["target"].update(result)
    if result["state"] != "identical":
        raise mysql_plan.PlanError(result.get("reason", "GRAPH_TARGET_EMPTY"))
    evidence["status"] = "verified"
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sources", type=Path, required=True, help="Use the same source-resource ID map as the load")
    parser.add_argument("--env-file", type=Path, help="Optional private environment file, e.g. .env")
    args = parser.parse_args(argv)
    return emit(args, "neo4j-verify", lambda evidence: run(evidence, args.sources))


if __name__ == "__main__":
    raise SystemExit(main())
