"""Read-only inspection and atomic loading of the approved BE-04 graph projection."""

from contextlib import contextmanager
import os
import re
from urllib.parse import urlsplit

from neo4j import GraphDatabase, READ_ACCESS, WRITE_ACCESS
from neo4j.time import Date

from . import graph_plan
from .mysql_plan import PlanError

DATASET = "be04-supply-chain"
WRITE_BATCH_SIZE = 250
NODE_CONSTRAINTS = {("BE04Entity", "instance_id"), ("BE04LoadBatch", "dataset")}


@contextmanager
def session(*, writable=False, confirmed_database=None, use_configured_account=False):
    uri = os.getenv("NEO4J_URI") or os.getenv("NEO4J_BOLT_URI")
    database = os.getenv("NEO4J_DATABASE")
    endpoint = urlsplit(uri or "")
    if (endpoint.scheme != "bolt" or endpoint.hostname not in ("127.0.0.1", "localhost", "::1")
            or endpoint.port is None or endpoint.username or endpoint.password or endpoint.path not in ("", "/")
            or endpoint.query or endpoint.fragment or not database or database.lower() == "system"
            or not re.fullmatch(r"[a-zA-Z][a-zA-Z0-9.-]{0,62}", database)):
        raise PlanError("INVALID_GRAPH_TARGET")
    reader = os.getenv("NEO4J_USER") or os.getenv("NEO4J_USERNAME")
    if writable and not use_configured_account:
        user = os.getenv("BE04_NEO4J_WRITE_USER")
        password = os.getenv("BE04_NEO4J_WRITE_PASSWORD")
        if not reader or reader == user:
            raise PlanError("GRAPH_WRITE_TARGET_OR_ACCOUNT_NOT_ISOLATED")
    else:
        user = reader
        password = os.getenv("NEO4J_PASSWORD")
    if writable and database != confirmed_database:
        raise PlanError("GRAPH_WRITE_TARGET_OR_ACCOUNT_NOT_ISOLATED")
    if not user or not password:
        raise PlanError("GRAPH_TARGET_CREDENTIALS_REQUIRED")
    with GraphDatabase.driver(uri, auth=(user, password), connection_timeout=5, connection_acquisition_timeout=15,
                              max_transaction_retry_time=0) as driver:
        mode = WRITE_ACCESS if writable else READ_ACCESS
        with driver.session(database=database, default_access_mode=mode) as active:
            yield active, {"database": database, "port": endpoint.port,
                           "using_configured_account": writable and use_configured_account}


def facts(tx):
    server = tx.run("CALL dbms.components() YIELD name, versions, edition RETURN name, versions, edition").data()
    constraints = tx.run(
        "SHOW CONSTRAINTS YIELD name, type, labelsOrTypes, properties RETURN name, type, labelsOrTypes, properties"
    ).data()
    return {"server": server, "constraints": constraints}


def _required_constraints(constraints):
    present = {(item["labelsOrTypes"][0], item["properties"][0])
               for item in constraints if item["type"] in ("UNIQUENESS", "NODE_PROPERTY_UNIQUENESS")
               and len(item["labelsOrTypes"]) == len(item["properties"]) == 1}
    if not NODE_CONSTRAINTS <= present:
        raise PlanError("GRAPH_UNIQUENESS_CONSTRAINTS_REQUIRED")


def _counts(tx):
    nodes = tx.run("MATCH (n) RETURN count(n) AS total").single(strict=True)["total"]
    edges = tx.run("MATCH ()-[r]->() RETURN count(r) AS total").single(strict=True)["total"]
    return nodes, edges


def _properties(properties, batch):
    if properties.pop("load_batch_id", None) != batch:
        raise PlanError("GRAPH_TARGET_PROVENANCE_DIFFERS")
    return {key: (value.to_native() if isinstance(value, Date) else value) for key, value in properties.items()}


