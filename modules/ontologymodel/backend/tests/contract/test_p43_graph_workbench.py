"""P4-3. A graph slice is pinned to one approved mapping, model, batch and caller."""

from contextlib import nullcontext
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from types import SimpleNamespace
from unittest.mock import Mock

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest
from rdflib import Graph

from backend.tests.contract.test_d01b_publish_enable import Journal
from backend.tests.contract.test_t04_c1_a5_structure import TOKEN, scene
from backend.tests.contract.test_t04_c1_graph_access import ledger
from cognitive_platform.a5_publish_enable import PublicationConfirmations, PublishAndEnableService, PublishIntent, PublishRequest
from cognitive_platform.c1_workbench import C1Workbench, C1WorkbenchDependencies
from cognitive_platform.domains.a_assets.a5_model import Candidate, candidate_digest
from cognitive_platform.domains.a_assets.a6_model import AssetVersion, ProfessionalVersion
from cognitive_platform.domains.b_cognition.b1_worker import extract
from cognitive_platform.domains.c_resources.c1_graph_access import C1GraphAccess, GraphGrant, GraphKey
from cognitive_platform.domains.c_resources.c1_inputs import GraphManifest, Selection
from cognitive_platform.domains.c_resources.c1_model import C1Error
from cognitive_platform.domains.c_resources.c1_neo4j import Neo4jGraphReader, READ_ACCESS
from cognitive_platform.graph_workbench import PublishedGraphPolicy
from cognitive_platform.mapping_workbench import MappingWorkbench
from cognitive_platform.workbench_rest import mount_workbench


@pytest.fixture
def books(scene):
    catalog, _, auth, c1, _, a5, _ = scene
    ttl = b"""
    @prefix lib: <urn:lib:> .
    @prefix owl: <http://www.w3.org/2002/07/owl#> .
    @prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
    lib:Book a owl:Class ; rdfs:label "Record" .
    lib:Writer a owl:Class ; rdfs:label "Record" .
    lib:author a owl:ObjectProperty ; rdfs:domain lib:Book ; rdfs:range lib:Writer .
    lib:title a owl:DatatypeProperty ; rdfs:domain lib:Book ; rdfs:range <http://www.w3.org/2001/XMLSchema#string> .
    """
    index = extract(Graph().parse(data=ttl, format="turtle"), "1")
    digest = sha256(ttl).hexdigest()
    a5._b1 = SimpleNamespace(read_package=lambda _, key: dict(key=key, digest=digest, members=[("b.ttl", ttl, digest)]),
                              browse=lambda *_: index)
    current = Mock(side_effect=lambda _, ref: AssetVersion("1"*32, 1, ProfessionalVersion(ref, "1"), digest, 1, "ok"))
    a5._publication_version = current
    catalog.source.update(kind="NEO4J", enabled=1)
    catalog.resource.update(kind="GRAPH", location=dict(database="books", subgraph="collection", load_batch_id="v5"))
    key = GraphKey(catalog.source["source_id"], 3, catalog.resource["resource_id"], 7, "library", 1, 1)
    base = dict(source_id=key.source_id, source_revision=3, resource_id=key.resource_id, resource_revision=7)
    manifest = GraphManifest(**base, load_batch_id="v5", nodes=[
        dict(label="Volume", keys=["isbn", "part"], properties=["title"]),
        dict(label="Person", keys=["person_id"], properties=[])],
        edges=[dict(start="Person", relationship="WROTE", end="Volume", properties=["rank"])])
    reader = Mock()
    resources = C1Workbench(C1WorkbenchDependencies(lambda _: "test", Mock(), Mock(), Mock(),
                                                     graph_manifest=lambda *_: manifest),
                            c1, identity_provider=auth, policy_provider=auth)
    a5._graph_structure = resources.structure
    proof = resources.structure(TOKEN, Selection(**base))["digest"]
    detail = dict(start=dict(iri="urn:lib:Book", label="Volume", keys=["isbn", "part"]),
                  end=dict(iri="urn:lib:Writer", label="Person", keys=["person_id"]),
                  predicate="urn:lib:author", relationship="WROTE", direction="IN",
                  manifest_digest=proof, load_batch_id="v5", fields=[
                      dict(owner="START", name="title", iri="urn:lib:title", datatype="string"),
                      dict(owner="EDGE", name="rank", datatype="integer")])
    candidate = dict(kind="PROPERTY_GRAPH", name="library", graph=detail, resources=[
        dict(source_id=key.source_id, source_revision=3, resource_id=key.resource_id, revision=7)],
        b1=dict(domain="library", model="catalog", version="1", digest=digest))
    form = dict(mapping_id="library", candidate=candidate, selections={key.resource_id: proof})
    now = datetime.now(UTC)
    grant = GraphGrant(key, "approved", now + timedelta(hours=1), detail["predicate"], "WROTE", ("OUT", "IN"),
                       (("urn:b", "Volume", ("isbn", "part"), ("i", "a")), ("urn:p", "Person", "person_id", "p")),
                       (("urn:edge", "urn:p", "urn:b"),), (("Volume", "title", "string"),), (("batch", "v5"),),
                       1, 8192, 2, edge_fields=(("rank", "integer"),))
    policy, intents, c2 = Mock(), Mock(), Mock()
    journal = Journal()
    a5._repository.mark_operation_published = journal.mark_published
    service = PublishAndEnableService(a5, c2, identities=auth, confirmations=PublicationConfirmations(auth),
                                      intents=intents, journal=journal, provisioner=c2)
    graph = C1GraphAccess(c1, identity_provider=auth, policy_provider=auth, policy=PublishedGraphPolicy(a5, policy),
                          reader=reader)
    wb = MappingWorkbench(Mock(), resources, a5, c2, service, None, None, graph=graph)
    app = FastAPI()
    mount_workbench(app, wb, lambda _: TOKEN, mappings=True)
    client = TestClient(app)

    def post(route, body, status=200):
        response = client.post("/api/a5/workbench/" + route, json=body, headers={"Authorization": "Bearer test"})
        assert response.status_code == status, (response.status_code, response.text)
        return response.json()

    def raw(*args, structure, **kwargs):
        return [("urn:b", ["Volume"], dict(isbn="i", part="a", title="STRING NOT NULL" if structure else "Book"),
                 {"batch": "v5"}), ("urn:p", ["Person"], dict(person_id="p"), {"batch": "v5"})], [
            ("urn:edge", "urn:p", "urn:b", "WROTE", {"batch": "v5"}, {"rank": "INTEGER NOT NULL" if structure else 2})]

    reader.read.side_effect = raw

    def save():
        assert post("check", form)["valid"]
        saved = post("save", form)
        policy.resolve.return_value = replace(grant, mapping_digest=saved["mapping_digest"])
        version = dict(key=dict(asset_id="1"*32, mapping_id="library"), revision=1, mapping_digest=saved["mapping_digest"])
        assert post("verify", version | dict(selections=form["selections"]))["expected_generation"] == 0
        intent = PublishRequest(**version, operation_id="e"*32, expected_generation=0, action="PUBLISH_GRAPH",
                                expires_at=now + timedelta(minutes=1))
        intents.resolve.return_value = PublishIntent(intent, auth.authenticate(TOKEN))
        return dict(intent=intent.model_dump(mode="json"), selections=form["selections"], consent="consent")

    query = dict(**base, mapping_id="library", revision=1, generation=1, start="urn:b", predicate=detail["predicate"],
                 direction="OUT", depth=1)
    return SimpleNamespace(post=post, form=form, detail=detail, manifest=manifest, save=save, query=query, c2=c2,
                           catalog=catalog, current=current, policy=policy, reader=reader, raw=raw, journal=journal,
                           a5=a5, graph=graph)


