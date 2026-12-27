"""Explicit local SC-03 graph inventory and narrowly authorized C1/A5 composition."""

import argparse
from dataclasses import asdict
from datetime import datetime, timedelta
import json
from uuid import uuid4

from cognitive_platform.domains.c_resources.c1_model import DataSource
from cognitive_platform.domains.c_resources.c1_service import C1Service
from cognitive_platform.domains.c_resources.c1_structure import MySQLRelationReader
from cognitive_platform.domains.c_resources import c1_mysql
from cognitive_platform.domains.g_governance.access_control import AccessControl, AccessRequest

from . import local_02_daily as daily, local_02_mapping as ap3
from .graph_data.projection import LABELS, project
from .initialize import ROOT, digest, load
from .local_02_accounts import HOST, PORT, STORE, account, admin
from .local_02_activation import check_serial, fingerprint, now, persist, read_record, sealed_bytes
from .local_02_dev import Connections, native_structure, verify_connection
from .metadata.calls import c1_graph, c1_relational, matches_initial_source, matches_location
from .validation.checks import require
from .validation.local_verify import TABLES, build_rows, read_new_rows


SOURCE = "t04-erp-graph-inputs"
GRAPH = "t04-manufacturing-neo4j"
RESOURCE = "t04-supply-chain-graph"
DATABASE = "neo4j"
DOMAIN = "lineage_ro"
USER = account(DOMAIN)
LOGIN = STORE / "05f-lineage.dpapi"
WITHDRAWN = STORE / "05f-graph.revoked"
APPROVAL = ap3.GRAPH_APPROVAL
SCHEMA = "ontology_demo_database"
PROJECTION = "9f23b5ce7a402abd381de31f0b930af51aac341ed826f9cb7ac05b3b543cac65"


def inputs():
    manifest = load("package/manifest.json")
    data = {}
    for key in ("metadata/resources", "graph_data/projection", "mappings/catalog",
                "scenarios/scenarios", "scenarios/independent-oracle"):
        path = key + ".json"
        require(digest((ROOT / "package" / path).read_bytes()) == manifest["files"][path], "Offline package drift")
        data[key] = load("package/" + path)
    graph = data["graph_data/projection"]
    records = {r["key"]: r for r in data["metadata/resources"]["resources"]}
    declaration = records["graph.supply-chain"]
    names = tuple(records[k]["table"] for k in declaration["origins"])
    require(len(names) == len(set(names)) == 17 and set(names) == set(LABELS)
            and all(records["erp." + n]["schema"] == SCHEMA for n in names)
            and manifest["graph"]["container"] == "manufacturing-neo4j" and declaration["scope"] == "T04SupplyChain"
            and graph["projection_sha256"] == PROJECTION and graph["batch"] == manifest["observation"]["batch"]
            and graph["model_version"] == "1.2.0", "Graph scope differs")
    scenario = data["scenarios/scenarios"]["SC-03"]
    require((scenario["line"], scenario["alternative"]) == ("BL-02", "ALT-01"), "Different scenario")
    return manifest, graph, records, names, data


def resource_id(name):
    return "t04-erp-" + name.replace("_", "-")


class Lineage(Connections):
    domains = {DOMAIN: (SCHEMA, dict.fromkeys(LABELS, ("SELECT",)))}

    def __call__(self, domain):
        require(domain == DOMAIN, "Unexpected connection")
        return super().__call__(domain)


def lineage(active, names, *, enroll):
    principal = f"'{USER}'@'{HOST}'"
    if enroll and not LOGIN.exists():
        check_serial(active.instance)
        require(not admin(f"SELECT Host FROM mysql.user WHERE User='{USER}'", "lineage lookup"),
                "Check existing lineage identity")
        require(admin("SELECT @@general_log, @@log_raw, @@mandatory_roles, @@lower_case_table_names;", "settings")
                == [("0", "0", "", "1")], "Unexpected MySQL settings")
        plugins = admin("SELECT PLUGIN_NAME FROM information_schema.PLUGINS WHERE PLUGIN_TYPE='AUDIT' "
                        "AND PLUGIN_STATUS='ACTIVE';", "audit")
        require({r[0] for r in plugins} <= {"sha2_cache_cleaner", "mysqlx_cache_cleaner"}, "Unknown audit plugin")
        rows = admin(f"CREATE USER {principal} IDENTIFIED BY RANDOM PASSWORD ACCOUNT LOCK;", "lineage enrollment")
        require(len(rows) == 1 and rows[0][:2] == (USER, HOST) and rows[0][2], "Enrollment failed")
        persist(LOGIN, dict(user=USER, instance=fingerprint(active.instance), password=rows[0][2]))
        require(read_record(LOGIN)["password"] == rows[0][2], "Protected credential missing")
        for name in names:
            require(name in LABELS, "Unexpected table")
            admin(f"GRANT SELECT ON {SCHEMA}.{name} TO {principal}", "lineage-only read")
        admin(f"ALTER USER {principal} ACCOUNT UNLOCK", "lineage ready")
    entry = read_record(LOGIN)
    require(entry["user"] == USER and entry["instance"] == fingerprint(active.instance), "Wrong lineage identity")
    db = Lineage(dict(uuid=active.instance, passwords={DOMAIN:dict(password=entry["password"], staged=False)}),
                 readonly=True)
    verify_connection(db, DOMAIN, "")
    return db


