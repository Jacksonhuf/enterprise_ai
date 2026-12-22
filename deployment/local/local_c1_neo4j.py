"""Opt-in local harness composition for exactly one approved supply-chain graph."""

import argparse
from contextlib import contextmanager
from dataclasses import replace
from datetime import UTC, datetime
import os
from pathlib import Path
import re

from neo4j import GraphDatabase, READ_ACCESS

from cognitive_platform import weknora_preprod_host as base
from cognitive_platform.c1_http import C1GraphHttpBinding, C1GraphTarget
from cognitive_platform.domains.a_assets.a4_model import A4Error, ContextLevel, View
from cognitive_platform.domains.c_resources.c1_graph_access import C1GraphAccess
from cognitive_platform.domains.c_resources.c1_model import C1Error
from cognitive_platform.domains.c_resources.c1_service import C1Service, _DelegatedIdentity
from cognitive_platform.domains.g_governance.access_control import AccessControl, AccessRequest, Grant
from cognitive_platform.shared.errors import AuthorizationDenied
from cognitive_platform.shared.security_context import CallMode, Principal, PrincipalKind
from scripts.initialization.supply_chain import local_02_graph as reference

ASSET = "f5406c9bee6d430992be8ec0c8c88972"
USER = Principal(PrincipalKind.USER, "42/demo-user")
APP = Principal(PrincipalKind.APPLICATION, "42/cognara-c1-neo4j-local")
ASSET_SCOPE = AccessRequest("a4.context.summary", "a4.asset", frozenset({f"a1/asset/{ASSET}"}))


def published_apps(environment, primary=None, additional=None, *, shared=None):
    """Resolve the dedicated app and optional pilot and shared demo apps in test."""
    ids = [app_id for app_id in (primary, additional, shared) if app_id is not None]
    if not ids:
        return frozenset()
    if (environment != "test" or primary is None
            or any(re.fullmatch(r"app_[0-9a-f]{24}", app_id) is None for app_id in ids)
            or len(set(ids)) != len(ids)):
        raise ValueError("Local C1 fixture requires test, a primary app ID, and distinct exact app IDs")
    return frozenset(Principal(PrincipalKind.APPLICATION, f"42/{app_id}") for app_id in ids)


def fixture():
    _, projection, _, _, data = reference.inputs()
    grant, expected = reference.selection(projection, dict(
        relation="has_line_alternative", keys=["BL-02", "ALT-01", "ALT-02"],
        directions=["OUT", "IN"], depth=1, bytes=8192, seconds=15,
    ), data)
    # A distinct local graph registration; the slice comes from the versioned projection.
    key = replace(grant.key, source_id="local-c1-neo4j", resource_id="local-c1-bl02-alternatives")
    return replace(grant, key=key, evidence_ref=f"local/a4/{ASSET}",
                   expires=datetime.max.replace(tzinfo=UTC)), expected


class ExactPolicy:
    def __init__(self, grant, identity, apps=frozenset({APP})):
        self._grant = grant
        self._identity = identity
        self._apps = apps
        key = grant.key
        source, resource = f"c1/source/{key.source_id}", f"c1/resource/{key.resource_id}"
        self._metadata = frozenset({source, resource})
        self._graph = self._metadata | {
            f"{source}/revision/{key.source_revision}", f"{resource}/revision/{key.revision}",
            f"a5/mapping/{key.mapping_id}/{key.mapping_revision}/{key.generation}",
        }

    def permits_pair(self, evidence):
        context = self._identity.authenticate(evidence)
        return (context is not None and context.mode is CallMode.DELEGATED
                 and context.user == USER and context.client in self._apps)

    def grant(self, principal, request):
        if principal != USER and principal not in self._apps:
            return None
        target = request.action, request.resource
        if request == ASSET_SCOPE or (
            (target == ("c1.graph.read", "c1.graph") and request.scope == self._graph)
            or (target == ("c1.read", "c1.metadata") and request.scope <= self._metadata)
        ):
            return Grant(principal, *target, request.scope)
        return None

    def resolve(self, evidence, key):
        if key != self._grant.key or not self.permits_pair(evidence):
            raise AuthorizationDenied()
        return self._grant


class FixtureCatalog:
    """Read-only local registration for the exact C1 source and resource."""

    def __init__(self, grant, port):
        self.key = grant.key
        self.source = dict(source_id=self.key.source_id, kind="NEO4J", host="127.0.0.1", port=port,
                           credential_ref="C1_LOCAL_NEO4J_PASSWORD_FILE", revision=self.key.source_revision)
        self.resource = dict(resource_id=self.key.resource_id, source_id=self.key.source_id,
                             kind="GRAPH", revision=self.key.revision, document_id=None,
                             location=dict(database="neo4j", subgraph="T04SupplyChain",
                                           load_batch_id=dict(grant.version)["batch"]))

    @contextmanager
    def transaction(self, readonly=False):
        if not readonly:
            raise AuthorizationDenied()
        yield self

    def list_sources(self, keys, query):
        return [dict(self.source)] if keys == (self.key.source_id,) and query is None else []

    def list_resources(self, keys, sources, **filters):
        if keys == (self.key.resource_id,) and sources == (self.key.source_id,):
            return [dict(self.resource, location=dict(self.resource["location"]))]
        return []

    def list_origins(self, keys, visible):
        return []


