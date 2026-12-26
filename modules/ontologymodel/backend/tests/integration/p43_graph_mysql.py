"""Explicit local SC-03 exercise. Existing read-only graph slice, independent A5 test mapping."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
import re
from secrets import token_hex
from types import SimpleNamespace

from fastapi.testclient import TestClient

from cognitive_platform.a5_publish_enable import PublicationConfirmations, PublishIntent, PublishRequest
from cognitive_platform.abc_provider import AbcConnections, build_abc_providers
from cognitive_platform.c1_workbench import C1WorkbenchDependencies
from cognitive_platform.composition import TrustedHttpRuntime, compose_api
from cognitive_platform.domains.c_resources.c1_inputs import GraphManifest
from cognitive_platform.domains.c_resources.c1_structure import MySQLRelationReader
from cognitive_platform.graph_workbench import GraphDependencies
from cognitive_platform.mapping_workbench import MappingDependencies
from cognitive_platform.shared.errors import AuthorizationDenied
from scripts.initialization.supply_chain import local_02_activation as ac, local_02_graph as gl, local_02_runtime as rt


def unused(*_):
    raise AuthorizationDenied()


def exercise(run, phase, auth, verifier, readonly, mappings, grant, graph, data, live):
    if not __debug__ or not re.fullmatch("p43-test-[0-9a-f]{8}", run) or phase not in ("check", "run", "verify", "stop"):
        raise ValueError("Expected an independent graph test and enabled assertions")
    target = run + "-graph"
    evidence = auth.evidence
    context = auth.authenticate(evidence)
    assert context and live() and grant.key.mapping_id == gl.ap3.GRAPH_TARGET
    key = replace(grant.key, mapping_id=target)
    base = dict(source_id=key.source_id, source_revision=key.source_revision, resource_id=key.resource_id,
                resource_revision=key.revision)
    auth.allow("b1.read", "b1.model", ac.VERSION.model.scope())
    auth.allow("b1.read", "b1.version", ac.VERSION.scope())
    auth.allow("a1.read", "a1.binding", ac.REF.scope())
    auth.allow("a123.read", "a123.asset", ac.SCOPE)
    auth.allow("a6.read", "a6.lifecycle", ac.SCOPE)
    resource = "c1/resource/" + key.resource_id
    source = "c1/source/" + key.source_id
    for action in ("read", "physical", "graph.manifest"):
        auth.allow("c1." + action, "c1.metadata", "tenant/" + run, source, resource, source + "/revision/1",
                   resource + "/revision/1")
    for action in ("read", "inspect"):
        auth.allow("c1.graph." + action, "c1.graph", source, resource, source + "/revision/1",
                   resource + "/revision/1", "a5/mapping/" + target + "/1/1")
    auth.allow("a5.catalog", "a5.mapping", "tenant/" + run)
    auth.allow("a5.read", "a5.mapping", "a5/mapping/" + grant.key.mapping_id, resource)
    for action in ("read", "create", "validate", "publish", "revoke"):
        auth.allow("a5." + action, "a5.mapping", "a5/mapping/" + target, resource)

    tables = data["mappings/catalog"]["product-structure"]["tables"]
    labels = {t["label"]: t for t in tables.values()}
    left, right = grant.nodes[0][1], grant.nodes[1][1]
    fields = []
    for label, name, datatype in grant.fields:
        prop, = (p for p in labels[label]["properties"] if p["property"] == name)
        fields.append(dict(owner="START" if label == left else "END", name=name, datatype=datatype, iri=prop["iri"]))
    nodes = [dict(label=label, keys=[labels[label]["key"]], properties=[n for l, n, _ in grant.fields if l == label])
             for label in (left, right)]
    manifest = GraphManifest(**base, load_batch_id=graph["batch"], nodes=nodes, edges=[
        dict(start=left, end=right, relationship=grant.relationship, properties=[])])
    intents, events = {}, []
    approved = None

    def resolve(token, requested):
        if token is not evidence or requested != key or not live() or not approved:
            raise AuthorizationDenied()
        return replace(grant, key=key, mapping_digest=approved, evidence_ref=run)

    blocked = SimpleNamespace(resolve=unused, resource=unused, read=unused, record=unused, load=unused,
                              asset_ids=unused)
    deps = C1WorkbenchDependencies(lambda _: run, events.append, lambda *_: (), MySQLRelationReader(unused),
                                   graph_manifest=lambda *_: manifest if live() else None)
    providers = build_abc_providers(
        connections=AbcConnections(lambda: readonly("a123"), unused, lambda: mappings("a5"), lambda: readonly("a6"),
                                   lambda: readonly("b1"), lambda: readonly("c1"), unused),
        identity_provider=auth, policy_provider=auth, reviewer_verifier=verifier, discovery_scope=blocked,
        structure_reader=blocked, resource_readiness=blocked, deployment_resolver=blocked,
        confirmation_authority=PublicationConfirmations(auth), scope_authority=blocked, audit_port=blocked,
        c2_limits=rt.LIMITS, resource_workbench=deps,
        mapping_workbench=MappingDependencies(lambda _: (target,), SimpleNamespace(
            resolve=lambda token, ref: intents.get(ref) if token is evidence else None), blocked),
        graph_workbench=GraphDependencies(SimpleNamespace(resolve=resolve), gl.ContainerReader()))
    session = token_hex(24)
    app = compose_api(providers, TrustedHttpRuntime(lambda _: None, lambda token: evidence if token == session else None))
    with TestClient(app) as client:
        def post(route, body, status=200):
            path = "/api/c1/workbench/resources/structure" if route == "structure" else "/api/a5/workbench/" + route
            response = client.post(path, headers={"Authorization": "Bearer " + session}, json=body)
            result = response.json()
            assert response.status_code == status, (route, response.status_code, result.get("error"))
            return result

        def stop():
            return post("revoke", dict(mapping_id=target, expected_generation=1, kind="PROPERTY_GRAPH"))

        if phase == "stop":
            return stop()
        if phase == "verify":
            row = post("read", dict(mapping_id=target))
            assert row["formal"]["status"] == "REVOKED" and row["formal"]["generation"] == 2
            return row["formal"]
        legacy = post("read", dict(mapping_id=grant.key.mapping_id))
        assert legacy["formal"]["status"] == "PUBLISHED" and "graph" not in legacy["candidate"]
        inventory = post("structure", base)
        selection = {key.resource_id: inventory["digest"]}
        detail = dict(start=nodes[0] | dict(iri=labels[left]["iri"]), end=nodes[1] | dict(iri=labels[right]["iri"]),
                      manifest_digest=inventory["digest"], load_batch_id=graph["batch"], predicate=grant.predicate,
                      relationship=grant.relationship, direction="OUT", fields=fields)
        for endpoint in ("start", "end"):
            detail[endpoint].pop("properties")
        candidate = dict(kind="PROPERTY_GRAPH", name=target, resources=legacy["candidate"]["resources"],
                         b1=legacy["candidate"]["b1"], graph=detail)
        form = dict(mapping_id=target, candidate=candidate, selections=selection)
        check = post("check", form)
        assert check["valid"], check["issues"]
        assert not post("catalog", dict(kind="PROPERTY_GRAPH"))["items"]
        if phase == "check":
            return dict(valid=True, fields=len(fields), legacy=legacy["mapping_digest"])
        saved = post("save", form)
        approved = check["mapping_digest"]
        assert saved["mapping_digest"] == approved and saved["revision"] == 1
        version = dict(key=dict(asset_id=ac.ASSET, mapping_id=target), revision=1, mapping_digest=approved)
        assert post("verify", version | dict(selections=selection))["expected_generation"] == 0
        intent = PublishRequest(**version, operation_id=token_hex(16), expected_generation=0, action="PUBLISH_GRAPH",
                                expires_at=datetime.now(UTC) + timedelta(minutes=3))
        consent = token_hex(20)
        intents[consent] = PublishIntent(intent, context)
        body = dict(intent=intent.model_dump(mode="json"), consent=consent, selections=selection)
        query = dict(**base, mapping_id=target, revision=1, generation=1, start=grant.nodes[0][0],
                     predicate=grant.predicate, direction="OUT", depth=1)
        try:
            state = post("execute", body)
            assert state["finished"] and state["status"] == "PUBLISHED" and state["pointer"] is None, state["failure_code"]
            assert post("execute", body)["formal"] == state["formal"]
            assert post("operation", dict(operation_id=intent.operation_id))["formal"] == state["formal"]
            shape = post("graph/inspect", query)
            rows = post("graph/read", query)
            assert shape["proof"] == rows["proof"] and len(rows["nodes"]) == 3 and len(rows["edges"]) == 2
            expected = {n["iri"]: n["properties"] for n in graph["nodes"]}
            for node in rows["nodes"]:
                assert all(expected[node["iri"]][name] == value for name, value in node["properties"].items())
            reverse = post("graph/read", query | dict(start=grant.nodes[1][0], direction="IN"))
            assert len(reverse["edges"]) == 1 and reverse["edges"][0]["start"] == query["start"]
            post("graph/read", query | dict(start="urn:denied"), 403)
            post("graph/read", query | dict(depth=2), 429)
            post("graph/read", query | dict(generation=2), 403)
        finally:
            release = post("read", dict(mapping_id=target))["formal"]
            if release and release["status"] == "PUBLISHED":
                assert stop()["formal"]["status"] == "REVOKED"
        post("graph/read", query, 409)
        return dict(operation=intent.operation_id, nodes=[n["key"] for n in rows["nodes"]], edges=len(rows["edges"]),
                    reverse=len(reverse["edges"]), events=len(events), revoked=True)