def approve_read(active, names, graph, issue):
    auth = active.authority
    path = STORE / ("05f-graph-" + auth.grant_id + ".dpapi")
    scope = dict(daily=auth.grant_id, instance=fingerprint(active.instance), database=DATABASE,
                 source=GRAPH, resource=RESOURCE, batch=graph["batch"], projection=PROJECTION,
                 origins=list(names), relation="has_line_alternative", keys=["BL-02", "ALT-01", "ALT-02"],
                 directions=["OUT", "IN"], depth=1, nodes=3, edges=2, bytes=8192, seconds=15)
    require(not WITHDRAWN.exists(), "Graph authorization revoked")
    if issue and not path.exists():
        daily.confirm("图读范围与来源只读账号 · 单独确认",
                      f"实例 {scope['instance'][:12]} · {SCHEMA} · 仅以下登记来源的结构及初始化内容核对\n"
                      + ", ".join(names) + "\n"
                      f"现有 ERP 账号仅可读班次。允许本次单独建立 {USER}@127.0.0.1，仅上述 17 表 SELECT，"
                      "后续运行不含管理员权限。原账号不改。\n"
                      "manufacturing-neo4j / neo4j · Community · 容器内现有凭据，固定图只读入口，"
                      "非数据库级只读账号。仅核实该批次结构及 SC-03 BL-02 ↔ ALT-01/02，"
                      "has_line_alternative，1 跳，最多 3 节点 2 边，8 KiB，15 秒。\n"
                      f"授权至 {auth.expiry.isoformat()} UTC，可用 05f-graph.revoked 撤销，不含登记或发布。")
        persist(path, dict(scope=scope, issued=now().isoformat(), expires=auth.expiry.isoformat()))
    seal = sealed_bytes(path)
    record = read_record(path)
    require(record["scope"] == scope and datetime.fromisoformat(record["issued"]) <= now()
            < datetime.fromisoformat(record["expires"]) == auth.expiry, "Different graph grant")
    auth.graph = lambda: not WITHDRAWN.exists() and sealed_bytes(path) == seal
    auth.allow("c1.graph.inspect", "c1.graph", f"c1/source/{GRAPH}", f"c1/resource/{RESOURCE}")
    return scope


def preflight(active, issue=False):
    manifest, graph, records, names, data = inputs()
    scope = approve_read(active, names, graph, issue)
    auth = active.authority
    AccessControl(auth, auth).authorize(active.evidence, AccessRequest("c1.graph.inspect", "c1.graph",
        frozenset((f"c1/source/{GRAPH}", f"c1/resource/{RESOURCE}"))))
    db = lineage(active, names, enroll=issue)
    seed = build_rows(manifest["observation"])
    with db(DOMAIN) as conn, conn.cursor() as cursor:
        conn.start_transaction(consistent_snapshot=True, isolation_level="REPEATABLE READ", readonly=True)
        rows = read_new_rows(cursor, SCHEMA, seed, names)
    ordered = {}
    resources = {}
    for name in names:
        key = TABLES[name].key
        by_key = {r[key]: r for r in rows[name]}
        ordered[name] = [by_key[r[key]] for r in seed[name]]
        record = records["erp." + name]
        obs = native_structure(db, "lineage", record)
        resources[name] = c1_relational(record, resource_id=resource_id(name), source_id=SOURCE, origins={},
            observation={**obs, "columns": {n: c for n, _, _, c in obs["columns"]}})
    require(project(ordered, manifest) == graph, "MySQL lineage projection differs")
    print("source tables", len(resources), "rows", sum(map(len, rows.values())), "projection", PROJECTION, flush=True)
    return db, resources, scope, records, graph, data