def test_legacy_graph_digest_and_read_only_boundary(books):
    import json

    old = dict(books.form["candidate"])
    old.pop("graph")
    old["graph_import"] = dict(source_manifest="original", format_version="1", fingerprint="a"*64)
    candidate = Candidate.model_validate_json(json.dumps(old))
    original = candidate.model_dump(mode="json")
    assert "graph" not in original
    assert candidate_digest(candidate) == sha256(json.dumps(original, sort_keys=True,
                                                            separators=(",", ":")).encode()).hexdigest()
    books.a5.create(TOKEN, "legacy", candidate)
    assert books.post("read", dict(mapping_id="legacy"))["candidate"] == original
    books.post("save", books.form | dict(mapping_id="legacy", candidate=old, expected_revision=1), 422)
    books.post("save", books.form | dict(mapping_id="legacy", expected_revision=1), 422)


@pytest.mark.parametrize("duplicate", ["edge", "property"])
def test_ambiguous_inventory_does_not_produce_a_mapping(books, duplicate):
    if duplicate == "edge":
        books.manifest.edges.append(books.manifest.edges[0])
    else:
        books.manifest.nodes[0].properties.append("title")
    books.post("check", books.form, 503)


def test_parameterized_driver_uses_read_session_and_only_approved_fields(books):
    books.post("execute", books.save())
    driver, session = Mock(), Mock()
    driver.session.return_value = nullcontext(session)
    session.run.return_value = [
        {"result": ["node", "urn:b", ["Volume"], [["isbn", "i"], ["part", "a"]], [["title", "Book"]], ["v5"]]},
        {"result": ["node", "urn:p", ["Person"], [["person_id", "p"]], [], ["v5"]]},
        {"result": ["edge", "urn:edge", "urn:p", "urn:b", [["rank", 2]], ["v5"]]},
    ]
    books.graph._reader = Neo4jGraphReader(lambda _: driver)
    result = books.post("graph/read", books.query)
    assert result["edges"][0]["properties"] == {"rank": 2}
    driver.session.assert_called_once_with(database="books", default_access_mode=READ_ACCESS)
    statement, params = session.run.call_args.args
    assert 0 < statement.timeout <= 2 and params["node_limit"] == 3 and params["edge_limit"] == 2
    assert params["edge_fields"] == ["rank"] and params["nodes"][0][2:] == [["isbn", "part"], ["title"]]
    assert all(value not in statement.text for value in ("urn:b", "WROTE", "Volume", "isbn"))


