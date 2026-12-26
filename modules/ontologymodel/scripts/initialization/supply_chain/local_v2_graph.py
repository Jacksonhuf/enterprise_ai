"""Guarded upgrade of T04SupplyChain in the existing demo container. Never delete a node or edge."""
import argparse
import json
import re
import subprocess

from . import initialize as init, v2
from .validation.checks import require


def cypher(value):
    if isinstance(value, dict):
        require(all(re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", k) for k in value), "Unexpected property key")
        return "{" + ",".join("`" + k + "`:" + cypher(v) for k, v in value.items()) + "}"
    if isinstance(value, list):
        return "[" + ",".join(map(cypher, value)) + "]"
    return json.dumps(value, ensure_ascii=False)


def run(script, *, write=False):
    mode = "write" if write else "read"
    shell = ('set -eu; test -n "$NEO4J_AUTH"; export NEO4J_USERNAME="${NEO4J_AUTH%%/*}" '
             'NEO4J_PASSWORD="${NEO4J_AUTH#*/}"; exec cypher-shell -a bolt://127.0.0.1:7687 -d neo4j '
             f'--history in-memory --format plain --access-mode {mode}')
    result = subprocess.run(["docker", "exec", "-i", "manufacturing-neo4j", "sh", "-c", shell],
                            input=script + "\n", encoding="utf8", capture_output=True, timeout=120)
    if result.returncode:
        print(result.stderr[:220] if "password" not in result.stderr.lower() else "Container authentication error")
        raise ValueError("Graph operation failed")
    return result.stdout.splitlines()


def guards(graph):
    meta = {key: graph[key] for key in ("dataset", "batch", "model_version", "projection_sha256")}
    nodes = [dict(labels=["T04SupplyChain", *n["labels"]], props=dict(iri=n["iri"], **n["properties"], **meta))
             for n in graph["nodes"]]
    edges = [dict(start=e["start"], end=e["end"], kind=e["type"],
                  props=dict(iri=e["iri"], source_table=e["table"], source_key=e["key"], **meta))
             for e in graph["relationships"]]
    yield "MATCH (n:T04SupplyChain)", f"count(n) = {len(nodes)}"
    yield "MATCH (n:T04SupplyChain)-[r]-(m) WHERE NOT m:T04SupplyChain", "count(r) = 0"
    yield "MATCH (:T04SupplyChain)-[r]->(:T04SupplyChain)", f"count(r) = {len(edges)}"
    yield (f"UNWIND {cypher(nodes)} AS row MATCH (n:T04SupplyChain {{iri:row.props.iri}}) "
           "WHERE properties(n)=row.props AND size(labels(n))=size(row.labels) "
           "AND all(l IN labels(n) WHERE l IN row.labels)"), f"count(DISTINCT n.iri) = {len(nodes)}"
    yield (f"UNWIND {cypher(edges)} AS row MATCH (n:T04SupplyChain {{iri:row.start}})-[r]->"
           "(m:T04SupplyChain {iri:row.end}) WHERE type(r)=row.kind AND properties(r)=row.props"), (
               f"count(DISTINCT r.iri) = {len(edges)}")


def verify(graph):
    checks = [query + " RETURN " + predicate + " AS ok;" for query, predicate in guards(graph)]
    lines = run("\n".join(checks))
    require(lines == ["ok", "TRUE"] * len(checks) or lines == ["ok", "true"] * len(checks),
            "Graph verification failed: " + str(lines[:10]))
    print("MATCH", graph["batch"], len(graph["nodes"]), len(graph["relationships"]))


def guard(query, predicate):
    # A mismatch must fail the open transaction before :commit, including missing rows.
    return query + " RETURN 1 / CASE WHEN " + predicate + " THEN 1 ELSE 0 END AS checked;"


def upgrade(mode):
    files, _, _, graph, *_ = v2.compile_package()
    require(init.compare_output(v2.OUTPUT, files), "Package differs")
    old = init.load("package/graph_data/projection.json")
    if mode == "verify":
        return verify(graph)
    verify(old)
    if mode == "apply":
        statements = [":begin", *(guard(*pair) for pair in guards(old))]
        for pattern, entity in (("(n:T04SupplyChain)", "n"), ("(:T04SupplyChain)-[r]->(:T04SupplyChain)", "r")):
            statements.append(f"MATCH {pattern} WHERE {entity}.projection_sha256={cypher(old['projection_sha256'])} "
                              f"SET {entity}.projection_sha256={cypher(graph['projection_sha256'])};")
        for command in init.statements(graph)["transaction"]:
            query = command["query"].removesuffix(" RETURN count(n) AS applied").removesuffix(" RETURN count(r) AS applied")
            statements.append(re.sub(r"\$(\w+)", lambda m: cypher(command["parameters"][m[1]]), query) + ";")
        statements.extend(guard(*pair) for pair in guards(graph))
        run("\n".join([*statements, ":commit"]), write=True)
        verify(graph)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("preview", "apply", "verify"))
    upgrade(parser.parse_args().mode)