class ContainerReader:
    """One parameterized, read-mode statement against the operator-approved local container."""

    def read(self, source, location, grant, *, structure, timeout):
        import subprocess

        require((source["host"], source["port"], source["credential_ref"], location["database"],
                 location["subgraph"], location["load_batch_id"]) ==
                (HOST, 7687, "T04F.NEO4J_LOCAL", DATABASE, "T04SupplyChain", dict(grant.version)["batch"]),
                "Different graph binding")
        # Credentials remain inside the target container. No shell or Cypher text comes from a request.
        script = ('set -eu; test -n "$NEO4J_AUTH"; export NEO4J_USERNAME="${NEO4J_AUTH%%/*}" '
                  'NEO4J_PASSWORD="${NEO4J_AUTH#*/}"; exec cypher-shell -a bolt://127.0.0.1:7687 '
                  '-d neo4j --access-mode read --history in-memory --format plain -P "$1"')
        params = {"nodes": [list(n) for n in grant.nodes], "ids": [n[0] for n in grant.nodes],
                  "fields": [list(f[:2]) for f in grant.fields], "kind": grant.relationship,
                  "meta": list(dict(grant.version)), "schema": structure, "cap": len(grant.edges) + 1}
        arg = "{" + ", ".join(k + ": " + json.dumps(v) for k, v in params.items()) + "}"
        statement = """
CALL dbms.components() YIELD versions, edition
RETURN ['engine',versions[0],edition] AS result
UNION ALL
UNWIND $nodes AS spec
MATCH (n:T04SupplyChain) WHERE n.iri = spec[0]
RETURN ['node',n.iri,labels(n),n[spec[2]],
 [f IN $fields WHERE f[0] = spec[1] | [f[1], CASE WHEN $schema THEN valueType(n[f[1]]) ELSE n[f[1]] END]],
 [k IN $meta | n[k]]] AS result LIMIT 4
UNION ALL
MATCH (a:T04SupplyChain)-[r]->(b:T04SupplyChain)
WHERE a.iri IN $ids AND type(r) = $kind AND b.iri IN $ids
RETURN ['edge',r.iri,a.iri,b.iri,type(r),[k IN $meta | r[k]]] AS result LIMIT $cap;
"""
        run = subprocess.run(["docker", "exec", "-i", "manufacturing-neo4j", "sh", "-c", script, "reader", arg],
                             input=statement.encode(), capture_output=True, timeout=timeout)
        require(run.returncode == 0 and len(run.stdout) <= 8192, "Graph reader failed or exceeded budget")
        lines = run.stdout.decode().splitlines()
        require(lines[0].strip() == "result", "Graph response format")
        nodes, edges, engines = [], [], []
        keys = {iri: key for iri, _, key, _ in grant.nodes}
        for line in lines[1:]:
            tag, *body = json.loads(line)
            if tag == "engine":
                engines.append(body)
                continue
            version = dict(zip(params["meta"], body.pop(), strict=True))
            if tag == "node":
                iri, labels, key, fields = body
                nodes.append((iri, labels, {keys[iri]: key, **dict(fields)}, version))
            else:
                require(tag == "edge", "Unknown record")
                edges.append((*body, version))
        require(engines == [["5.26.32", "community"]], "Unexpected Neo4j edition or version")
        return nodes, edges