def test_graph_publishes_without_c2_and_normalizes_physical_direction(books):
    b = books
    body = b.save()
    b.post("execute", body | dict(intent=body["intent"] | dict(action="ENABLE")), 400)
    state = b.post("execute", body)
    assert state["status"] == "PUBLISHED" and not state["pointer"]
    assert b.post("execute", body)["formal"] == state["formal"] and len(b.journal.rows) == 1
    shape = b.post("graph/inspect", b.query)
    data = b.post("graph/read", b.query)
    assert data["proof"] == shape["proof"] and shape["edges"][0]["properties"] == {"rank": "integer"}
    assert data["nodes"][0]["key"] == ["i", "a"] and data["nodes"][0]["properties"] == {"title": "Book"}
    assert data["edges"] == [dict(iri="urn:edge", start="urn:b", end="urn:p", predicate="urn:lib:author",
                                  properties={"rank": 2})]
    reverse = b.post("graph/read", b.query | dict(start="urn:p", direction="IN"))
    assert reverse["edges"] == data["edges"] and reverse["proof"] != data["proof"]
    b.post("graph/read", b.query | dict(cypher="RETURN 1"), 400)
    b.post("graph/read", b.query | dict(depth=2), 429)
    b.post("revoke", dict(mapping_id="library", expected_generation=1, kind="PROPERTY_GRAPH"))
    b.post("graph/read", b.query, 409)
    assert b.post("read", dict(mapping_id="library"))["formal"]["status"] == "REVOKED"
    assert not b.c2.mock_calls


@pytest.mark.parametrize("fault", ["keys", "direction", "same_label", "predicate", "owner", "datatype", "duplicate"])
def test_invalid_graph_fields_block_saving(books, fault):
    d = books.detail
    if fault == "keys":
        d["start"]["keys"].reverse()
    elif fault == "direction":
        d["direction"] = "OUT"
    elif fault == "same_label":
        d["start"]["iri"] = d["end"]["iri"]
    elif fault == "predicate":
        d["predicate"] = "urn:no:such"
    elif fault == "owner":
        d["fields"][1]["owner"] = "END"
    elif fault == "datatype":
        d["fields"][0]["datatype"] = "integer"
    else:
        d["fields"].append(d["fields"][0])
    issues = books.post("check", books.form)["issues"]
    assert issues and books.post("save", books.form, 422)["error"]["issues"] == issues


@pytest.mark.parametrize("fault", ["batch", "resource", "manifest", "model"])
def test_drift_before_publication_is_not_journaled(books, fault):
    body = books.save()
    if fault == "batch":
        books.manifest.load_batch_id = "v6"
    elif fault == "resource":
        books.catalog.resource["revision"] += 1
    elif fault == "manifest":
        books.manifest.edges[0].properties.append("other")
    else:
        books.current.side_effect = lambda *_: None
    books.post("execute", body, {"batch": 503, "model": 403}.get(fault, 409))
    assert not books.journal.rows


@pytest.mark.parametrize("fault", ["digest", "model", "edge_fields", "endpoint", "duplicate", "withdraw", "leak"])
def test_inconsistent_grants_and_changed_dependencies_do_not_release_rows(books, fault):
    b = books
    b.post("execute", b.save())
    grant = b.policy.resolve.return_value
    if fault in ("withdraw", "leak"):
        def changed(*args, **kwargs):
            rows, links = b.raw(*args, **kwargs)
            if fault == "withdraw":
                b.current.side_effect = lambda *_: None
            else:
                links[0][-1]["secret"] = "hidden"
            return rows, links
        b.reader.read.side_effect = changed
    else:
        change = dict(digest=dict(mapping_digest="f"*64), model=dict(version=grant.version + (("model_version", "0"),)),
                      edge_fields=dict(edge_fields=(("other", "integer"),)),
                      endpoint=dict(edges=(("urn:e", "urn:b", "urn:p"),)), duplicate=dict(edges=grant.edges*2))
        b.policy.resolve.return_value = replace(grant, **change[fault])
    b.post("graph/read", b.query, 409 if fault in ("leak", "digest", "model") else 403)
    if fault not in ("withdraw", "leak"):
        b.reader.read.assert_not_called()


@pytest.mark.parametrize("version", [(("batch", "old"),), (("other", "B"),), (("batch", "old"), ("batch", "B"))])
def test_grant_must_pin_the_resource_batch_before_read(ledger, version):
    ledger.policy.resolve.return_value = replace(ledger.grant, version=version)
    with pytest.raises(C1Error, match="GRAPH_VERSION_MISMATCH"):
        ledger.port.read(ledger.evidence, ledger.query)
    ledger.reader.read.assert_not_called()


def test_authorized_start_with_no_neighbors_is_complete(ledger):
    ledger.policy.resolve.return_value = replace(ledger.grant, nodes=ledger.grant.nodes[:1], edges=())
    result = ledger.port.read(ledger.evidence, replace(ledger.query, nodes=1, edges=0))
    assert result["complete"] and not result["edges"] and [n["iri"] for n in result["nodes"]] == ["urn:A"]
