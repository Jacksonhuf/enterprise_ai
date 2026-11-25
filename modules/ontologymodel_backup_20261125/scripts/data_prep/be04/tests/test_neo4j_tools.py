from contextlib import contextmanager
from copy import deepcopy
from datetime import date
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

import pytest
from rdflib import Graph, Namespace, OWL, RDF, RDFS

from scripts.data_prep.be04 import graph_plan, mysql_plan, neo4j_load, neo4j_store, verify_neo4j


@pytest.fixture
def ready():
    mapping, refs, mapping_hash = graph_plan.configuration(neo4j_load.EXAMPLE)
    source = {table: [] for table in graph_plan.KEYS}

    def row(table, key, **values):
        result = {}
        for column, spec in mapping["tables"][table]["columns"].items():
            kind = spec["type"]
            if spec["nullable"]:
                default = None
            elif kind.startswith("decimal"):
                default = Decimal("1.2500")
            elif kind == "date":
                default = date(2026, 11, 20)
            elif kind in ("int", "tinyint(1)"):
                default = 1
            else:
                default = "Test value"
            result[column] = default
        result.update({graph_plan.KEYS[table]: key, **values})
        source[table].append(result)

    row("customers", "customer", customer_name="Known name", credit_limit=Decimal("7.25"))
    row("suppliers", "supplier")
    row("finished_items", "finished", item_description="Same name")
    row("component_items", "component", item_description="Same name")
    row("work_centers", "center")
    row("bom_headers", "header", parent_item_id="finished")
    row("bom_items", "level", bom_id="header", child_item_id="component")
    row("bom_alternatives", "alternate", bom_item_id="level", alt_item_id="component")
    row("item_suppliers", "supply", item_id="component", supplier_id="supplier")
    row("routings", "route", item_id="finished", bottleneck_wc_id="center")
    row("routings", "alternative-route", item_id="finished", bottleneck_wc_id="center")
    row("routing_operations", "before", routing_id="route", wc_id="center")
    row("routing_operations", "after", routing_id="route", wc_id="center")
    row("routing_alternatives", "switch", routing_id="route", alternative_routing_id="alternative-route")
    row("routing_operation_dependencies", "depends", routing_op_id="after", predecessor_routing_op_id="before",
        overlap_percentage=Decimal("25.50"))
    row("work_center_setup_matrix", "setup", wc_id="center", from_item_id="finished", to_item_id="component",
        setup_time_hours=Decimal("0.25"))
    return (mapping, refs, mapping_hash), source


def test_pinned_ttl_declares_the_projected_classes_and_semantic_properties(ready):
    settings, source = ready
    mapping, _, _ = settings
    ontology = Graph().parse(graph_plan.ROOT / graph_plan.MODEL_FILE, format="turtle")
    sc = Namespace(graph_plan.SEMANTIC)
    assert ontology.value(sc.SupplyChainOntology, OWL.versionInfo).toPython() == "1.1.0"
    for node in mapping["nodes"].values():
        if node["class"] is None:
            continue
        kind = sc[node["class"]]
        assert (kind, RDF.type, OWL.Class) in ontology
        for field in node["fields"]:
            assert (sc[field], RDF.type, OWL.DatatypeProperty) in ontology
            assert (sc[field], RDFS.domain, kind) in ontology
    instance = graph_plan.transform(*settings, source)
    for edge in instance.edges.values():
        predicate = edge["properties"].get("property_iri")
        if predicate is None:
            assert edge["type"].startswith("BE04_")
            continue
        term = sc[mapping["relationships"][edge["type"]]]
        assert (term, RDF.type, OWL.ObjectProperty) in ontology
        for direction, relation in (("start", RDFS.domain), ("end", RDFS.range)):
            role = instance.nodes[edge[direction]]["properties"].get("class_iri")
            required = ontology.value(term, relation)
            assert required == OWL.Thing or str(required) == role