def selection(graph, scope, data):
    from cognitive_platform.domains.c_resources.c1_graph_access import GraphGrant, GraphKey

    mapping = data["mappings/catalog"]["product-structure"]
    link, = (r for r in mapping["relationships"] if r["type"] == scope["relation"])
    require(link["forward"] is False and mapping["kind"] == "PROPERTY_GRAPH", "Wrong orientation")
    by_key = {n["source"]["key"]: n for n in graph["nodes"]
              if n["source"]["table"] in (link["source"], link["target"])}
    nodes, expected = [], {}
    for key in scope["keys"]:
        node = by_key[key]
        table = mapping["tables"][node["source"]["table"]]
        require(table["label"] in node["labels"] and node["properties"][table["key"]] == key,
                "Wrong node mapping")
        nodes.append((node["iri"], table["label"], table["key"], key))
        expected[node["iri"]] = node["properties"]
    links = tuple((e["iri"], e["start"], e["end"]) for e in graph["relationships"]
                  if e["start"] == nodes[0][0] and e["predicate"] == link["iri"])
    require(len(links) == 2 and {e[2] for e in links} == {n[0] for n in nodes[1:]}, "Alternative set differs")
    fields = (("BOMLevel", "quantity_per", "decimal"), ("AlternativeItem", "substitution_ratio", "decimal"),
              ("AlternativeItem", "status", "string"), ("AlternativeItem", "unit", "string"),
              ("AlternativeItem", "effective_from", "date"), ("AlternativeItem", "effective_to", "date"))
    version = tuple((k, graph[k]) for k in ("dataset", "batch", "model_version", "projection_sha256"))
    grant = GraphGrant(GraphKey(GRAPH, 1, RESOURCE, 1, ap3.GRAPH_TARGET, 1, 1), "", now(), link["iri"],
                       link["type"], tuple(scope["directions"]), tuple(nodes), links, fields, version,
                       scope["depth"], scope["bytes"], scope["seconds"])
    return grant, expected


def physical(graph, scope, data):
    from cognitive_platform.domains.c_resources.c1_graph_access import _slice

    grant, expected = selection(graph, scope, data)
    source, location = sources()[1], graph_location(graph)
    for structure in (True, False):
        raw = ContainerReader().read(asdict(source), location, grant, structure=structure, timeout=15)
        nodes, edges = _slice(grant, raw, structure)
        if not structure:
            require(all(expected[iri][field] == value for iri, n in nodes.items()
                        for field, value in n["properties"].items()), "Graph properties differ")
    print("Neo4j 5.26.32 community", len(nodes), len(edges), grant.predicate, flush=True)


def graph_location(graph):
    return dict(database=DATABASE, subgraph="T04SupplyChain", load_batch_id=graph["batch"])


def sources():
    return (DataSource(SOURCE, "MYSQL", "T04 graph projection inputs", HOST, PORT, "T04F.LINEAGE_RO"),
            DataSource(GRAPH, "NEO4J", "T04 manufacturing Neo4j", HOST, 7687, "T04F.NEO4J_LOCAL"))