def inspect(tx, graph):
    node_count, edge_count = _counts(tx)
    summary = {"target_nodes": node_count, "target_relationships": edge_count}
    if node_count == edge_count == 0:
        return dict(summary, state="empty")
    if (node_count, edge_count) != (len(graph.nodes) + 1, len(graph.edges)):
        return dict(summary, state="conflict", reason="GRAPH_TARGET_COUNTS_DIFFER")
    markers = tx.run("MATCH (b:BE04LoadBatch) RETURN labels(b) AS labels, properties(b) AS batch").data()
    if len(markers) != 1 or markers[0]["labels"] != ["BE04LoadBatch"]:
        return dict(summary, state="conflict", reason="GRAPH_TARGET_BATCH_DIFFERS")
    marker = markers[0]["batch"]
    batch = marker.get("batch_id")
    if (not isinstance(batch, str) or not re.fullmatch(r"[0-9a-f-]{36}", batch)
            or marker.get("dataset") != DATASET or marker.get("mapping_sha256") != graph.mapping_sha256
            or marker.get("source_fingerprint") != graph.fingerprint):
        return dict(summary, state="conflict", reason="GRAPH_TARGET_BATCH_DIFFERS")

    nodes = {}
    edges = {}
    try:
        for record in tx.run("MATCH (n:BE04Entity) RETURN n.instance_id AS id, labels(n) AS labels, properties(n) AS p"):
            identity = record["id"]
            if identity not in graph.nodes or identity in nodes:
                raise PlanError("GRAPH_TARGET_NODE_ID_DIFFERS")
            nodes[identity] = {"labels": sorted(record["labels"]), "properties": _properties(record["p"], batch)}
        for record in tx.run("""MATCH (a:BE04Entity)-[r]->(b:BE04Entity)
                               RETURN r.edge_id AS id, type(r) AS kind, a.instance_id AS start,
                                      b.instance_id AS end, properties(r) AS p"""):
            identity = record["id"]
            if identity not in graph.edges or identity in edges:
                raise PlanError("GRAPH_TARGET_EDGE_ID_DIFFERS")
            edges[identity] = {"type": record["kind"], "start": record["start"], "end": record["end"],
                               "properties": _properties(record["p"], batch)}
        if graph_plan.digest(nodes, edges) != graph.fingerprint:
            raise PlanError("GRAPH_TARGET_CONTENT_DIFFERS")
    except (PlanError, TypeError, ValueError) as failure:
        reason = failure.code if isinstance(failure, PlanError) else "GRAPH_TARGET_CONTENT_DIFFERS"
        return dict(summary, state="conflict", reason=reason)
    return dict(summary, state="identical", load_batch_id=batch)


def _groups(records, key):
    by_kind = {}
    for record in records.values():
        by_kind.setdefault(key(record), []).append(record)
    for kind, group in by_kind.items():
        for start in range(0, len(group), WRITE_BATCH_SIZE):
            yield kind, group[start:start + WRITE_BATCH_SIZE]


def load(tx, graph, batch_id, time_utc):
    if graph.blocked:
        raise PlanError("GRAPH_SOURCE_VALIDATION_FAILED")
    server_info = facts(tx)
    _required_constraints(server_info["constraints"])
    view = inspect(tx, graph)
    if view["state"] == "conflict":
        raise PlanError(view["reason"])
    if view["state"] == "identical":
        return {**server_info, **view}

    tx.run(
        "CREATE (:BE04LoadBatch {dataset:$dataset, batch_id:$batch, source_fingerprint:$digest, "
        "mapping_sha256:$mapping, loaded_at_utc:$time})",
        dataset=DATASET, batch=batch_id, digest=graph.fingerprint, mapping=graph.mapping_sha256, time=time_utc,
    ).consume()
    for label, group in _groups(graph.nodes, lambda row: next(tag for tag in row["labels"] if tag != "BE04Entity")):
        records = [dict(row["properties"], load_batch_id=batch_id) for row in group]
        created = tx.run(f"UNWIND $records AS row CREATE (n:BE04Entity:{label}) SET n = row", records=records).consume()
        if created.counters.nodes_created != len(records):
            raise PlanError("GRAPH_NODE_WRITE_COUNT_DIFFERS")
    for kind, group in _groups(graph.edges, lambda row: row["type"]):
        records = [{"start": row["start"], "end": row["end"], "p": dict(row["properties"], load_batch_id=batch_id)}
                   for row in group]
        created = tx.run(
            f"""UNWIND $records AS row
                MATCH (a:BE04Entity {{instance_id:row.start}}), (b:BE04Entity {{instance_id:row.end}})
                CREATE (a)-[r:{kind}]->(b) SET r = row.p""", records=records,
        ).consume()
        if created.counters.relationships_created != len(records):
            raise PlanError("GRAPH_EDGE_WRITE_COUNT_DIFFERS")
    result = inspect(tx, graph)
    if result["state"] != "identical" or result["load_batch_id"] != batch_id:
        raise PlanError("GRAPH_POST_LOAD_VERIFICATION_FAILED")
    return {**server_info, **result, "state": "loaded"}