def test_deterministic_cover_for_all_tables_and_exact_technical_edges(ready):
    settings, rows = ready
    graph = graph_plan.transform(*settings, rows)
    reversed_rows = {table: list(reversed(data)) for table, data in rows.items()}
    assert graph_plan.transform(*settings, reversed_rows).fingerprint == graph.fingerprint
    assert len(graph.stats()) == 14 and all(row["mapped"] >= 1 for row in graph.stats())
    assert not graph.issues
    customer = graph.nodes[graph_plan.instance_id("customers", "customer")]["properties"]
    assert "credit_limit" not in customer
    finished = graph_plan.instance_id("finished_items", "finished")
    component = graph_plan.instance_id("component_items", "component")
    assert finished != component
    assert "class_iri" not in graph.nodes[component]["properties"]
    related = {edge["type"]: edge for edge in graph.edges.values() if edge["type"].startswith("BE04_")}
    dependency = related["BE04_TEMPLATE_PRECEDES"]
    assert dependency["start"] == graph_plan.instance_id("routing_operations", "before")
    assert dependency["end"] == graph_plan.instance_id("routing_operations", "after")
    assert dependency["properties"]["overlap_percentage"] == "25.50"
    assert related["BE04_FROM_ITEM"]["end"] == finished and related["BE04_TO_ITEM"]["end"] == component
    assert graph_plan.instance_id("customers", "A:B") != graph_plan.instance_id("customers", "A%3AB")


def test_missing_and_ambiguous_links_block_and_optional_setup_is_reported(ready):
    settings, rows = ready
    rows["component_items"].append(dict(rows["component_items"][0], item_id="finished"))
    rows["bom_items"][0]["child_item_id"] = "missing"
    rows["work_center_setup_matrix"][0]["from_item_id"] = None
    graph = graph_plan.transform(*settings, rows)
    assert graph.blocked
    codes = {issue["code"]: issue for issue in graph.issues}
    assert codes["AMBIGUOUS_REFERENCE"]["key"] == "header"
    assert codes["MISSING_REFERENCE"]["key"] == "level"
    assert codes["OPTIONAL_REFERENCE_NOT_SET"]["blocking"] is False
    with pytest.raises(mysql_plan.PlanError, match="GRAPH_SOURCE_VALIDATION_FAILED"):
        neo4j_store.load(None, graph, str(uuid4()), "test")


def test_duplicate_keys_are_rejected_before_graph_construction(ready):
    settings, rows = ready
    rows["customers"].append(rows["customers"][0].copy())
    with pytest.raises(mysql_plan.PlanError, match="INVALID_BUSINESS_KEY"):
        graph_plan.transform(*settings, rows)


class QueryResult(list):
    def single(self, strict):
        assert strict and len(self) == 1
        return self[0]

    def data(self):
        return list(self)

    def consume(self):
        return self.summary