def catalog(active, db, resources, scope, records, graph, *, register=False):
    auth, evidence = active.authority, active.evidence
    batch = graph["batch"]
    origins = {"erp." + k: v.resource_id for k, v in resources.items()}
    target = c1_graph(records["graph.supply-chain"], resource_id=RESOURCE, source_id=GRAPH,
                      database=DATABASE, batch=batch, origins=origins)
    plans = (*resources.values(), target)
    scopes = (*(f"c1/source/{s.source_id}" for s in sources()), *(f"c1/resource/{r.resource_id}" for r in plans))
    auth.allow("c1.read", "c1.metadata", *scopes)

    def connect(source, database):
        require(source == sources()[0] and database == SCHEMA and auth.graph(), "Unexpected graph input")
        return db(DOMAIN)

    reader = C1Service(c1_mysql.MySQLRepository(lambda: active.read("c1")),
                       relation_reader=MySQLRelationReader(connect), **active.providers)
    writer = C1Service(c1_mysql.MySQLRepository(lambda: active.write("c1")), **active.providers)

    def stored(item):
        if isinstance(item, DataSource):
            value = reader.list_sources(evidence, (item.source_id,))
            if value:
                require(len(value) == 1 and matches_initial_source(value[0], item),
                        "Different C1 source")
        else:
            value = reader.list_resources(evidence, (item.resource_id,), source_ids=(item.source_id,),
                                          related_ids=tuple(o.resource_id for o in item.origins))
            if value:
                row = value[0]
                location = json.loads(json.dumps(asdict(item.location)))
                mode = location.pop("supply_mode", None)
                if item.kind == "RELATIONAL":
                    location["comments_observed_at"] = row["location"]["comments_observed_at"]
                    require(datetime.fromisoformat(location["comments_observed_at"]).utcoffset() is not None,
                            "Missing native observation")
                require(len(value) == 1 and row["revision"] == 1 and row["kind"] == item.kind
                        and row["resource_id"] == item.resource_id and row["source_id"] == item.source_id
                        and row["title"] == item.title and matches_location(row["location"], location)
                        and row["supply_mode"] == mode
                        and row["origins"] == sorted((asdict(o) for o in item.origins), key=lambda x: x["resource_id"]),
                        "C1 record differs")
        return bool(value)

    missing = [item for item in (*sources(), *plans) if not stored(item)]
    names = [item.source_id if isinstance(item, DataSource) else item.resource_id for item in missing]
    print("C1 missing", names, flush=True)
    if missing:
        require(register and auth.graph(), "C1 registration required")
        check_serial(active.instance)
        daily.confirm("C1 精确资源登记 · 独立短时确认",
                      f"MySQL 实例 {scope['instance'][:12]} · C1 仅新增以下缺失 ID，初始修订 1\n"
                      + "\n".join(", ".join(names[i:i+2]) for i in range(0, len(names), 2))
                      + f"\n来源 {SCHEMA} 17 张表 REFERENCED，图 manufacturing-neo4j / neo4j，"
                      f"范围 T04SupplyChain · 批次 {batch}\n投影 {PROJECTION}\n"
                      "确认无其他写者，在 30 分钟内用既有 C1 域账号登记。保留精确血缘，不覆盖、不写图、不发布。")
        issued = now()
        deadline = min(issued + timedelta(minutes=30), auth.expiry)
        persist(STORE / ("05f-c1-" + uuid4().hex + ".dpapi"),
                dict(scope=scope, ids=names, issued=issued.isoformat(), deadline=deadline.isoformat(),
                     plan=fingerprint(json.dumps([asdict(x) for x in missing], sort_keys=True))))
        with auth.temporary(("c1.register",), deadline):
            auth.allow("c1.register", "c1.metadata", *scopes)
            check_serial(active.instance)
            for item in missing:
                require(auth.graph() and not stored(item), "Registration changed")
                call = writer.register_source if isinstance(item, DataSource) else writer.register_resource
                require(call(evidence, item) == 1 and stored(item), "Check registration outcome")
    require(all(stored(item) for item in (*sources(), *plans)), "Incomplete C1 inventory")
    fingerprints = {}
    for name, item in resources.items():
        source, resource = f"c1/source/{SOURCE}", f"c1/resource/{item.resource_id}"
        auth.allow("c1.structure.read", "c1.metadata", source, resource, source + "/revision/1", resource + "/revision/1")
        result = reader.relation_readiness(evidence, source_id=SOURCE, source_revision=1, resource_id=item.resource_id,
                                           revision=1).relation
        require(result.database == SCHEMA and result.table == name
                and result.native.primary_key == (TABLES[name].key,), "Wrong lineage")
        fingerprints[item.resource_id] = result.native.digest
    print("C1 @1", len(fingerprints), fingerprint(json.dumps(fingerprints, sort_keys=True)), flush=True)
    return reader, fingerprints


def registration(apply=False):
    active, mapping_db, keys = daily.setup()
    db, resources, scope, records, graph, data = preflight(active)
    physical(graph, scope, data)
    reader, fingerprints = catalog(active, db, resources, scope, records, graph, register=apply)
    return active, mapping_db, reader, fingerprints, scope, graph, data


def mapped_candidate(active, graph, data, selection_grant):
    from cognitive_platform.domains.a_assets.a5_model import Candidate, GraphImport, Resource

    terms = {r["iri"]: r for r in active.b1.browse(active.evidence, ap3.VERSION)["entities"]}
    mapping = data["mappings/catalog"]["product-structure"]
    relation, = (r for r in mapping["relationships"] if r["iri"] == selection_grant.predicate)
    term = terms[relation["iri"]]
    left, right = (mapping["tables"][relation[k]] for k in ("target", "source"))
    require(term["kinds"] == ["OBJECT_PROPERTY"] and term["domains"] == [left["iri"]]
            and term["ranges"] == [right["iri"]] and relation["type"] == selection_grant.relationship
            and not relation["forward"], "Relationship does not match B1")
    for label, name, kind in selection_grant.fields:
        table, = (t for t in (left, right) if t["label"] == label)
        field, = (f for f in table["properties"] if f["property"] == name)
        prop = terms[field["iri"]]
        require(terms[table["iri"]]["kinds"] == ["CLASS"] and prop["kinds"] == ["DATATYPE_PROPERTY"]
                and prop["ranges"] == ["http://www.w3.org/2001/XMLSchema#" + kind]
                and (not prop["domains"] or table["iri"] in prop["domains"]
                     or "http://www.w3.org/2002/07/owl#Thing" in prop["domains"]), "Different property shape")
    return Candidate(name="T04 BOM line alternatives", kind="PROPERTY_GRAPH", b1=ap3.candidate().b1,
                     resources=(Resource(source_id=GRAPH, source_revision=1, resource_id=RESOURCE, revision=1),),
                     source_note="Projection " + graph["projection_sha256"],
                     graph_import=GraphImport(source_manifest="package/mappings/catalog.json#product-structure/has_line_alternative",
                                              fingerprint=digest((ROOT / "package/mappings/catalog.json").read_bytes()),
                                              format_version=graph["dataset"], compatibility="DECLARED_COMPATIBLE"))


