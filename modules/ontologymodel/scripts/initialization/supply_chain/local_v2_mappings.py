"""Bind the verified T04 v2 projection and relations to C1 and publish via A5."""
import argparse

from cognitive_platform.c1_workbench import C1Workbench, C1WorkbenchDependencies
from cognitive_platform.domains.c_resources.c1_inputs import CatalogQuery, Selection
from cognitive_platform.domains.a_assets import a5_mysql
from cognitive_platform.domains.a_assets.a5_model import Anchor, Candidate, Resource, candidate_digest
from cognitive_platform.domains.a_assets.a5_service import A5Service, C1StructureReader
from cognitive_platform.domains.c_resources import c1_mysql
from cognitive_platform.domains.c_resources.c1_model import DataSource
from cognitive_platform.domains.c_resources.c1_service import C1Service
from cognitive_platform.domains.c_resources.c1_structure import MySQLRelationReader
from cognitive_platform.shared.errors import AuthorizationDenied

from . import initialize as init, local_02_metrics as mg, local_v2_graph, v2
from .business_data.extension import SCHEMA
from .local_02_accounts import PORT
from .local_02_dev import Connections, optional
from .local_v2_assets import LocalHost, STORE, DIGEST
from .mappings.catalog import candidate
from .mappings.foundation import graph_details, graph_inventory
from .metadata.calls import c1_graph, c1_relational
from .validation.checks import require


def release(write, *, runtime_host=None):
    files, manifest, _, graph, mappings, _ = v2.compile_package()
    require(init.compare_output(v2.OUTPUT, files), "Package changed")
    host = runtime_host or LocalHost(write)
    host.model()
    require(hasattr(host, "effective"), "Missing effective model")
    if runtime_host is None:
        local_v2_graph.verify(graph)
    facts = manifest["facts"]

    class Readers(Connections):
        domains = {"p2_" + k + "_ro": (manifest["schemas"][role], dict.fromkeys(facts, ("SELECT",)))
                   for k, role in (("erp", "source"), ("facts", "facts"))}

    readers = mg.readonly_channels(host, write, Readers, "p2-", directory=STORE)

    def connect(source, db):
        role = source.credential_ref.removeprefix("T04R1.").lower()
        if (role not in Readers.domains or Readers.domains[role][0] != db or
                (source.host, source.port, source.credential_ref) != (mg.HOST, PORT, "T04R1." + role.upper())):
            raise AuthorizationDenied()
        return readers(role)

    return bind(host, write, graph, manifest, mappings, connect, readers, runtime_host)