class StoredGraph:
    def __init__(self, graph):
        self.graph = graph
        self.batch = str(uuid4())
        self.nodes = {}
        self.edges = {}
        self.marker = None
        self.writes = []

    def run(self, statement, **params):
        if statement.startswith("CALL dbms"):
            return QueryResult([{"versions": ["fake"], "edition": "fake"}])
        if statement.startswith("SHOW CONSTRAINTS"):
            return QueryResult([{"labelsOrTypes": [label], "properties": [key], "type": "UNIQUENESS"}
                                for label, key in sorted(neo4j_store.NODE_CONSTRAINTS)])
        if statement == "MATCH (n) RETURN count(n) AS total":
            return QueryResult([{"total": len(self.nodes) + (self.marker is not None)}])
        if statement == "MATCH ()-[r]->() RETURN count(r) AS total":
            return QueryResult([{"total": len(self.edges)}])
        if statement.startswith("MATCH (b:"):
            return QueryResult([{"labels": ["BE04LoadBatch"], "batch": self.marker}])
        if statement.startswith("MATCH (n:"):
            return QueryResult(deepcopy(list(self.nodes.values())))
        if statement.startswith("MATCH (a:"):
            return QueryResult(deepcopy(list(self.edges.values())))
        self.writes.append(statement)
        result = QueryResult()
        if statement.startswith("CREATE (:BE04LoadBatch"):
            self.marker = {"dataset": params["dataset"], "batch_id": params["batch"],
                           "source_fingerprint": params["digest"], "mapping_sha256": params["mapping"]}
        elif "CREATE (n:BE04Entity:" in statement:
            for props in params["records"]:
                identity = props["instance_id"]
                self.nodes[identity] = {"id": identity, "labels": self.graph.nodes[identity]["labels"], "p": props}
            result.summary = SimpleNamespace(counters=SimpleNamespace(nodes_created=len(params["records"])))
        elif "CREATE (a)-[r:" in statement:
            for record in params["records"]:
                props = record["p"]
                identity = props["edge_id"]
                edge = self.graph.edges[identity]
                assert record["start"] == edge["start"] and record["end"] == edge["end"]
                self.edges[identity] = {"id": identity, "kind": edge["type"], "start": record["start"],
                                        "end": record["end"], "p": props}
            result.summary = SimpleNamespace(counters=SimpleNamespace(relationships_created=len(params["records"])))
        else:
            pytest.fail("Unexpected statement")
        if not hasattr(result, "summary"):
            result.summary = None
        return result


def test_graph_loading_rechecks_properties_and_replay_does_not_write(ready):
    settings, rows = ready
    graph = graph_plan.transform(*settings, rows)
    target = StoredGraph(graph)
    first = neo4j_store.load(target, graph, target.batch, "test-time")
    assert first["state"] == "loaded" and first["target_nodes"] == len(graph.nodes) + 1
    before = len(target.writes)
    again = neo4j_store.load(target, graph, str(uuid4()), "test-time")
    assert again["state"] == "identical" and again["load_batch_id"] == target.batch
    assert len(target.writes) == before
    next(iter(target.edges.values()))["p"]["source_key"] = "modified"
    assert neo4j_store.inspect(target, graph)["reason"] == "GRAPH_TARGET_CONTENT_DIFFERS"
    with pytest.raises(mysql_plan.PlanError, match="GRAPH_TARGET_CONTENT_DIFFERS"):
        neo4j_store.load(target, graph, str(uuid4()), "test-time")
    assert len(target.writes) == before


def test_cli_default_never_connects_to_graph_and_verifier_is_read_only(ready, monkeypatch, capsys):
    settings, rows = ready
    graph = graph_plan.transform(*settings, rows)
    target = StoredGraph(graph)
    neo4j_store.load(target, graph, target.batch, "test-time")
    connections = []
    monkeypatch.setattr(neo4j_load, "prepare", lambda evidence, sources: graph)
    monkeypatch.setattr(verify_neo4j, "prepare", lambda evidence, sources: graph)

    @contextmanager
    def session(**kwargs):
        connections.append(kwargs)
        active = SimpleNamespace(execute_read=lambda callback, projection: callback(target, projection))
        yield active, {"database": "neo4j"}

    monkeypatch.setattr(neo4j_store, "session", session)
    assert neo4j_load.main([]) == 0 and not connections
    assert '"status": "converted"' in capsys.readouterr().out
    assert verify_neo4j.run({}, neo4j_load.EXAMPLE) == 0
    assert connections == [{}]


def test_configured_admin_graph_write_requires_explicit_matching_database(monkeypatch):
    monkeypatch.setenv("NEO4J_URI", "bolt://localhost:7687")
    monkeypatch.setenv("NEO4J_DATABASE", "neo4j")
    monkeypatch.setenv("NEO4J_USER", "example")
    monkeypatch.setenv("NEO4J_PASSWORD", "fixture")
    with pytest.raises(mysql_plan.PlanError, match="GRAPH_WRITE_TARGET_OR_ACCOUNT_NOT_ISOLATED"):
        with neo4j_store.session(writable=True, confirmed_database="wrong", use_configured_account=True):
            pytest.fail("Mismatched explicit target should fail before connecting")