class Publication:
    def __init__(self, active, db, c1, fingerprints, scope, graph, data):
        self.active, self.db, self.c1 = active, db, c1
        self.auth, self.evidence = active.authority, active.evidence
        self.scope, self.graph, self.data = scope, graph, data
        self.grant, self.expected = selection(graph, scope, data)
        self.value = mapped_candidate(active, graph, data, self.grant)
        self.effective = ap3.EffectiveVersions(active.assets, active.life, active.approval)
        self.reader = self.service(db)
        self.target = ap3.GRAPH_TARGET
        for action in ("read", "validate"):
            self.auth.allow("a5." + action, "a5.mapping", f"a5/mapping/{self.target}", f"c1/resource/{RESOURCE}")
        self.binding = dict(actor=fingerprint(self.auth.user.subject), app=fingerprint(self.auth.app.subject),
                            instance=fingerprint(active.instance), asset=ap3.ASSET, model=ap3.DIGEST,
                            mapping=self.target, candidate=ap3.candidate_digest(self.value), revision=1, before=0,
                            resource=RESOURCE, source=GRAPH, batch=graph["batch"], origins=fingerprints,
                            projection=PROJECTION, manifest=self.value.graph_import.fingerprint,
                            predicate=self.grant.predicate, authority="LOCAL_DEV")

    def service(self, db):
        return ap3.A5Service(ap3.a5_mysql.MySQLRepository(lambda: db("a5")), b1=self.active.b1, c1=self.c1,
                             publication_version=self.effective.resolve, **self.active.providers)

    def inventory(self, *, verification=False):
        ids = set(ap3.catalog_ids(self.db, verification=verification))
        require(ap3.TARGET in ids and ids <= {ap3.TARGET, self.target, ap3.RESULT_TARGET, ap3.STOCK_TARGET, ap3.EVIDENCE_TARGET}, "Unknown Mapping")
        rows = self.reader.list(self.evidence, (self.target,))
        require(len(rows) == int(self.target in ids) and all(
            row.revision == 1 and row.candidate == self.value and row.mapping_id == self.target for row in rows),
            "Conflicting graph revision")
        release = self.reader.get_formal_revision(self.evidence, self.target)
        require(release is None or (rows and release.revision == release.generation == 1
                and release.status == "PUBLISHED"), "Graph pointer conflict")
        require(self.reader.validate(self.evidence, self.target, self.value) == (), "A5 candidate invalid")
        return bool(rows), release

    def approved(self, *, writing=False):
        record = read_record(APPROVAL)
        issued = datetime.fromisoformat(record["issued"])
        deadline = datetime.fromisoformat(record["write_until"])
        require(record["scope"] == self.binding and record["decision"] == "APPROVED" and self.auth.graph()
                and not ap3.GRAPH_REVOKED.exists() and issued <= now() < datetime.fromisoformat(record["expires"])
                == issued + timedelta(days=365) and issued < deadline <= issued + timedelta(minutes=30)
                and (not writing or now() < deadline), "Graph approval unavailable")
        return record

    def apply(self):
        exists, release = self.inventory()
        print("before", exists, release, self.binding["candidate"], self.binding["manifest"], flush=True)
        if release:
            return
        for action in (("publish",) if exists else ("create", "publish")):
            publishing = action == "publish"
            check_serial(self.active.instance)
            if not publishing or not APPROVAL.exists():
                require(not APPROVAL.exists() and not ap3.GRAPH_REVOKED.exists(), "Check existing approval")
                daily.confirm("A5 图清单专业批准与发布" if publishing else "A5 图清单候选登记",
                              f"本机实例 {self.binding['instance'][:12]} · {self.target} · 修订 1 · 当前无发布指针\n"
                              f"B1 1.2.0 / A6 1 · A1 {ap3.ASSET}\n{GRAPH}@1 / {RESOURCE}@1\n"
                              f"SC-03 BOMLevel → has_line_alternative → AlternativeItem · 图清单模式\n"
                              f"清单 SHA-256 {self.binding['manifest']}\n候选 SHA-256 {self.binding['candidate']}\n"
                              f"投影 {PROJECTION}\n"
                              "确认无其他写者，限 30 分钟临时 INSERT。"
                              + ("本人专业批准该已登记图清单并授权首代发布。证明有效 365 天，可撤销。"
                                 if publishing else "仅新建本机候选，专业批准及发布另行确认。"))
                issued = now()
                record = dict(scope=self.binding, reference="local.05f." + uuid4().hex,
                              decision="APPROVED" if publishing else "REGISTER", issued=issued.isoformat(),
                              write_until=min(self.auth.expiry, issued + timedelta(minutes=30)).isoformat(),
                              expires=(issued + timedelta(days=365)).isoformat())
                persist(APPROVAL if publishing else STORE / ("05f-create-" + uuid4().hex + ".dpapi"), record)
            if publishing:
                record = self.approved(writing=True)
                physical(self.graph, self.scope, self.data)
            deadline = datetime.fromisoformat(record["write_until"])
            writer = self.service(ap3.MappingConnections(self.db.config, readonly=False))
            with self.auth.temporary(("a5." + action,), deadline):
                with ap3.temporary_access(self.db, self.auth, action, self.target):
                    require(self.inventory() == (publishing, None) and self.auth.graph(), "Catalog changed")
                    if publishing:
                        self.approved(writing=True)
                        writer.publish(self.evidence, self.target, 1, expected_generation=0,
                                       expected_candidate_digest=self.binding["candidate"], expected_asset_id=ap3.ASSET)
                    else:
                        writer.create(self.evidence, self.target, self.value)
            exists, release = self.inventory()
            require(exists and bool(release) == publishing, "Inspect graph outcome before retry")
            print("after", action, exists, release, flush=True)

    def resolve(self, evidence, key):
        from dataclasses import replace
        from cognitive_platform.shared.errors import AuthorizationDenied

        if evidence is not self.evidence or key != self.grant.key:
            raise AuthorizationDenied()
        approval = self.approved()
        release = self.reader.get_effective_revision(evidence, self.target)
        version = self.effective.resolve(evidence, ap3.REF)
        snapshot = self.reader.get(evidence, self.target, revision=release.revision)
        ids = tuple(self.binding["origins"])
        origins = self.c1.list_resources(evidence, ids, source_ids=(SOURCE,))
        row = self.c1.get_resource(evidence, RESOURCE, source_ids=(GRAPH,), related_ids=ids)
        require(snapshot.candidate == self.value and release.generation == release.revision == 1
                and version.asset_id == ap3.ASSET and version.digest == ap3.DIGEST and version.review_ref == ap3.REVIEW_REF
                and version.lifecycle_revision == version.review_revision == 1
                and all(matches_initial_source(self.c1.get_source(evidence, s.source_id), s) for s in sources())
                and {r["resource_id"]: r["revision"] for r in origins} == dict.fromkeys(ids, 1)
                and row["origins"] == [dict(resource_id=i, batch_id=self.graph["batch"]) for i in sorted(ids)]
                and matches_location(row["location"], graph_location(self.graph)),
                "Graph dependencies drifted")
        proof = fingerprint(json.dumps([self.binding, approval["reference"], release.approval_ref,
                                        self.auth.grant_id], sort_keys=True))
        return replace(self.grant, evidence_ref=proof, expires=min(self.auth.expiry,
                       datetime.fromisoformat(approval["expires"])))