NODE_QUERY = """
UNWIND $nodes AS spec
MATCH (n:T04SupplyChain {iri: spec[0]})
RETURN n.iri AS iri, labels(n) AS labels, n[spec[2]] AS key,
       [f IN $fields WHERE f[0] = spec[1] | [f[1], n[f[1]]]] AS fields,
       [k IN $meta | n[k]] AS version
LIMIT $cap
"""
EDGE_QUERY = """
MATCH (a:T04SupplyChain)-[r:has_line_alternative]->(b:T04SupplyChain)
WHERE a.iri IN $ids AND b.iri IN $ids
RETURN r.iri AS iri, a.iri AS start, b.iri AS end, type(r) AS kind,
       [k IN $meta | r[k]] AS version
LIMIT $cap
"""


class BoltReader:
    def __init__(self, catalog, password_file):
        self._catalog = catalog
        self._password_file = password_file
        self._uri = f"bolt://127.0.0.1:{catalog.source['port']}"

    def driver(self, timeout, *, admin_file=None):
        with (admin_file or self._password_file).open() as stream:
            info = os.fstat(stream.fileno())
            if info.st_mode & 0o077:
                raise RuntimeError("Neo4j password file must not be accessible to other users")
            password = stream.read().strip()
        username = "neo4j" if admin_file else "c1_local_reader"
        return GraphDatabase.driver(self._uri, auth=(username, password), connection_timeout=timeout,
                                    connection_acquisition_timeout=timeout)

    def read(self, source, location, grant, *, structure, timeout):
        if (source != self._catalog.source or location != self._catalog.resource["location"]
                or grant.relationship != "has_line_alternative" or structure):
            raise C1Error("GRAPH_VERSION_MISMATCH")
        meta = list(dict(grant.version))
        with self.driver(timeout) as driver, driver.session(database="neo4j", default_access_mode=READ_ACCESS) as session:
            with session.begin_transaction(timeout=timeout) as tx:
                nodes = list(tx.run(NODE_QUERY, nodes=grant.nodes, fields=grant.fields,
                                    meta=meta, cap=len(grant.nodes) + 1))
                edges = list(tx.run(EDGE_QUERY, ids=[n[0] for n in grant.nodes],
                                    meta=meta, cap=len(grant.edges) + 1))
        keys = {iri: key for iri, _, key, _ in grant.nodes}
        return (
            [(n["iri"], n["labels"], {keys[n["iri"]]: n["key"], **dict(n["fields"])},
              dict(zip(meta, n["version"], strict=True))) for n in nodes],
            [(r["iri"], r["start"], r["end"], r["kind"], dict(zip(meta, r["version"], strict=True))) for r in edges],
        )


def runtime(grant):
    port = int(os.environ.get("C1_LOCAL_NEO4J_PORT", "17687"))
    if not 1024 <= port <= 65535:
        raise ValueError("Invalid local Bolt port")
    password_file = Path(os.environ["C1_LOCAL_NEO4J_PASSWORD_FILE"])
    if not password_file.is_absolute():
        raise ValueError("Absolute Neo4j password file path required")
    catalog = FixtureCatalog(grant, port)
    return catalog, BoltReader(catalog, password_file)


class FixtureContext:
    """Local A4 context for a statically reviewed graph, not a C2 config."""

    def __init__(self, upstream, policy, grant):
        self._upstream = upstream
        self._policy = policy
        self._grant = grant

    def discover(self, *args, **kwargs):
        return self._upstream.discover(*args, **kwargs)

    def get_context_bundle(self, *args, **kwargs):
        return self._upstream.get_context_bundle(*args, **kwargs)

    def get_context(self, evidence, asset_id, *, level=ContextLevel.SUMMARY,
                    view=View.CONSUMER, exact=None):
        if asset_id != ASSET:
            return self._upstream.get_context(evidence, asset_id, level=level, view=view, exact=exact)
        if view != View.CONSUMER or exact is not None or not self._policy.permits_pair(evidence):
            raise A4Error("NOT_FOUND")
        key = self._grant.key
        version = dict(self._grant.version)
        result = {
            "level": level.value,
            "asset": {
                "asset_id": ASSET, "status": "EFFECTIVE", "kind": "B1_MODEL",
                "name": "T04 BL-02 alternatives (local C1 graph)",
                "version": {"package_version": version["model_version"],
                            "activation_revision": key.generation},
            },
        }
        if level != ContextLevel.SUMMARY:
            result["professional"] = {
                "package_digest": version["projection_sha256"],
                "predicate": self._grant.predicate,
                "max_depth": self._grant.depth,
            }
        if level == ContextLevel.EXECUTION_CONTEXT:
            result["execution"] = {"status": "COMPATIBLE", "capability_type": "GRAPH_QUERY"}
        return result