def bind(host, write, graph, manifest, mappings, connect, readers, runtime_host=None,
         *, fresh_port=None):
    e, facts = host.evidence, manifest["facts"]
    providers = dict(identity_provider=host, policy_provider=host)
    service = C1Service(c1_mysql.MySQLRepository(lambda: host.connect("c1")),
                        relation_reader=MySQLRelationReader(connect), **providers)
    sources = {"erp": "t04-p2-erp", "facts": "t04-p2-facts", "graph": "t04-manufacturing-neo4j"}
    lineage = "t04-erp-graph-inputs"
    catalog = init.load("package_v2/metadata/resources.json")["resources"]
    ids = {r["key"]: ("t04-" + r["key"].replace(".", "-").replace("_", "-")
                      if r["type"] == "RELATIONAL" else "t04-supply-chain-graph") for r in catalog}
    source_ids = [*sources.values(), lineage, *("t04-" + k + "-" + code for k in ("erp", "facts")
                                               for code in ("mysql", "stock-source", "result-source"))]
    scope = ["c1/source/" + s for s in source_ids] + ["c1/resource/" + i for i in ids.values()]
    for action in ("read", "register", "update") if write else ("read",):
        host.allow("c1." + action, "c1.metadata", *scope)
    if fresh_port:
        for src in (DataSource(lineage,"MYSQL","P2 图投影来源",mg.HOST,fresh_port,"P2.ERP_GRAPH_INPUTS_RO"),
                    DataSource(sources["graph"],"NEO4J","P2 图投影目录","graph.invalid",7687,"P2.GRAPH_RO")):
            service.register_source(e,src)
    for k in ("erp", "facts"):
        src = DataSource(sources[k], "MYSQL", "供应链演示 · " + ("业务源" if k == "erp" else "平台事实"),
                         mg.HOST, fresh_port or PORT, "T04R1.P2_" + k.upper() + "_RO")
        if write and optional(lambda: service.get_source(e, src.source_id)) is None:
            service.register_source(e, src)
        real = service.get_source(e, src.source_id)
        require(real["enabled"] and real["revision"] == 1 and real["credential_ref"] == src.credential_ref,
                "Unexpected source")
    references = {}
    for r in catalog:
        key, mode = r["key"], r["source"]
        if runtime_host and mode != "facts":
            continue
        rid = ids[key]
        sid = lineage if mode == "erp" and r["table"] not in facts else sources[mode]
        links = {origin: (ids[origin], manifest["batch"]) for origin in r["origins"]}
        related = tuple(a for a, _ in links.values())

        def read():
            return service.get_resource(e, rid, source_ids=tuple(source_ids), related_ids=related)

        old = optional(read)
        if sid == lineage:
            if fresh_port and not old:
                service.register_resource(e, c1_relational(r, resource_id=rid, source_id=sid, origins=links),
                                          source_revision=1)
                old = read()
            require(old and old["source_id"] == lineage and old["location"]["object_name"] == r["table"],
                    "Missing lineage")
        else:
            fields = dict(resource_id=rid, source_id=sid, origins=links)
            if mode == "graph":
                obj = c1_graph(r, resource_id=rid, source_id=sid, batch=manifest["batch"], database="neo4j",
                               origins={key: ids[key] for key in r["origins"]})
            else:
                obj = c1_relational(r, **fields)
            target = sorted(links.values())
            if old and mode != "graph":
                require(old["location"]["object_name"] == r["table"] and old["location"]["database"] == r["schema"],
                        "Location conflict")
            if old and mode == "graph":
                require(old["location"]["subgraph"] == r["scope"] and old["location"]["database"] == "neo4j"
                        and old["location"]["load_batch_id"] in ("t04-sc-20260601-v1", manifest["batch"]),
                        "Graph conflict")
            if write and not old:
                service.register_resource(e, obj, source_revision=1)
            elif write and old and (old["source_id"] != sid or
                                    any(o["batch_id"] != manifest["batch"] for o in old["origins"])):
                require(old["revision"] == 1 and sorted(o["resource_id"] for o in old["origins"]) == sorted(related),
                        "Unexpected binding")
                service.update_resource(e, obj, expected_revision=1, source_revision=1)
            row = read()
            require(row["source_id"] == sid and target == sorted((o["resource_id"], o["batch_id"])
                    for o in row["origins"]), "Binding mismatch")
            references[key] = Resource(source_id=sid, source_revision=1, resource_id=rid, revision=row["revision"])
            host.allow("c1.structure.read", "c1.metadata", "c1/source/" + sid, "c1/resource/" + rid,
                       f"c1/source/{sid}/revision/1", f"c1/resource/{rid}/revision/{row['revision']}")
    if runtime_host:
        for ref in references.values():
            host.allow("c1.physical", "c1.metadata", "tenant/supply-chain", "c1/source/" + ref.source_id,
                       "c1/resource/" + ref.resource_id, f"c1/source/{ref.source_id}/revision/1",
                       f"c1/resource/{ref.resource_id}/revision/{ref.revision}")
        deps = C1WorkbenchDependencies(lambda _: "supply-chain", host.trace.append, lambda *_: (),
                                       MySQLRelationReader(connect))
        editor = C1Workbench(deps, service, **providers)
        a5 = A5Service(a5_mysql.MySQLRepository(lambda: host.connect("a5")), b1=host.b1, c1=service,
                       structure=C1StructureReader(service, selection_scope=editor.selection_scope),
                       publication_version=host.effective.resolve, **providers)
        for group, spec in mappings.items():
            if spec["kind"] == "RELATIONAL":
                for action in ("read", "derive"):
                    host.allow("a5." + action, "a5.mapping", "a5/mapping/t04-p2-" + group,
                               *("c1/resource/" + ids["facts." + name] for name in spec["tables"]))
        return service, editor, a5, readers, deps
    print("verified C1 resources", len(catalog), flush=True)
    graph_ref = references["graph.supply-chain"]
    shape = graph_inventory(graph, graph_ref, tables=SCHEMA)

    def graph_structure(proof, key):
        if (not host.authenticate(proof) or key.resource_id != graph_ref.resource_id or
                key.resource_revision != graph_ref.revision or key.source_id != graph_ref.source_id
                or key.source_revision != graph_ref.source_revision):
            raise AuthorizationDenied()
        return shape

    visible = {"sources": {lineage, *sources.values()}, "resources": set(ids.values())}

    def catalog_ids(token, section):
        return sorted(visible[section]) if host.authenticate(token) else ()

    host.allow("c1.catalog", "c1.metadata", "tenant/supply-chain", "c1/sources", "c1/resources")
    deps = C1WorkbenchDependencies(lambda _: "supply-chain", host.trace.append, catalog_ids,
                                   MySQLRelationReader(connect), graph_manifest=graph_structure)
    editor = C1Workbench(deps, service, **providers)
    for section, expected in visible.items():
        rows = editor.catalog(e, CatalogQuery(section=section, limit=100))
        field = "source_id" if section == "sources" else "resource_id"
        require(rows["total"] == len(expected) and {r[field] for r in rows["items"]} == expected
                and all(r.get("enabled", True) for r in rows["items"]), "Incomplete C1 catalog")
        print("C1 workbench", section, rows["total"], flush=True)
    for ref in references.values():
        for action in (("physical", "graph.manifest") if ref == graph_ref else ("physical",)):
            host.allow("c1." + action, "c1.metadata", "tenant/supply-chain", "c1/source/" + ref.source_id,
                       "c1/resource/" + ref.resource_id, f"c1/source/{ref.source_id}/revision/1",
                       f"c1/resource/{ref.resource_id}/revision/{ref.revision}")
    inventory = editor.structure(e, Selection(source_id=graph_ref.source_id, source_revision=1,
                                             resource_id=graph_ref.resource_id, resource_revision=graph_ref.revision))

    a5 = A5Service(a5_mysql.MySQLRepository(lambda: host.connect("a5")), b1=host.b1, c1=service,
                   structure=C1StructureReader(service, selection_scope=editor.selection_scope),
                   graph_structure=editor.structure, publication_version=host.effective.resolve, **providers)
    anchor = Anchor(**manifest["ontology"], digest=DIGEST)
    approved = {}
    for group, spec in mappings.items():
        if spec["kind"] == "RELATIONAL":
            refs = {table: references["facts." + table] for table in spec["tables"]}
            approved["t04-p2-" + group] = candidate(spec["purpose"], spec, anchor, refs)
    for detail in graph_details(mappings, inventory, schema=SCHEMA):
        name = "-".join((detail.start.label, detail.relationship, detail.end.label))
        mid = "t04-p2-g-" + mg.fingerprint(name)[:16]
        approved[mid] = Candidate(name=name, kind="PROPERTY_GRAPH", b1=anchor, resources=(graph_ref,), graph=detail)
    require(len(approved) == 31, "Unexpected mapping count")
    for mid, value in approved.items():
        scopes = ["a5/mapping/" + mid, *("c1/resource/" + ref.resource_id for ref in value.resources)]
        for action in ("read", "validate", "create", "publish") if write else ("read", "validate"):
            host.allow("a5." + action, "a5.mapping", *scopes)
        issues = a5.validate(e, mid, value)
        require(not issues, f"{mid} invalid: {issues[:2]}")
    print("A5 validation", len(approved), flush=True)
    for mid, value in approved.items():
        snapshot = optional(lambda: a5.get(e, mid, check_structure=True))
        if write and snapshot is None:
            snapshot = a5.create(e, mid, value)
        require(snapshot and snapshot.revision == 1 and snapshot.candidate == value, "Unexpected A5 snapshot")
        if write and not a5.get_formal_revision(e, mid):
            a5.publish(e, mid, 1, expected_generation=0, expected_candidate_digest=candidate_digest(value),
                       expected_asset_id=host.model_asset)
        formal = a5.get_formal_revision(e, mid)
        require(formal and formal.generation == 1 and formal.revision == 1 and formal.status == "PUBLISHED",
                "Publication mismatch")
    print("A5 PUBLISHED", len(approved))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("publish", "verify"))
    release(parser.parse_args().command == "publish")