def verify(publication):
    from dataclasses import replace
    from cognitive_platform.domains.c_resources.c1_graph_access import C1GraphAccess, GraphRequest
    from cognitive_platform.domains.c_resources.c1_model import C1Error
    from cognitive_platform.shared.errors import AuthorizationDenied

    p = publication
    auth, evidence = p.auth, p.evidence
    value = p.resolve(evidence, p.grant.key)
    access = C1GraphAccess(p.c1, identity_provider=auth, policy_provider=auth, policy=p, reader=ContainerReader())
    for action in ("c1.graph.inspect", "c1.graph.read"):
        auth.allow(action, "c1.graph", f"c1/source/{GRAPH}", f"c1/resource/{RESOURCE}",
                   f"c1/source/{GRAPH}/revision/1", f"c1/resource/{RESOURCE}/revision/1",
                   f"a5/mapping/{p.target}/1/1")
    root, approved, rejected = (x[0] for x in value.nodes)
    request = GraphRequest(value.key, root, value.predicate, "OUT", 1, 3, 2, 8192, 15)
    ready = access.readiness(evidence, request)
    structure = access.inspect(evidence, request)
    result = access.read(evidence, request)
    reverse = access.read(evidence, replace(request, start=approved, direction="IN"))
    require(ready["proof"] == result["proof"] == structure["proof"]
            and {n["iri"] for n in reverse["nodes"]} == {approved, root}
            and len(reverse["edges"]) == 1 and reverse["edges"][0]["start"] == root
            and reverse["edges"][0]["end"] == approved, "Inconsistent reverse traversal")
    actual = {n["iri"]: n["properties"] for n in result["nodes"]}
    require(set(actual) == {root, approved, rejected}
            and all(p.expected[iri][field] == v for iri, props in actual.items() for field, v in props.items())
            and len(result["edges"]) == 2 and all(e["start"] == root for e in result["edges"])
            and {e["end"] for e in result["edges"]} == {approved, rejected}
            and actual[approved]["unit"] == p.data["scenarios/independent-oracle"]["SC-03"]["alternative_unit"]
            and (actual[approved]["status"], actual[rejected]["status"]) == ("APPROVED", "REJECTED"),
            "Independent graph result mismatch")
    denials = {}

    def deny(name, query, expected):
        try:
            access.read(evidence, query)
        except (AuthorizationDenied, C1Error) as error:
            actual = "DENIED" if isinstance(error, AuthorizationDenied) else error.code
            require(actual == expected, "Unexpected graph rejection")
            denials[name] = actual
        else:
            raise ValueError("Unexpected graph access")

    for label, subject in (("USER", auth.user), ("APPLICATION", auth.app)):
        rights = auth.policy[subject]
        saved = rights.pop(("c1.graph.read", "c1.graph"))
        try:
            deny(label, request, "DENIED")
        finally:
            rights["c1.graph.read", "c1.graph"] = saved
    deny("outside", replace(request, start="urn:denied"), "DENIED")
    deny("predicate", replace(request, predicate="urn:denied"), "DENIED")
    deny("resource", replace(request, key=replace(request.key, revision=2)), "DENIED")
    deny("generation", replace(request, key=replace(request.key, generation=2)), "DENIED")
    deny("depth", replace(request, depth=2), "GRAPH_LIMIT")
    deny("node_limit", replace(request, nodes=2), "GRAPH_LIMIT")
    deny("edge_limit", replace(request, edges=1), "GRAPH_LIMIT")
    deny("byte_limit", replace(request, response_bytes=10), "GRAPH_LIMIT")
    original = auth.graph
    try:
        auth.graph = lambda: False
        deny("withdrawn_test_grant", request, "DENIED")
    finally:
        auth.graph = original
    require(p.resolve(evidence, value.key) == value, "Authorization or dependency drift")
    record = dict(call_id=uuid4().hex, daily=auth.grant_id, binding=p.binding, proof=ready,
                  approval=p.approved()["reference"], release=p.inventory(verification=True)[1].approval_ref,
                  denials=denials, outgoing=digest(ap3.json_bytes([result["nodes"], result["edges"]])),
                  incoming=digest(ap3.json_bytes([reverse["nodes"], reverse["edges"]])))
    path = STORE / ("05f-read-" + record["call_id"] + ".dpapi")
    persist(path, record)
    require(read_record(path) == record, "Graph receipt unavailable")
    print(json.dumps({k: record[k] for k in ("call_id", "release", "proof", "outgoing", "incoming", "denials")}))
    print("nodes", [(n["key"], n["properties"]) for n in result["nodes"]], "edges", len(result["edges"]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("enroll", "register", "publish", "verify"))
    parser.add_argument("--confirm-local-development", action="store_true", required=True)
    args = parser.parse_args()
    with daily.serialized():
        if args.mode == "enroll":
            preflight(daily.setup()[0], issue=True)
            return
        state = registration(args.mode == "register")
        if args.mode == "register":
            return
        p = Publication(*state)
        if args.mode == "publish":
            p.apply()
        verify(p)


if __name__ == "__main__":
    main()