def build_bindings(settings):
    apps = published_apps(settings.environment, os.environ.get("C1_LOCAL_PUBLISHED_APP_ID"),
                          os.environ.get("C1_LOCAL_PILOT_APP_ID"),
                          shared=os.environ.get("C1_LOCAL_SHARED_APP_ID"))
    bindings = base.build_bindings(settings)
    identity = base.WeKnoraAuthority(base.WeKnoraPreprodConfig.from_environment(settings))
    grant, _ = fixture()
    catalog, reader = runtime(grant)
    policy = ExactPolicy(grant, identity, apps or frozenset({APP}))
    guard = AccessControl(_DelegatedIdentity(identity), policy)
    c1 = C1Service(catalog, identity_provider=identity, policy_provider=policy)
    access = C1GraphAccess(c1, identity_provider=identity, policy_provider=policy, policy=policy, reader=reader)

    def authorize(evidence, request):
        if request == ASSET_SCOPE:
            if not policy.permits_pair(evidence):
                raise AuthorizationDenied()
            return guard.authorize(evidence, request)
        return bindings.providers.authorize(evidence, request)

    def resolve(evidence, asset):
        if asset != ASSET or not policy.permits_pair(evidence):
            return None
        return C1GraphTarget(grant.key, len(grant.nodes), len(grant.edges), grant.response_bytes, grant.timeout)

    a4 = FixtureContext(bindings.providers.a4, policy, grant) if apps else bindings.providers.a4
    return replace(bindings, providers=replace(bindings.providers, authorize=authorize, a4=a4),
                   c1_graph=C1GraphHttpBinding(access, resolve))


def seed():
    grant, expected = fixture()
    _, reader = runtime(grant)
    version = dict(grant.version)
    nodes = [dict(iri=iri, label=label, props={**expected[iri], **version}) for iri, label, _, _ in grant.nodes]
    edges = [dict(iri=iri, start=start, end=end) for iri, start, end in grant.edges]
    admin_file = Path(os.environ["C1_LOCAL_NEO4J_ADMIN_PASSWORD_FILE"])
    with reader.driver(15, admin_file=admin_file) as driver:
        with driver.session(database="system") as system:
            system.run("CREATE USER c1_local_reader IF NOT EXISTS SET PASSWORD $password CHANGE NOT REQUIRED",
                       password=reader._password_file.read_text().strip()).consume()
        with driver.session(database="neo4j") as session, session.begin_transaction(timeout=15) as tx:
            tx.run("""UNWIND $rows AS row
                MERGE (n:T04SupplyChain {iri: row.iri}) SET n:$(row.label), n += row.props""", rows=nodes).consume()
            tx.run("""UNWIND $rows AS row
                MATCH (a:T04SupplyChain {iri: row.start}), (b:T04SupplyChain {iri: row.end})
                MERGE (a)-[r:has_line_alternative {iri: row.iri}]->(b) SET r += $version""",
                   rows=edges, version=version).consume()


def verify():
    from cognitive_platform.domains.c_resources.c1_graph_access import _slice

    grant, expected = fixture()
    catalog, reader = runtime(grant)
    with reader.driver(5) as driver, driver.session(database="system", default_access_mode=READ_ACCESS) as session:
        row = session.run("SHOW DATABASE neo4j YIELD access RETURN access").single(strict=True)
        if row["access"] != "read-only":
            raise RuntimeError("Dedicated Neo4j database must be read-only")
    raw = reader.read(catalog.source, catalog.resource["location"], grant, structure=False, timeout=10)
    nodes, edges = _slice(grant, raw, False)
    if any(val != expected[iri][key] for iri, node in nodes.items() for key, val in node["properties"].items()):
        raise RuntimeError("Neo4j fixture properties differ from the approved projection")
    print(f"Read-only Neo4j fixture verified: {len(nodes)} nodes, {len(edges)} edges")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("seed", "describe", "verify"))
    operation = parser.parse_args().operation
    if operation == "seed":
        seed()
    elif operation == "verify":
        verify()
    else:
        grant, _ = fixture()
        print(f"asset={ASSET} app={APP.subject} predicate={grant.predicate}")
        for iri, _, _, key in grant.nodes:
            print(f"{key}={iri}")
